"""
Acceso a Redis para el patrón Cache-Aside y para la cola de recordatorios.

Degradación elegante: si Redis no responde, la caché simplemente "no encuentra nada"
y el gateway sigue funcionando (solo que más lento, porque siempre consulta a la IA).
"""
import hashlib
import json
import logging
import unicodedata

import redis.asyncio as redis

from . import config

log = logging.getLogger(config.SERVICIO)

# Timeouts cortos: si Redis está caído preferimos fallar rápido y seguir sin caché.
cliente = redis.from_url(config.REDIS_URL, socket_connect_timeout=1, socket_timeout=1,
                         decode_responses=True)


def normalizar(texto: str) -> str:
    """Minúsculas, sin tildes y sin espacios extra: '¿Qué  es GKE?' == 'que es gke?'."""
    t = unicodedata.normalize("NFKD", texto.lower())
    t = "".join(ch for ch in t if not unicodedata.combining(ch))
    return " ".join(t.split())


def clave_cache(pregunta: str, curso: str | None) -> str:
    """Clave única por pregunta (y curso, porque la respuesta depende del sílabo)."""
    base = f"{normalizar(curso or '')}|{normalizar(pregunta)}"
    return "cache:" + hashlib.sha256(base.encode("utf-8")).hexdigest()


async def leer(clave: str) -> dict | None:
    try:
        valor = await cliente.get(clave)
        return json.loads(valor) if valor else None
    except Exception as e:  # Redis caído: seguimos sin caché
        log.warning("Redis no disponible al leer caché", extra={"datos": {"error": str(e)}})
        return None


async def guardar(clave: str, valor: dict) -> None:
    try:
        await cliente.set(clave, json.dumps(valor, ensure_ascii=False), ex=config.CACHE_TTL_SEGUNDOS)
    except Exception as e:
        log.warning("Redis no disponible al guardar caché", extra={"datos": {"error": str(e)}})


async def encolar(cola: str, valor: dict) -> None:
    """LPUSH a la cola. Aquí NO capturamos el error: el endpoint debe responder 503."""
    await cliente.lpush(cola, json.dumps(valor, ensure_ascii=False))


async def disponible() -> bool:
    try:
        return bool(await cliente.ping())
    except Exception:
        return False
