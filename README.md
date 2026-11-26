# Jarvis UTP · Asistente académico en la nube

**Jarvis UTP** es un asistente para estudiantes de la UTP. Responde dudas sobre los cursos a partir de
los **sílabos en PDF** (búsqueda de texto completo + IA con Gemini o un modo simulado), guarda el
**historial** de cada estudiante y gestiona **recordatorios de entregas** procesados en segundo plano.
Es el proyecto final del curso **Servicios Cloud**: se contenedoriza aquí y se despliega en Google Cloud en los siguientes MD.

## Arquitectura

```
                 ┌──────────────────────── red_publica ───────────────────────┐
[Navegador] ──→  │  web (Nginx :8080) ── /api/* ──→ api-gateway (:8000)        │
                 └──────────────────────────────────────┬─────────────────────┘
                 ┌──────────────────── red_privada (internal) ────────────────┐
                 │   api-gateway ──→ redis (caché + cola "cola:recordatorios") │
                 │        │      ──→ servicio-ia (:8001) ──┐ red_salida ──→ API Gemini
                 │        └────── ──→ servicio-memoria (:8002) ──→ postgres     │
                 │                                   └──→ volumen "archivos"   │
                 │   worker-recordatorios (métricas :8003) ←─ redis ─→ memoria │
                 └────────────────────────────────────────────────────────────┘
```

Patrones aplicados: **API Gateway**, **Cache-Aside**, **Circuit Breaker** con *fallback* "modo básico",
**Queue-Based Load Leveling**, *health checks* (liveness/readiness), configuración 12-factor y servicios sin estado.

## Requisitos

- Docker Desktop (con Docker Compose v2)
- Git
- *(Opcional)* Python 3.12 para el monolito y el generador de PDF; Git Bash en Windows para la prueba de humo.

## Cómo levantarlo

```bash
cp .env.example .env          # en PowerShell: Copy-Item .env.example .env
docker compose up -d --build
docker compose ps             # esperar a que los 7 contenedores estén "healthy" (~30-60 s)
```

Abrir **http://localhost:8080**. Si el puerto 8080 de tu PC está ocupado, pon `WEB_PUERTO=8081` en `.env`.

Funciona **sin ninguna clave**: por defecto `IA_MODO=mock`.

## Cómo activar Gemini

1. Entra a [Google AI Studio](https://aistudio.google.com/) y crea una API key.
2. En `.env`: `IA_MODO=gemini` y `GEMINI_API_KEY=<tu clave>`.
3. Comprueba el nombre vigente del modelo en AI Studio y ajústalo en `GEMINI_MODELO` (por defecto `gemini-2.5-flash`).
4. `docker compose up -d servicio-ia` para recrear el contenedor con la nueva configuración.

Si eliges `gemini` sin clave, el servicio lo avisa en el log y sigue en modo `mock`.

## Prueba de humo

```bash
python scripts/datos_ejemplo/generar_silabo.py   # opcional: el script lo hace si faltan los PDF
bash scripts/prueba_humo.sh                     # en Windows, desde Git Bash
```

Comprueba salud, subida de sílabos, IA → caché, cola de recordatorios, circuit breaker, que los
recordatorios no se pierden con `servicio-memoria` caído y el aislamiento de red. Imprime ✅/❌ y un resumen.

## Servicios

| Servicio | Puerto | Red(es) | Responsabilidad |
|---|---|---|---|
| `web` | 8080 (publicado) | pública | Nginx: interfaz del chat + proxy `/api/` → gateway |
| `api-gateway` | 8000 | pública + privada | Entrada única, caché, circuit breaker, encola recordatorios |
| `servicio-ia` | 8001 | privada + salida | Genera respuestas (Gemini o mock); `/admin/falla` para la demo |
| `servicio-memoria` | 8002 | privada | Historial, sílabos (PDF + fragmentos), búsqueda full-text, recordatorios |
| `worker-recordatorios` | 8003 (métricas) | privada | Consume la cola de Redis, notifica entregas próximas |
| `postgres` | 5432 | privada | Base de datos relacional (Cloud SQL en GCP) |
| `redis` | 6379 | privada | Caché y cola, con persistencia AOF (Memorystore en GCP) |

Todos los servicios HTTP exponen `GET /health`, `GET /ready` y `GET /metrics` (Prometheus) y escriben logs JSON por stdout.

## Estructura

```
00-monolito/   Versión v0 "antes de la nube" (Fase 1)
servicios/     web, api-gateway, servicio-ia, servicio-memoria, worker-recordatorios
k8s/ infra/ monitoreo/   Se completan en MD-02, MD-03 y MD-04
scripts/       prueba_humo.sh y datos_ejemplo/generar_silabo.py
docs/informe/  Borradores del informe; docs/evidencias/ capturas
```

## Hoja de ruta

| MD | Contenido |
|---|---|
| **MD-01** ✅ | Monolito inicial, 4 microservicios, Dockerfiles y Docker Compose |
| MD-02 | Manifiestos de Kubernetes y pruebas en Minikube |
| MD-03 | Infraestructura en GCP: VPC, subredes, firewall, GKE, Cloud SQL, Cloud Storage, Artifact Registry |
| MD-04 | Monitoreo (Prometheus + Grafana), HPA y pruebas de carga |
| MD-05 | Patrones de resiliencia, DRP, diagramas y guion de la demo |
