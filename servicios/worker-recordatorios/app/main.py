"""
worker-recordatorios: procesa en segundo plano la cola "cola:recordatorios" de Redis.

Patrón Queue-Based Load Leveling: el gateway deja el trabajo en la cola y responde al instante;
este worker lo consume a su ritmo. Si hay un pico de peticiones, la cola lo "amortigua".

Garantía: NUNCA pierde un recordatorio. Si servicio-memoria no responde, devuelve el mensaje
a la cola y espera con backoff exponencial (1, 2, 4, 8... hasta 30 s) antes de reintentar.
"""
import json
import pathlib
import time

import httpx
import redis
from prometheus_client import Counter, Gauge, start_http_server

from . import config

log = config.configurar_logs()

# --- Métricas Prometheus (servidor HTTP propio en el puerto 8003) ---
PROCESADOS = Counter("jarvis_cola_procesados_total", "Recordatorios guardados desde la cola")
REINTENTOS = Counter("jarvis_cola_reintentos_total", "Veces que se devolvió un mensaje a la cola")
LONGITUD = Gauge("jarvis_cola_longitud", "Mensajes esperando en la cola")
NOTIFICADOS = Counter("jarvis_recordatorios_notificados_total", "Notificaciones enviadas")

cola = redis.from_url(config.REDIS_URL, decode_responses=True, socket_connect_timeout=3,
                      socket_timeout=10)
http = httpx.Client(timeout=5.0)


def latido() -> None:
    """Actualiza la fecha de modificación de /tmp/vivo: prueba de que el bucle sigue girando."""
    pathlib.Path(config.ARCHIVO_VIVO).touch()


def guardar_en_memoria(tarea: dict) -> None:
    r = http.post(f"{config.URL_MEMORIA}/recordatorios", json=tarea)
    r.raise_for_status()


def devolver_a_la_cola(mensaje: str) -> None:
    """Reintenta hasta lograr devolver el mensaje: si también Redis falla, no lo soltamos."""
    while True:
        try:
            cola.rpush(config.COLA_RECORDATORIOS, mensaje)
            return
        except redis.RedisError:
            latido()
            time.sleep(2)


def revisar_vencidos() -> None:
    """Busca recordatorios que vencen en < 24 h, 'notifica' (log JSON) y los marca como notificados."""
    try:
        r = http.get(f"{config.URL_MEMORIA}/recordatorios/vencidos")
        r.raise_for_status()
        for rec in r.json():
            # En un sistema real aquí se enviaría un correo o push; para el curso, un log estructurado.
            log.info("NOTIFICACION de entrega próxima", extra={"datos": {
                "tipo": "notificacion", "usuario_id": rec["usuario_id"], "texto": rec["texto"],
                "fecha_entrega": rec["fecha_entrega"]}})
            http.patch(f"{config.URL_MEMORIA}/recordatorios/{rec['id']}",
                       json={"estado": "notificado"}).raise_for_status()
            NOTIFICADOS.inc()
    except Exception as e:
        log.warning("No se pudieron revisar los vencidos", extra={"datos": {"error": str(e)}})


def bucle() -> None:
    espera_backoff = 1          # segundos; se duplica en cada fallo seguido
    ultima_revision = 0.0
    while True:
        latido()
        try:
            LONGITUD.set(cola.llen(config.COLA_RECORDATORIOS))
            # BRPOP: espera hasta 5 s a que llegue un mensaje (sin gastar CPU mientras tanto).
            # LPUSH (gateway) + BRPOP (worker) = cola FIFO: el primero que entra es el primero que sale.
            resultado = cola.brpop(config.COLA_RECORDATORIOS, timeout=5)
        except redis.RedisError as e:
            log.warning("Redis no disponible, reintentando", extra={"datos": {"error": str(e)}})
            time.sleep(min(espera_backoff, 30))
            espera_backoff = min(espera_backoff * 2, 30)
            continue

        if resultado:
            _, mensaje = resultado
            try:
                guardar_en_memoria(json.loads(mensaje))
                PROCESADOS.inc()
                espera_backoff = 1  # éxito: reiniciamos el backoff
                log.info("Recordatorio guardado", extra={"datos": {"mensaje": json.loads(mensaje)}})
            except Exception as e:
                # Memoria no responde: devolvemos el mensaje a la cola por el lado de SALIDA
                # (RPUSH) para que sea el próximo en procesarse y no pierda su turno.
                devolver_a_la_cola(mensaje)
                REINTENTOS.inc()
                log.warning("servicio-memoria no responde; mensaje devuelto a la cola",
                            extra={"datos": {"error": str(e)[:200], "espera_s": espera_backoff}})
                time.sleep(espera_backoff)
                espera_backoff = min(espera_backoff * 2, 30)
                continue

        # Cada 30 s revisamos los recordatorios próximos a vencer.
        if time.time() - ultima_revision >= config.SEGUNDOS_REVISION:
            revisar_vencidos()
            ultima_revision = time.time()


if __name__ == "__main__":
    start_http_server(config.PUERTO_METRICAS)  # expone /metrics en :8003
    log.info("worker-recordatorios iniciado",
             extra={"datos": {"cola": config.COLA_RECORDATORIOS, "metricas": config.PUERTO_METRICAS}})
    bucle()
