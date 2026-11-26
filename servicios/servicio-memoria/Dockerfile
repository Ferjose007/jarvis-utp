# =====================================================================
# Dockerfile del servicio-memoria (multi-stage build)
# Etapa 1 "builder": instala dependencias. Etapa 2: imagen final pequeña
# que solo contiene lo necesario para EJECUTAR (sin pip cache ni herramientas de build).
# =====================================================================

# --- Etapa 1: builder ---
# Imagen base oficial de Python 3.12 en su variante "slim" (Debian reducido, ~50 MB).
FROM python:3.12-slim AS builder

# Directorio de trabajo dentro del contenedor durante la construcción.
WORKDIR /build

# Copiamos SOLO requirements.txt primero. Docker guarda cada instrucción como una "capa" en caché:
# mientras requirements.txt no cambie, la capa de pip install se reutiliza y el build tarda segundos
# aunque cambiemos el código.
COPY requirements.txt .

# Instalamos las dependencias en /install (no en el sistema) para copiarlas limpias a la etapa final.
# --no-cache-dir evita guardar la caché de pip dentro de la imagen.
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt

# --- Etapa 2: imagen final ---
# Partimos de nuevo de una imagen limpia: lo de la etapa builder que no copiemos NO llega aquí.
FROM python:3.12-slim

# PYTHONDONTWRITEBYTECODE: no genera archivos .pyc (innecesarios en contenedores).
# PYTHONUNBUFFERED: los logs salen a stdout al instante (sin buffer), clave para Cloud Logging.
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

# Creamos un usuario sin privilegios (UID 10001). Si alguien vulnera la app, no es root.
RUN useradd --uid 10001 --create-home --shell /usr/sbin/nologin appuser

WORKDIR /app

# Copiamos únicamente las librerías ya instaladas desde la etapa builder.
COPY --from=builder /install /usr/local

# Copiamos el código al final: es lo que más cambia, así no invalida las capas anteriores.
COPY app/ ./app/

# Carpeta donde se guardan los PDF en modo STORAGE_BACKEND=local (se monta como volumen).
# La creamos y se la damos a appuser: así el volumen nuevo hereda estos permisos.
RUN mkdir -p /datos/archivos && chown -R appuser:appuser /datos

# A partir de aquí todo se ejecuta como el usuario sin privilegios.
USER appuser

# Documenta el puerto en el que escucha el servicio (no lo publica; eso lo hace Compose/K8s).
EXPOSE 8002

# Docker comprueba cada 15 s que /health responde. Usamos Python (urllib) para no instalar curl.
HEALTHCHECK --interval=15s --timeout=3s --start-period=10s --retries=3 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8002/health', timeout=2).status == 200 else 1)"

# Comando de arranque: uvicorn sirve la app FastAPI en todas las interfaces del contenedor.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8002"]
