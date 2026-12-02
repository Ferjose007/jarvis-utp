# Fase 2 · Infraestructura, monitoreo y escalabilidad

Siguiendo la guía del proyecto, la demostración se realiza en un **entorno cloud simulado**: toda la
infraestructura corre sobre Docker Compose en un único anfitrión, pero se diseñó para reproducir las piezas
de una nube real (subredes, balanceadores, réplicas, servicios gestionados, monitoreo y autoescalado). Para
cada decisión se indica su equivalente en Google Cloud, y la sección 5.3 presenta el diseño de referencia
en GCP.

## Topología de red y seguridad

### Subredes y conectividad

El sistema usa cuatro redes Docker que cumplen el papel de las subredes de una VPC:

| Red | Tipo | Contenedores | Equivalente en GCP |
|---|---|---|---|
| `red_publica` | bridge | web, api-gateway | Subred pública detrás del balanceador |
| `red_privada` | bridge **internal: true** | api-gateway, servicio-ia, servicio-memoria, worker, postgres, réplica, redis, respaldo, exportadores, Prometheus, Loki | Subred privada sin IP públicas |
| `red_salida` | bridge | servicio-ia | Cloud NAT (solo salida a internet) |
| `red_monitoreo` | bridge | Grafana, Prometheus, Loki | Subred de administración |

`internal: true` hace que Docker no cree ninguna ruta entre la red privada y el exterior: PostgreSQL, Redis,
la IA y el servicio de memoria **no son accesibles desde el anfitrión ni desde internet** (comprobado en la
prueba de humo, sección 10). El api-gateway es el único "puente" entre la red pública y la privada.

![Figura 1. Arquitectura física del entorno local: redes, puertos publicados y volúmenes](../diagramas/2_arquitectura_fisica_local.png)

### Reglas de conectividad (firewall)

En el entorno local las reglas se aplican por la pertenencia a redes y por la publicación de puertos; en GCP
se traducirían en reglas de firewall de la VPC.

| # | Origen | Destino | Puerto | Acción | Cómo se aplica en local |
|---|---|---|---|---|---|
| 1 | Internet / usuarios | web | 8080 | Permitir | Único puerto de la aplicación publicado |
| 2 | Operador | Grafana / Prometheus | 3000 / 9090 | Permitir | Puertos de administración publicados |
| 3 | web | api-gateway | 8000 | Permitir | Comparten `red_publica` |
| 4 | api-gateway | servicio-ia, servicio-memoria, redis | 8001, 8002, 6379 | Permitir | Comparten `red_privada` |
| 5 | servicio-memoria, worker | postgres / redis | 5432 / 6379 | Permitir | Comparten `red_privada` |
| 6 | postgres-replica | postgres | 5432 (replicación) | Permitir solo al usuario `replicador` | Regla en `pg_hba.conf` |
| 7 | servicio-ia | Internet (Gemini) | 443 | Permitir solo salida | `red_salida` (≈ Cloud NAT) |
| 8 | Cualquier otro origen | red privada | Todos | **Denegar** | `internal: true` y sin puertos publicados |

Medidas de seguridad adicionales:

- **Secretos fuera del código:** contraseñas y claves se leen de `.env`, que está excluido del repositorio; `.env.example` solo contiene valores de ejemplo.
- **Contenedores sin privilegios:** los servicios propios se ejecutan con un usuario sin privilegios (UID 10001).
- **Acceso a la base de datos:** `pg_hba.conf` exige contraseña cifrada (scram-sha-256) y limita la replicación a un usuario dedicado.
- **Administración protegida:** el endpoint `/admin/falla` requiere la cabecera `X-Admin-Token`; Grafana permite ver tableros de forma anónima, pero solo el administrador puede modificarlos.

[EVIDENCIA: captura de `docker network inspect jarvis-utp_red_privada` mostrando "Internal": true]

## Monitoreo y métricas

### Componentes

| Componente | Función | Equivalente en GCP |
|---|---|---|
| **Prometheus** | Base de datos de series temporales: recoge las métricas de todos los servicios cada 5 s y evalúa reglas de alerta | Managed Service for Prometheus / Cloud Monitoring |
| **Grafana** | Tablero de visualización en tiempo real (http://localhost:3000) | Tableros de Cloud Monitoring |
| **cAdvisor** | CPU, memoria, red y disco de cada contenedor | Métricas del sistema de GKE |
| **postgres-exporter / redis-exporter** | Tamaño de la base de datos, conexiones, estado de la replicación, memoria de Redis | Métricas de Cloud SQL y Memorystore |
| **Loki + Promtail** | Logs centralizados de todos los contenedores (en formato JSON) | Cloud Logging |

Prometheus descubre las réplicas automáticamente consultando el DNS interno (`dns_sd_configs`): cuando el
autoescalador agrega una réplica, empieza a medirla sin cambiar la configuración.

### Métricas recolectadas

| Categoría | Métricas | Fuente |
|---|---|---|
| CPU y memoria | `container_cpu_usage_seconds_total`, `container_memory_working_set_bytes` por servicio | cAdvisor |
| Almacenamiento | Tamaño de la BD (`pg_database_size_bytes`), memoria de Redis, disco por contenedor | exporters, cAdvisor |
| Tráfico y latencia | Peticiones por endpoint y código HTTP, histograma de latencia | `/metrics` de cada servicio |
| Negocio | `jarvis_respuestas_total{fuente}`, `jarvis_cache_hits_total`, `jarvis_circuit_breaker_abierto` | api-gateway |
| Cola | `jarvis_cola_longitud`, `jarvis_cola_procesados_total`, `jarvis_cola_reintentos_total` | worker |
| Replicación | Bytes pendientes de copiar a la réplica (`pg_stat_replication_pg_wal_lsn_diff`) | postgres-exporter |
| Logs | Todos los eventos en JSON con `servicio`, `nivel`, `mensaje` y `hostname` | Loki |

### Reglas de alerta

| Alerta | Condición | Severidad |
|---|---|---|
| ReplicaCaida | Una réplica no responde durante 15 s | Crítica |
| CircuitBreakerAbierto | Algún gateway responde en modo básico | Alta |
| CPUAltaServicioIA | CPU media de la IA mayor al 60 % durante 30 s | Media |
| LatenciaChatAlta | El percentil 95 del chat supera 1 s durante 1 min | Media |
| ColaRecordatoriosAcumulada | Más de 10 recordatorios esperando durante 1 min | Media |
| ReplicaPostgresSinSincronizar | Sin réplica conectada o con más de 16 MB de retraso | Alta |

La prueba de humo comprueba que, al simular la caída de la IA, Prometheus dispara la alerta
`CircuitBreakerAbierto` en pocos segundos.

### Tablero en tiempo real

El tablero "Jarvis UTP · Monitoreo en tiempo real" se carga automáticamente al iniciar Grafana y se refresca
cada 5 segundos. Muestra:
- el estado del circuit breaker,
- las réplicas activas de cada servicio,
- las peticiones por segundo y la cola de recordatorios,
- las respuestas por fuente (IA, Caché y Modo básico) y la latencia,
- la CPU y la memoria por servicio,
- el balanceo de carga por réplica,
- el almacenamiento y el retraso de la réplica de PostgreSQL,
- las alertas activas y los logs de advertencias y errores.

[EVIDENCIA: captura del tablero de Grafana durante la prueba de carga (réplicas de IA en 5)]

[EVIDENCIA: captura de http://localhost:9090/targets con todos los objetivos en estado UP]

## Escalabilidad y elasticidad

### Escalado horizontal

Todos los servicios propios son **sin estado** (los datos viven en PostgreSQL, Redis y volúmenes), por lo que
se pueden replicar libremente. El balanceo se hace en dos niveles:

1. **Nginx → api-gateway:** Nginx resuelve el nombre `api-gateway` cada 5 s en el DNS interno y reparte las peticiones entre todas las réplicas (round-robin). Si una réplica falla, reintenta en otra (`proxy_next_upstream`).
2. **api-gateway → servicio-ia:** el gateway abre una conexión nueva en cada llamada, y el DNS devuelve las réplicas en distinto orden. Así las réplicas nuevas reciben tráfico apenas arrancan.

| Servicio | Réplicas | Política |
|---|---|---|
| api-gateway | 3 fijas | Alta disponibilidad |
| servicio-ia | 2 a 5, automáticas | Autoescalado por CPU |
| servicio-memoria | 2 fijas | Alta disponibilidad |
| worker-recordatorios | 1 | Puede escalar: `BRPOP` reparte los mensajes sin duplicarlos |

### Elasticidad: autoescalador

El script `scripts/autoescalador.py` reproduce el comportamiento del **Horizontal Pod Autoscaler** de
Kubernetes. Cada 10–15 s consulta a Prometheus la CPU media de las réplicas de servicio-ia y aplica la misma
fórmula que el HPA:

```
réplicas_deseadas = ⌈ réplicas_actuales × CPU_actual / CPU_objetivo ⌉     (objetivo 50 %, mín. 2, máx. 5)
```

- **Sube de inmediato,** porque la carga ya llegó.
- **Baja solo si la recomendación se mantiene durante una ventana de estabilización** (45–60 s). Así se evita que escale y desescale continuamente (*flapping*).
- Para cambiar el número de réplicas ejecuta `docker compose up --scale servicio-ia=N`.

### Escalado vertical y *scheduling*

- **Escalado vertical:** cada servicio tiene límites de CPU y memoria (`deploy.resources.limits`), por ejemplo 1 vCPU y 256 MB para servicio-ia, y 0,5 vCPU y 256 MB para el gateway. Ajustarlos permite escalar verticalmente; en Kubernetes corresponden a `resources.requests/limits` y al Vertical Pod Autoscaler.
- **Scheduling:**
  - **Orden de arranque:** `depends_on` con `condition: service_healthy`; ningún servicio arranca antes que sus dependencias.
  - **Reinicio automático:** `restart: unless-stopped`.
  - **Comprobación de salud:** health checks en todas las imágenes.
  - **En GKE:** se añadiría la distribución de réplicas entre zonas (`topologySpreadConstraints`) y los presupuestos de interrupción (`PodDisruptionBudget`).

### Prueba de elasticidad

Con `scripts/prueba_carga.py` se simularon 25 estudiantes haciendo preguntas distintas durante 2 minutos,
con el autoescalador activo:

| Indicador | Resultado |
|---|---|
| Peticiones atendidas | 6 004 (46,1 por segundo) |
| Errores | 0 |
| Latencia mediana / p95 | 473 ms / 820 ms |
| Reparto entre las 3 réplicas del gateway | 2 018 / 1 989 / 1 997 |
| Réplicas de servicio-ia | 2 → 3 → 4 → 5 en 37 s; de vuelta a 2 tras la carga |
| CPU media por réplica de IA | 58–60 % antes de escalar → 40–46 % con 5 réplicas |

```
[00:42:31] réplicas=2 · CPU media=58% · recomendadas=3 → ⬆ ESCALANDO a 3
[00:42:50] réplicas=3 · CPU media=55% · recomendadas=4 → ⬆ ESCALANDO a 4
[00:43:08] réplicas=4 · CPU media=60% · recomendadas=5 → ⬆ ESCALANDO a 5
[00:43:27] réplicas=5 · CPU media=44% · recomendadas=5
[00:45:12] réplicas=5 · CPU media=2% · recomendadas=2 → ⬇ REDUCIENDO a 2
```

[EVIDENCIA: captura del panel "Réplicas IA" y "CPU por servicio" de Grafana durante la prueba]
