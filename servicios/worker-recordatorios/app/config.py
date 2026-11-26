"""
Configuración de worker-recordatorios (12-factor: TODO sale de variables de entorno).
Así la misma imagen Docker sirve en Compose, en Minikube y en GKE; solo cambian las variables.
"""
import json
import logging
import os
import socket
import sys
from datetime import datetime, timezone

SERVICIO = "worker-recordatorios"
# Nombre del contenedor / pod. En Kubernetes es el nombre del pod: así vemos qué réplica atendió.
HOSTNAME = socket.gethostname()

URL_MEMORIA = os.getenv("URL_MEMORIA", "http://servicio-memoria:8002")
REDIS_URL = os.getenv("REDIS_URL", "redis://redis:6379/0")
COLA_RECORDATORIOS = "cola:recordatorios"
PUERTO_METRICAS = int(os.getenv("PUERTO_METRICAS", "8003"))
# Cada cuántos segundos buscamos recordatorios por vencer.
SEGUNDOS_REVISION = int(os.getenv("SEGUNDOS_REVISION", "30"))
# Archivo "latido": se actualiza en cada vuelta del bucle (Kubernetes lo comprobará con exec probe).
ARCHIVO_VIVO = os.getenv("ARCHIVO_VIVO", "/tmp/vivo")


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
