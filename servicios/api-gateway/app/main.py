"""
api-gateway: ÚNICO punto de entrada que conoce el frontend (patrón API Gateway).

Responsabilidades:
  - Orquestar el chat: caché (Cache-Aside) -> memoria (historial + sílabos) -> IA (con circuit breaker).
  - Fallback "modo básico" si la IA no está disponible: el usuario NUNCA ve un error 500.
  - Encolar recordatorios en Redis y responder 202 al instante (Queue-Based Load Leveling).
  - Exponer /health, /ready, /metrics y /api/estado (para la demo).
"""
import time
import uuid

from fastapi import FastAPI, File, Form, Request, UploadFile
from fastapi.responses import JSONResponse, Response
from prometheus_client import Counter, Gauge
from prometheus_fastapi_instrumentator import Instrumentator
from pydantic import BaseModel

from . import cache, clientes, config
from .circuit_breaker import CircuitBreaker

log = config.configurar_logs()
app = FastAPI(title="Jarvis UTP - API Gateway")

# Un circuit breaker por proceso (cada réplica del gateway tiene el suyo).
breaker = CircuitBreaker(config.CB_FALLOS_PARA_ABRIR, config.CB_SEGUNDOS_ABIERTO)

# --- Métricas Prometheus personalizadas (además de las automáticas de cada endpoint) ---
RESPUESTAS = Counter("jarvis_respuestas_total", "Respuestas del chat por fuente", ["fuente"])
CB_ABIERTO = Gauge("jarvis_circuit_breaker_abierto", "1 si el circuit breaker está abierto")
CACHE_HITS = Counter("jarvis_cache_hits_total", "Preguntas respondidas desde la caché")

# Métricas automáticas por endpoint (latencia, cantidad, códigos) expuestas en GET /metrics.
Instrumentator().instrument(app).expose(app, include_in_schema=False)


@app.middleware("http")
async def cabecera_atendido_por(request: Request, call_next):
    """Añade X-Atendido-Por a TODAS las respuestas: en Kubernetes muestra qué réplica respondió."""
    respuesta = await call_next(request)
    respuesta.headers["X-Atendido-Por"] = config.HOSTNAME
    return respuesta


class PeticionChat(BaseModel):
    usuario_id: str
    mensaje: str
    curso: str | None = None


class PeticionRecordatorio(BaseModel):
    usuario_id: str
    texto: str
    fecha_entrega: str  # formato ISO: "2026-12-01" o "2026-12-01T23:59"


def respuesta_modo_basico(fragmentos: list) -> str:
    """Fallback cuando la IA no está: devolvemos lo que encontramos en los sílabos."""
    if not fragmentos:
        return ("El asistente de IA no está disponible ahora y no encontré información "
                "relacionada en los sílabos. Intenta de nuevo en unos minutos.")
    trozos = "\n\n".join(f"• [{f['curso']}] {f['texto'][:400]}…" for f in fragmentos)
    return f"El asistente de IA no está disponible ahora. Esto encontré en los sílabos:\n\n{trozos}"


@app.post("/api/chat")
async def chat(p: PeticionChat):
    inicio = time.perf_counter()
    clave = cache.clave_cache(p.mensaje, p.curso)

    # 1-2) Cache-Aside: primero miramos en Redis.
    guardada = await cache.leer(clave)
    if guardada:
        CACHE_HITS.inc()
        respuesta, fuente = guardada["respuesta"], "cache"
    else:
        # 3) Contexto desde servicio-memoria. Si memoria falla, seguimos con listas vacías.
        try:
            historial = await clientes.historial(p.usuario_id, 6)
        except Exception as e:
            log.warning("No se pudo leer el historial", extra={"datos": {"error": str(e)}})
            historial = []
        try:
            fragmentos = await clientes.buscar(p.mensaje, p.curso, 3)
        except Exception as e:
            log.warning("No se pudo buscar en los sílabos", extra={"datos": {"error": str(e)}})
            fragmentos = []

        # 4) Llamada a la IA protegida por el circuit breaker.
        respuesta, fuente = None, "modo_basico"
        if breaker.puede_pasar():
            try:
                datos = await clientes.generar_respuesta(p.mensaje, historial, fragmentos)
                breaker.registrar_exito()
                respuesta, fuente = datos["respuesta"], "ia"
            except Exception as e:
                breaker.registrar_fallo()
                log.warning("Fallo al llamar a servicio-ia",
                            extra={"datos": {"error": repr(e), "estado_cb": breaker.estado}})
        if respuesta is None:
            respuesta = respuesta_modo_basico(fragmentos)

        # 5) Solo cacheamos respuestas reales de la IA (no las del modo básico).
        if fuente == "ia":
            await cache.guardar(clave, {"respuesta": respuesta})

    CB_ABIERTO.set(1 if breaker.esta_abierto() else 0)
    RESPUESTAS.labels(fuente=fuente).inc()

    # 6) Guardamos la conversación. Si falla, solo lo registramos: NO rompe la respuesta.
    try:
        await clientes.guardar_mensaje(p.usuario_id, "usuario", p.mensaje, None)
        await clientes.guardar_mensaje(p.usuario_id, "asistente", respuesta, fuente)
    except Exception as e:
        log.warning("No se pudo guardar el historial", extra={"datos": {"error": str(e)}})

    # 7) Respuesta final.
    return {"respuesta": respuesta, "fuente": fuente,
            "latencia_ms": round((time.perf_counter() - inicio) * 1000),
            "atendido_por": config.HOSTNAME}


async def reenviar(ruta: str) -> Response:
    """Reenvía un GET a servicio-memoria; si no responde, 503 con mensaje claro."""
    try:
        r = await clientes.reenviar_get(ruta)
        return Response(content=r.content, status_code=r.status_code,
                        media_type=r.headers.get("content-type", "application/json"))
    except Exception as e:
        log.warning("servicio-memoria no disponible", extra={"datos": {"error": str(e)}})
        return JSONResponse({"detalle": "El servicio de memoria no está disponible."}, 503)


@app.get("/api/historial/{usuario_id}")
async def historial(usuario_id: str):
    return await reenviar(f"/mensajes/{usuario_id}?limite=50")


@app.post("/api/documentos")
async def subir_documento(archivo: UploadFile = File(...), curso: str = Form(...)):
    try:
        r = await clientes.subir_documento(archivo.filename, await archivo.read(),
                                           archivo.content_type or "application/pdf", curso)
        return Response(content=r.content, status_code=r.status_code, media_type="application/json")
    except Exception as e:
        log.warning("No se pudo subir el documento", extra={"datos": {"error": str(e)}})
        return JSONResponse({"detalle": "El servicio de memoria no está disponible."}, 503)


@app.get("/api/documentos")
async def listar_documentos():
    return await reenviar("/documentos")


@app.post("/api/recordatorios", status_code=202)
async def crear_recordatorio(p: PeticionRecordatorio):
    """NO llama a memoria: deja el trabajo en la cola y responde 202 de inmediato."""
    tarea = {"id_solicitud": str(uuid.uuid4()), **p.model_dump()}
    try:
        await cache.encolar(config.COLA_RECORDATORIOS, tarea)
    except Exception as e:
        log.error("Redis no disponible: no se pudo encolar", extra={"datos": {"error": str(e)}})
        return JSONResponse({"detalle": "La cola de recordatorios no está disponible. "
                                        "Inténtalo de nuevo en unos segundos."}, 503)
    log.info("Recordatorio encolado", extra={"datos": {"id_solicitud": tarea["id_solicitud"]}})
    return {"estado": "en_cola", "id_solicitud": tarea["id_solicitud"]}


@app.get("/api/recordatorios/{usuario_id}")
async def listar_recordatorios(usuario_id: str):
    return await reenviar(f"/recordatorios/{usuario_id}")


@app.get("/api/estado")
async def estado():
    """Estado para la demo: circuit breaker, réplica que atiende y disponibilidad de Redis."""
    estado_cb = breaker.estado_actual()
    CB_ABIERTO.set(1 if estado_cb == "abierto" else 0)
    return {"circuit_breaker": estado_cb, "fallos_seguidos": breaker.fallos_seguidos,
            "atendido_por": config.HOSTNAME, "redis_disponible": await cache.disponible()}


@app.get("/health")
async def health():
    """Liveness: si el proceso responde, está vivo."""
    return {"estado": "ok"}


@app.get("/ready")
async def ready():
    """
    Readiness. El gateway está listo si el proceso puede atender: sus dependencias tienen
    fallback (sin Redis -> sin caché; sin IA -> modo básico), así que NO lo sacamos del balanceo
    por ellas (evita fallos en cascada). Informamos su estado en el cuerpo.
    """
    return {"estado": "listo", "redis": await cache.disponible(),
            "circuit_breaker": breaker.estado_actual()}
