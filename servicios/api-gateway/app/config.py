"""
Configuración del api-gateway (12-factor: TODO sale de variables de entorno).
Así la misma imagen Docker sirve en Compose, en Minikube y en GKE; solo cambian las variables.
"""
import json
import logging
import os
import socket
import sys
from datetime import datetime, timezone

SERVICIO = "api-gateway"
# Nombre del contenedor / pod. En Kubernetes es el nombre del pod: así vemos qué réplica atendió.
HOSTNAME = socket.gethostname()

# Direcciones de los demás servicios (en Compose y en Kubernetes se resuelven por DNS interno).
URL_IA = os.getenv("URL_IA", "http://servicio-ia:8001")
URL_MEMORIA = os.getenv("URL_MEMORIA", "http://servicio-memoria:8002")
REDIS_URL = os.getenv("REDIS_URL", "redis://redis:6379/0")

# Parámetros del circuit breaker y de la caché.
CB_FALLOS_PARA_ABRIR = int(os.getenv("CB_FALLOS_PARA_ABRIR", "3"))
CB_SEGUNDOS_ABIERTO = int(os.getenv("CB_SEGUNDOS_ABIERTO", "30"))
TIMEOUT_IA_SEGUNDOS = float(os.getenv("TIMEOUT_IA_SEGUNDOS", "10"))
CACHE_TTL_SEGUNDOS = int(os.getenv("CACHE_TTL_SEGUNDOS", "3600"))

# Nombre de la cola de Redis donde dejamos los recordatorios para el worker.
COLA_RECORDATORIOS = "cola:recordatorios"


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
