"""
Configuración de servicio-ia (12-factor: TODO sale de variables de entorno).
Así la misma imagen Docker sirve en Compose, en Minikube y en GKE; solo cambian las variables.
"""
import json
import logging
import os
import socket
import sys
from datetime import datetime, timezone

SERVICIO = "servicio-ia"
# Nombre del contenedor / pod. En Kubernetes es el nombre del pod: así vemos qué réplica atendió.
HOSTNAME = socket.gethostname()

# Modo de generación: "mock" (local, sin internet ni clave) o "gemini" (API real de Google).
IA_MODO = os.getenv("IA_MODO", "mock").lower()
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GEMINI_MODELO = os.getenv("GEMINI_MODELO", "gemini-2.5-flash")
# Milisegundos de CPU que consume cada respuesta mock (para que el HPA tenga algo que medir).
MOCK_CPU_MS = int(os.getenv("MOCK_CPU_MS", "150"))
# Token que protege el endpoint /admin/falla (nunca en el código: viene del .env / Secret).
ADMIN_TOKEN = os.getenv("ADMIN_TOKEN", "")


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
