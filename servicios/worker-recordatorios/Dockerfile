# =====================================================================
# Dockerfile del worker-recordatorios (multi-stage build)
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

# A partir de aquí todo se ejecuta como el usuario sin privilegios.
USER appuser

# El worker no tiene API, pero expone sus métricas Prometheus en el puerto 8003.
EXPOSE 8003

# Health check por "latido": el bucle toca /tmp/vivo en cada vuelta (cada <= 5 s).
# Si el archivo lleva más de 60 s sin actualizarse, el bucle está colgado -> no saludable.
HEALTHCHECK --interval=15s --timeout=3s --start-period=15s --retries=3 \
  CMD python -c "import os,sys,time; sys.exit(0 if time.time() - os.path.getmtime('/tmp/vivo') < 60 else 1)"

# Comando de arranque: ejecuta el módulo app.main (bucle infinito que consume la cola).
CMD ["python", "-m", "app.main"]
