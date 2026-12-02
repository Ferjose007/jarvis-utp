# Fase 2 · Microservicios y Docker Compose

## Arquitectura de microservicios

A partir del diagnóstico de la Fase 1, el monolito se dividió en cinco servicios propios y dos
componentes de datos. Cada servicio tiene una única responsabilidad, no guarda estado en su disco y se
configura por variables de entorno, lo que permite usar la misma imagen en Docker Compose, Minikube y GKE.

| Servicio | Puerto | Responsabilidad | Equivalente en GCP |
|---|---|---|---|
| web | 8080 | Nginx: sirve la interfaz del chat y reenvía `/api/` al gateway | Pod en GKE detrás del balanceador |
| api-gateway | 8000 | Punto único de entrada; caché, circuit breaker y cola de recordatorios | Pods en GKE con HPA |
| servicio-ia | 8001 | Genera las respuestas con Gemini o en modo simulado (mock) | Pods en GKE con HPA + API de Gemini |
| servicio-memoria | 8002 | Historial, sílabos, búsqueda de texto completo y recordatorios | Pods en GKE + Cloud SQL + Cloud Storage |
| worker-recordatorios | 8003 (métricas) | Consume la cola en segundo plano y notifica entregas próximas | Pods en GKE |
| postgres | 5432 | Base de datos relacional | Cloud SQL para PostgreSQL |
| redis | 6379 | Caché de respuestas y cola de recordatorios | Memorystore para Redis |

[EVIDENCIA: diagrama de la arquitectura de microservicios]

### Patrones de diseño aplicados

| Patrón | Dónde | Beneficio |
|---|---|---|
| API Gateway | `api-gateway` | El frontend conoce un único servicio; los internos quedan ocultos |
| Cache-Aside | Gateway + Redis | Una pregunta repetida se responde desde memoria, sin volver a llamar a la IA |
| Circuit Breaker | Gateway → servicio-ia | Tras 3 fallos seguidos deja de llamar a la IA durante 30 s y responde en "modo básico" |
| Fallback (degradación elegante) | Gateway | El usuario nunca recibe un error 500: si falla la IA, recibe los fragmentos del sílabo |
| Queue-Based Load Leveling | Gateway → Redis → worker | El gateway responde `202 Accepted` al instante; el worker procesa a su ritmo |
| Reintentos con backoff exponencial | Worker | Si servicio-memoria no responde, el mensaje vuelve a la cola (1, 2, 4… hasta 30 s) |
| Health Endpoint Monitoring | Todos | `/health` (liveness), `/ready` (readiness) y `/metrics` (Prometheus) |

### Flujo de una pregunta

1. El navegador envía la pregunta a `web`, que la reenvía a `api-gateway`.
2. El gateway normaliza la pregunta y busca su respuesta en la caché de Redis; si la encuentra, responde con la fuente **Caché**.
3. Si no está, obtiene de `servicio-memoria` los últimos 6 mensajes del estudiante y los 3 fragmentos de sílabo más relevantes.
4. Llama a `servicio-ia` a través del circuit breaker. Si la IA responde, la fuente es **IA** y la respuesta se guarda en caché durante 1 hora.
5. Si la IA falla o el circuito está abierto, responde en **Modo básico** con los fragmentos encontrados.
6. Guarda la conversación en `servicio-memoria` y devuelve la respuesta con la latencia y la réplica que la atendió (`X-Atendido-Por`).

<!-- incluir: fase2_contenedores.md -->

## Orquestación local con Docker Compose

El archivo `docker-compose.yml` levanta los siete contenedores en una sola máquina y sirve de ensayo de la
configuración que se llevará a Kubernetes.

| Decisión en Docker Compose | Propósito | Equivalente en Kubernetes / GCP |
|---|---|---|
| Red `red_publica` (web y gateway) | Lo único que da la cara al usuario | Subred pública / Service tipo LoadBalancer |
| Red `red_privada` con `internal: true` | PostgreSQL, Redis y servicios internos no son accesibles desde fuera | Subred privada + reglas de firewall / NetworkPolicy |
| Red `red_salida` solo para servicio-ia | Permite llamar a la API de Gemini sin abrir la red privada | Cloud NAT |
| Solo `web` publica el puerto de la aplicación (8080); Grafana (3000) y Prometheus (9090) son de administración | Superficie de ataque mínima | Un único Ingress / balanceador |
| `deploy.replicas` (3 gateways, 2–5 IA, 2 memorias) | Alta disponibilidad y escalado horizontal | `replicas` del Deployment + HPA |
| `depends_on` con `condition: service_healthy` | Arranque ordenado: nadie inicia antes que sus dependencias | Readiness probes |
| `restart: unless-stopped` | Reinicio automático ante caídas | Controlador de Deployments |
| `deploy.resources.limits` (CPU y memoria) | Ningún servicio acapara la máquina | `resources.limits` / base del HPA |
| Volúmenes `datos_postgres`, `datos_redis`, `archivos` | Los datos sobreviven a los contenedores | Cloud SQL, Memorystore y Cloud Storage |
| Variables desde `.env` (sin secretos en el código) | Configuración 12-factor | ConfigMaps y Secrets |

El entorno completo levanta **20 contenedores**:
- **los servicios de la aplicación:** web, 3 api-gateway, 2 a 5 servicio-ia, 2 servicio-memoria y el worker;
- **los datos:** PostgreSQL primario, su réplica, Redis y el respaldo automático;
- **el monitoreo:** Prometheus, Grafana, Loki, Promtail, cAdvisor y dos exportadores (capítulo 4).

Fragmento del archivo `docker-compose.yml` (servicio api-gateway):

```
api-gateway:
  build: ./servicios/api-gateway
  networks: [red_publica, red_privada]   # único puente entre ambas redes
  depends_on:
    redis:            { condition: service_healthy }
    servicio-ia:      { condition: service_healthy }
    servicio-memoria: { condition: service_healthy }
  deploy:
    replicas: 3                           # alta disponibilidad
    resources:
      limits: { cpus: "0.5", memory: 256M }
  restart: unless-stopped                 # reinicio automático
```

[EVIDENCIA: captura de `docker compose ps` con todos los contenedores en estado healthy]

## Verificación: prueba de humo

El script `scripts/prueba_humo.sh` verifica de forma automática el funcionamiento y la resiliencia del
sistema levantado con Docker Compose. En la ejecución del 02/12/2026 se obtuvieron **40 pruebas superadas
de 40**. La salida completa está en `docs/evidencias/prueba_humo_salida.txt`.

| # | Prueba | Resultado esperado | Resultado |
|---|---|---|---|
| 1 | `/health`, `/ready` y `/metrics` en **cada réplica** | HTTP 200 en todas | Correcto |
| 2 | Subida de los sílabos de ejemplo (sin duplicarlos) | Documento procesado en fragmentos | Correcto |
| 3 | Pregunta nueva y luego la misma pregunta | Fuente `ia` y después `cache` | Correcto |
| 4 | Crear un recordatorio | `202 Accepted` y aparece en la lista a los 3 s | Correcto |
| 5 | Falla simulada en todas las réplicas de la IA y 15 preguntas | Todas en `modo_basico`, sin error 500; circuito abierto y alerta en Prometheus | Correcto |
| 6 | Detener servicio-memoria y crear un recordatorio | `202 Accepted`; al volver memoria, el recordatorio no se pierde | Correcto |
| 7 | Detener una réplica del gateway | 9/9 peticiones atendidas por las demás | Correcto |
| 8 | Monitoreo | Objetivos de Prometheus activos, Grafana operativo, Loki con logs | Correcto |
| 9 | Replicación y respaldos | Réplica en *streaming*, dato copiado, respaldos presentes | Correcto |
| 10 | Acceso desde el host a los puertos 5432, 6379, 8001, 8002 y 8003 | Inaccesibles; `red_privada` interna | Correcto |

[EVIDENCIA: captura de la salida completa de `prueba_humo.sh` con el resumen de 40 pruebas superadas y 0 fallidas]

[EVIDENCIA: capturas del chat mostrando las etiquetas IA, Caché y Modo básico]

Como comparación con el monolito: en la versión v0, crear un recordatorio hacía esperar al usuario
2,2 segundos; en la arquitectura de microservicios el gateway responde en milisegundos y el worker lo
procesa en segundo plano.
