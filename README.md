# Jarvis UTP · Asistente académico en la nube

**Jarvis UTP** es un asistente para estudiantes de la UTP. Responde dudas sobre los cursos a partir de
los **sílabos en PDF** (búsqueda de texto completo + IA con Gemini o un modo simulado), guarda el
**historial** de cada estudiante y gestiona **recordatorios de entregas** procesados en segundo plano.
Es el proyecto final del curso **Servicios Cloud**: una arquitectura de microservicios **altamente disponible,
resiliente y escalable**, demostrada en un entorno cloud simulado con Docker Compose.

## Arquitectura

![Arquitectura lógica](docs/diagramas/1_arquitectura_logica.png)

Patrones aplicados:
- **API Gateway**, **Cache-Aside** y **Circuit Breaker** con *fallback* "modo básico";
- **Queue-Based Load Leveling**, con reintentos y backoff exponencial;
- **réplicas con balanceo de carga** y **autoescalado por CPU**;
- **réplica de PostgreSQL** con respaldos automáticos (DRP);
- *health checks*, métricas Prometheus, logs centralizados y configuración 12-factor.

Más diagramas en [docs/diagramas/](docs/diagramas): arquitectura física local y diseño de referencia en GCP.

## Requisitos

- Docker Desktop (con Docker Compose v2) y unos **4 GB de RAM** libres para los 20 contenedores.
- Git.
- Python 3 para los scripts de carga y de autoescalado (solo usan la librería estándar).
- En Windows, Git Bash para los scripts `.sh`.

## Cómo levantarlo

```bash
cp .env.example .env          # en PowerShell: Copy-Item .env.example .env  (cambia las contraseñas)
docker compose up -d --build
docker compose ps             # esperar a que todo esté "healthy" (~1 minuto)
```

| Qué | Dirección |
|---|---|
| Chat de Jarvis | http://localhost:8080 (o el puerto `WEB_PUERTO` de `.env`) |
| Grafana · tablero en tiempo real | http://localhost:3000 (lectura sin usuario; admin / `GRAFANA_ADMIN_PASSWORD`) |
| Prometheus · métricas y alertas | http://localhost:9090 |

Funciona **sin ninguna clave**: por defecto `IA_MODO=mock`.

## Scripts

| Script | Para qué sirve |
|---|---|
| `bash scripts/prueba_humo.sh` | Verifica todo el sistema (40 pruebas): salud, chat, caché, cola, circuit breaker, alta disponibilidad, monitoreo, replicación y aislamiento de red |
| `python scripts/prueba_carga.py --usuarios 25 --segundos 90` | Simula estudiantes simultáneos y mide peticiones/s y latencias |
| `python scripts/autoescalador.py` | Autoescalado horizontal de servicio-ia según la CPU (imita al HPA de Kubernetes) |
| `bash scripts/falla_ia.sh on\|off` | Simula la caída de la IA en todas sus réplicas (demo del circuit breaker) |
| `bash scripts/drp/respaldar_ahora.sh` | Respaldo manual de la base de datos y los PDF en `./respaldos` |
| `bash scripts/drp/restaurar.sh <archivo.dump>` | Restaura la base de datos desde un respaldo |
| `bash scripts/drp/promover_replica.sh [--simular-caida]` | Conmutación: la réplica de PostgreSQL pasa a primario y mide el RTO |
| `bash scripts/drp/volver_al_primario.sh` | Vuelve al primario original y recrea la réplica |

## Cómo activar Gemini

1. Crea una API key en [Google AI Studio](https://aistudio.google.com/).
2. En `.env`: `IA_MODO=gemini` y `GEMINI_API_KEY=<tu clave>` (comprueba en AI Studio el nombre vigente del modelo en `GEMINI_MODELO`).
3. `docker compose up -d servicio-ia`.

Si eliges `gemini` sin clave, el servicio lo avisa en el log y sigue en modo `mock`.

## Servicios

| Servicio | Réplicas | Puerto | Red(es) | Responsabilidad |
|---|---|---|---|---|
| `web` | 1 | 8080 (publicado) | pública | Nginx: interfaz + balanceo hacia el gateway |
| `api-gateway` | 3 | 8000 | pública + privada | Entrada única, caché, circuit breaker, encola recordatorios |
| `servicio-ia` | 2–5 (autoescalado) | 8001 | privada + salida | Genera respuestas (Gemini o mock) |
| `servicio-memoria` | 2 | 8002 | privada | Historial, sílabos, búsqueda full-text, recordatorios |
| `worker-recordatorios` | 1 | 8003 (métricas) | privada | Consume la cola y notifica entregas |
| `postgres` / `postgres-replica` | 1 + 1 | 5432 | privada | Base de datos primaria y réplica en streaming |
| `redis` | 1 | 6379 | privada | Caché y cola (con persistencia AOF) |
| `respaldo` | 1 | — | privada | `pg_dump` + PDF cada 6 h en `./respaldos` |
| `prometheus` / `grafana` / `loki` | 1 c/u | 9090 / 3000 / 3100 | privada + monitoreo | Métricas, tableros y logs |
| `promtail`, `cadvisor`, exporters | 1 c/u | — | privada | Recolección de logs y métricas |

## Estructura

```
00-monolito/      Versión v0 "antes de la nube" (Fase 1)
servicios/        web, api-gateway, servicio-ia, servicio-memoria, worker-recordatorios
infra/postgres/   Reglas de acceso, arranque de la réplica y respaldos
monitoreo/        Prometheus (métricas y alertas), Grafana (tablero), Loki y Promtail (logs)
scripts/          Prueba de humo, carga, autoescalador, falla de la IA y scripts de DRP
docs/informe/     Informe (Markdown → Word con generador/) y chuleta de sustentación
docs/diagramas/   Diagramas lógico, físico y de referencia en GCP (SVG + PNG)
docs/evidencias/  Lista de capturas y salidas de las pruebas
k8s/              Reservado para una futura migración a Kubernetes
```

## Correspondencia con la rúbrica

| Criterio | Dónde está |
|---|---|
| 1 · Análisis y arquitectura base | `00-monolito/`, `docs/informe/fase1_analisis.md` |
| 2 · Contenedorización y orquestación | `servicios/*/Dockerfile`, `docker-compose.yml` |
| 3 · Infraestructura, monitoreo y escalabilidad | Redes en `docker-compose.yml`, `monitoreo/`, `scripts/autoescalador.py`, `scripts/prueba_carga.py` |
| 4 · Resiliencia y patrones | `circuit_breaker.py`, cola + worker, réplicas, `infra/postgres/`, `scripts/drp/` |
| 5 · Sustentación y demo | Guion en `docs/informe/fase3_resiliencia.md` y `docs/informe/chuleta_sustentacion.md` |
