# Fase 3 · Arquitectura cloud, resiliencia y alta disponibilidad

## Patrones de diseño cloud aplicados

| Patrón | Problema que resuelve | Implementación | Cómo se demuestra |
|---|---|---|---|
| API Gateway | El frontend no debe conocer ni depender de los servicios internos | `api-gateway`: único punto de entrada | Solo el puerto 8080 está publicado |
| Cache-Aside | Repetir preguntas costosas a la IA | Redis con clave `cache:{sha256}` y TTL de 1 h | Una pregunta repetida responde con la etiqueta «Caché» en ~15 ms |
| Circuit Breaker | Un servicio caído hace esperar a todos y recibe aún más carga | `circuit_breaker.py`: 3 fallos → abierto 30 s → semi-abierto | Con la IA caída, el circuito se abre y el chat sigue respondiendo |
| Fallback / degradación elegante | El usuario no debe ver errores | "Modo básico" con los fragmentos del sílabo; sin Redis, se trabaja sin caché | Nunca hay error 500 |
| Queue-Based Load Leveling | Picos de recordatorios y dependencia de memoria | `LPUSH` del gateway + `BRPOP` del worker; respuesta 202 inmediata | Los recordatorios no se pierden con memoria caída |
| Retry con backoff exponencial | Fallos transitorios | El worker devuelve el mensaje a la cola y espera 1, 2, 4… hasta 30 s | Log `servicio-memoria no responde; mensaje devuelto a la cola` |
| Idempotencia | Un reintento no debe duplicar datos | `id_solicitud` único por recordatorio | Varios reintentos dejan un solo registro |
| Health Endpoint Monitoring | El orquestador debe saber si un servicio vive o está listo | `/health` (liveness) y `/ready` (readiness) | Health checks de Docker y prueba de humo |
| Réplicas + balanceo de carga | Un único proceso es un punto de fallo y no escala | 3 gateways, 2–5 IA, 2 memorias detrás de Nginx y DNS | Se detiene una réplica sin errores |
| Primario-réplica (redundancia de datos) | Perder la base de datos | PostgreSQL con *streaming replication* | Conmutación con RTO de 20 s |
| Configuración externa (12-factor) | La misma imagen en todos los entornos | Variables de entorno y `.env` | Compose, Minikube y GKE usan las mismas imágenes |

Fragmento clave del circuit breaker (`servicios/api-gateway/app/circuit_breaker.py`):

```
def puede_pasar(self) -> bool:
    estado = self.estado_actual()            # ABIERTO pasa a SEMI-ABIERTO tras 30 s
    if estado == CERRADO:
        return True
    if estado == SEMI_ABIERTO and not self.prueba_en_curso:
        self.prueba_en_curso = True          # deja pasar UNA llamada de prueba
        return True
    return False                             # abierto: se usa el modo básico

def registrar_fallo(self) -> None:
    self.fallos_seguidos += 1
    if self.estado == SEMI_ABIERTO or self.fallos_seguidos >= self.fallos_para_abrir:
        self.estado = ABIERTO                # 3 fallos seguidos abren el circuito
        self.abierto_desde = time.time()
```

![Figura 2. Arquitectura lógica: componentes, flujos y patrones](../diagramas/1_arquitectura_logica.png)

## Tolerancia a fallos y alta disponibilidad

### Balanceo de carga, replicación y redundancia

| Componente | Redundancia | Si falla una instancia… | Verificado |
|---|---|---|---|
| api-gateway | 3 réplicas detrás de Nginx | Nginx reintenta en otra réplica | 9/9 peticiones correctas con una réplica detenida |
| servicio-ia | 2–5 réplicas + circuit breaker | El tráfico va a las demás; si caen todas, modo básico | 15/15 respuestas en modo básico, sin errores |
| servicio-memoria | 2 réplicas | La otra atiende | Health checks en ambas réplicas |
| worker | 1 réplica + cola persistente | Los mensajes esperan en Redis | Recordatorio guardado después de la caída |
| PostgreSQL | Primario + réplica en streaming + respaldos | Se promueve la réplica | Conmutación real, RTO 20 s, RPO 0 |
| Redis | AOF (escritura en disco) | Se reinicia y recupera la cola; el chat funciona sin caché | Reinicio automático |
| Archivos PDF | Volumen persistente + respaldo cada 6 h | Se restaura desde `./respaldos` | Respaldo `.tar.gz` generado |
| Todos los contenedores | `restart: unless-stopped` + health checks | Docker los reinicia solo | — |

**Puntos únicos de fallo que permanecen** en el entorno simulado:
- el **anfitrión físico**;
- el contenedor **web**, que es el único balanceador;
- **Redis**, que tiene una sola instancia.

En la arquitectura de referencia en GCP se eliminan: con un clúster GKE regional en tres zonas, el balanceador global de Google y Memorystore Standard con réplica.

### Plan de recuperación ante desastres (DRP)

**Objetivos:**

| Indicador | Objetivo | Resultado medido |
|---|---|---|
| RTO (tiempo máximo para volver a operar) | 5 minutos | **20 s** en la conmutación a la réplica |
| RPO (datos que se pueden perder) | 0 con réplica; 6 h en el peor caso (solo respaldos) | **0**: nada se perdió durante la conmutación |

**Escenarios y procedimientos:**

| # | Escenario | Detección | Procedimiento | Script |
|---|---|---|---|---|
| 1 | Cae un contenedor o una réplica | Alerta `ReplicaCaida` | Automático: Docker lo reinicia y las demás réplicas atienden | — |
| 2 | Falla el proveedor de IA | Alerta `CircuitBreakerAbierto` | Automático: modo básico; se vuelve solo cuando la IA responde | — |
| 3 | Se pierde el PostgreSQL primario | Alerta `ReplicaCaida` (postgres) | Promover la réplica y apuntar servicio-memoria a ella | `scripts/drp/promover_replica.sh` |
| 4 | Vuelta a la normalidad tras el escenario 3 | Manual | Copiar los datos al primario, reconectar y recrear la réplica | `scripts/drp/volver_al_primario.sh` |
| 5 | Borrado o corrupción de datos (error humano) | Usuarios o logs | Restaurar el último respaldo válido | `scripts/drp/restaurar.sh <archivo.dump>` |
| 6 | Pérdida total del anfitrión | — | Nuevo equipo: clonar el repositorio, `docker compose up -d`, restaurar el último respaldo y los PDF | README + `restaurar.sh` |

**Respaldos:**
- **Automáticos:** el contenedor `respaldo` ejecuta `pg_dump` y archiva los PDF cada 6 horas. Se conservan 7 días en `./respaldos`, fuera de Docker.
- **Manuales** antes de cambios importantes: `scripts/drp/respaldar_ahora.sh`.
- **Copia externa:** la carpeta `./respaldos` debe copiarse periódicamente fuera del equipo, por ejemplo a la nube. En GCP esto lo resuelven los respaldos automáticos de Cloud SQL con recuperación a un punto en el tiempo y el versionado del bucket.

**Prueba realizada (02/12/2026):**

```
$ bash scripts/drp/promover_replica.sh --simular-caida
💥 Simulando la pérdida del primario (docker compose stop postgres)...
1/3 Promoviendo la réplica a primario...      la réplica ya acepta escrituras
2/3 Apuntando servicio-memoria a postgres-replica...
3/3 Esperando a que servicio-memoria esté listo...
✅ Conmutación completa. RTO medido: 20 s
```

Durante la conmutación se creó un recordatorio, que quedó guardado en el nuevo primario. Al ejecutar
`volver_al_primario.sh`, ese dato pasó al primario original y la réplica se recreó en modo *streaming*.

## Diagramas de arquitectura

Los diagramas se generan con `docs/diagramas/generar_diagramas.py`, en SVG editable y PNG:

1. **Arquitectura lógica** (Figura 2): componentes, responsabilidades, flujos y patrones.
2. **Arquitectura física del entorno local** (Figura 1): anfitrión, redes, puertos y volúmenes.
3. **Arquitectura de referencia en Google Cloud** (Figura 3): el mismo sistema llevado a GCP con el modelo híbrido elegido en la Fase 1.

![Figura 3. Arquitectura de referencia en Google Cloud](../diagramas/3_arquitectura_gcp.png)

| Elemento local | Equivalente en GCP |
|---|---|
| Nginx (web) como balanceador | Cloud Load Balancing HTTPS + Cloud Armor |
| Réplicas de Docker Compose | Deployments en GKE regional (3 zonas) |
| `autoescalador.py` | Horizontal Pod Autoscaler |
| `red_privada` (internal) | Subred privada, nodos sin IP pública |
| `red_salida` | Cloud NAT + Cloud Router |
| PostgreSQL primario + réplica + `respaldo` | Cloud SQL para PostgreSQL con alta disponibilidad + respaldos automáticos |
| Redis | Memorystore for Redis (Standard) |
| Volumen `archivos` | Cloud Storage (bucket con versionado) |
| Prometheus + Grafana + Loki | Cloud Monitoring + Managed Prometheus + Cloud Logging |
| `.env` | Secret Manager |
| Imágenes locales | Artifact Registry |

## Guion de la demostración (≈ 10 minutos)

**Preparación (antes de la clase):**
- `docker compose up -d`
- `bash scripts/prueba_humo.sh` (debe terminar sin fallos)
- Abrir tres pestañas: el chat en http://localhost:8080, Grafana en http://localhost:3000 y la terminal.

| Min. | Qué se muestra | Acción | Qué debe verse |
|---|---|---|---|
| 0–1 | Arquitectura | Figura 2 y `docker compose ps` | 20 contenedores sanos; redes y réplicas |
| 1–3 | Funcionamiento | Hacer una pregunta en el chat y repetirla | Etiqueta «IA» y luego «Caché»; cambia el "atendido por" |
| 3–4 | Monitoreo | Recorrer el tablero de Grafana | Réplicas, CPU, latencia y logs en tiempo real |
| 4–6 | Elasticidad | `python scripts/autoescalador.py` y `python scripts/prueba_carga.py --usuarios 25 --segundos 90` | En Grafana, "Réplicas IA" sube de 2 a 5 y luego baja |
| 6–7 | Tolerancia a fallos: IA | `bash scripts/falla_ia.sh on` y preguntar | Etiqueta «Modo básico», cabecera en rojo, alerta en Grafana; luego `off` |
| 7–8 | Alta disponibilidad | `docker stop` de una réplica del gateway y seguir usando el chat | Sin errores; Grafana marca la réplica caída y Docker la recupera |
| 8–9 | Cola resiliente | `docker compose stop servicio-memoria`, crear un recordatorio y volver a iniciar memoria | Respuesta 202; el recordatorio aparece al volver |
| 9–10 | DRP | `bash scripts/drp/promover_replica.sh --simular-caida` | "RTO medido: ~20 s"; el chat sigue funcionando |

Al terminar la demostración, ejecutar `bash scripts/drp/volver_al_primario.sh` para dejar el sistema en su
estado normal.
