# Fase 2 · Contenedorización: imágenes Docker

Medido el 26/11/2026 con Docker Desktop 27.5.1 (`docker images` y `docker image inspect`).

| Imagen | Base | Tamaño descargado (comprimido)¹ | Espacio en disco² |
|---|---|---|---|
| `jarvis-utp/web:1.0` | `nginx:1.27-alpine` | 20 MB | 73,6 MB |
| `jarvis-utp/api-gateway:1.0` | `python:3.12-slim` (multi-stage) | 51 MB | 215 MB |
| `jarvis-utp/servicio-ia:1.0` | `python:3.12-slim` (multi-stage) | 60 MB | 264 MB |
| `jarvis-utp/servicio-memoria:1.0` | `python:3.12-slim` (multi-stage) | 73 MB | 317 MB |
| `jarvis-utp/worker-recordatorios:1.0` | `python:3.12-slim` (multi-stage) | 46 MB | 194 MB |
| *Referencia:* `python:3.12-slim` sola | — | 43 MB | 177 MB |
| *Referencia:* `postgres:16-alpine` | — | — | 420 MB |
| *Referencia:* `redis:7-alpine` | — | — | 58 MB |

¹ `docker image inspect --format '{{.Size}}'`: lo que se sube y se descarga de Artifact Registry.
² Columna SIZE de `docker images` (con el almacén containerd de Docker Desktop incluye capas comprimidas y descomprimidas).

**Lectura:** cada servicio Python añade solo entre 3 y 30 MB comprimidos sobre la imagen base; el más
pesado es `servicio-memoria` porque incluye el driver de PostgreSQL, `pypdf` y el SDK de Cloud Storage.

**Optimizaciones aplicadas:** imágenes base `slim`/`alpine`; *multi-stage build* (las herramientas y la
caché de `pip` se quedan en la etapa `builder`); `pip install --no-cache-dir`; `.dockerignore` para no
copiar `__pycache__`, `.env` ni pruebas; `requirements.txt` copiado antes que el código para reutilizar
la caché de capas; usuario no root (UID 10001); y `HEALTHCHECK` con Python (`urllib`) en lugar de instalar `curl`.

[EVIDENCIA: captura de `docker images` mostrando las imágenes `jarvis-utp/*`]
