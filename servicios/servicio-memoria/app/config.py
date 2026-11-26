"""
Configuración de servicio-memoria (12-factor: TODO sale de variables de entorno).
Así la misma imagen Docker sirve en Compose, en Minikube y en GKE; solo cambian las variables.
"""
import json
import logging
import os
import socket
import sys
from datetime import datetime, timezone

SERVICIO = "servicio-memoria"
# Nombre del contenedor / pod. En Kubernetes es el nombre del pod: así vemos qué réplica atendió.
HOSTNAME = socket.gethostname()

# Conexión a PostgreSQL (en GCP apuntará a Cloud SQL; solo cambian estas variables).
DB_HOST = os.getenv("DB_HOST", "postgres")
DB_PORT = int(os.getenv("DB_PORT", "5432"))
POSTGRES_USER = os.getenv("POSTGRES_USER", "jarvis")
POSTGRES_PASSWORD = os.getenv("POSTGRES_PASSWORD", "")
POSTGRES_DB = os.getenv("POSTGRES_DB", "jarvis")

# Almacenamiento de archivos: "local" (volumen Docker) o "gcs" (Cloud Storage).
STORAGE_BACKEND = os.getenv("STORAGE_BACKEND", "local").lower()
CARPETA_LOCAL = os.getenv("CARPETA_LOCAL", "/datos/archivos")
GCS_BUCKET = os.getenv("GCS_BUCKET", "")

# Zona horaria para interpretar las fechas de entrega (los estudiantes están en Perú).
ZONA_HORARIA = os.getenv("ZONA_HORARIA", "America/Lima")


class FormatoJSON(logging.Formatter):
    """Escribe cada evento como UNA línea JSON. Cloud Logging la entiende sin configuración extra."""

    def format(self, registro: logging.LogRecord) -> str:
        datos = {
            "momento": datetime.now(timezone.utc).isoformat(),
            "servicio": SERVICIO,
            "nivel": registro.levelname,
            "mensaje": registro.getMessage(),
            "hostname": HOSTNAME,
        }
        # Campos adicionales opcionales: log.info("...", extra={"datos": {...}})
        if isinstance(getattr(registro, "datos", None), dict):
            datos.update(registro.datos)
        return json.dumps(datos, ensure_ascii=False)


def configurar_logs() -> logging.Logger:
    """Envía todos los logs (los nuestros y los de uvicorn) a stdout en formato JSON."""
    manejador = logging.StreamHandler(sys.stdout)
    manejador.setFormatter(FormatoJSON())
    for nombre in ("", "uvicorn", "uvicorn.error", "uvicorn.access"):
        logger = logging.getLogger(nombre)
        logger.handlers = [manejador]
        logger.setLevel(logging.INFO)
        logger.propagate = False
    return logging.getLogger(SERVICIO)
