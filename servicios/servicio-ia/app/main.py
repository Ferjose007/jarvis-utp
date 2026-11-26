"""
servicio-ia: genera las respuestas del asistente.

Modos (variable IA_MODO):
  - mock   -> respuesta local basada en el contexto. No necesita internet ni clave.
  - gemini -> usa la API de Gemini con el SDK oficial google-genai.

Incluye /admin/falla para SIMULAR una caída y demostrar el circuit breaker del gateway.
"""
import hashlib
import re
import time
import unicodedata

from fastapi import FastAPI, Header
from fastapi.responses import JSONResponse
from prometheus_fastapi_instrumentator import Instrumentator
from pydantic import BaseModel

from . import config

log = config.configurar_logs()
app = FastAPI(title="Jarvis UTP - Servicio IA")
Instrumentator().instrument(app).expose(app, include_in_schema=False)

SYSTEM_PROMPT = ("Eres Jarvis UTP, asistente académico. Responde en español, de forma breve, "
                 "basándote en el contexto de los sílabos; si no está en el contexto, dilo.")

# Falla simulada: vive en memoria del proceso. En Kubernetes afecta solo al pod que la recibe.
estado = {"falla_simulada": False}

# Si piden Gemini pero no hay clave, avisamos y usamos mock (la demo nunca debe romperse).
modo = config.IA_MODO
cliente_gemini = None
if modo == "gemini":
    if not config.GEMINI_API_KEY:
        log.warning("IA_MODO=gemini pero GEMINI_API_KEY está vacía: se usará el modo mock")
        modo = "mock"
    else:
        from google import genai  # import aquí: solo se carga si de verdad usamos Gemini
        cliente_gemini = genai.Client(api_key=config.GEMINI_API_KEY)
log.info("servicio-ia iniciado", extra={"datos": {"modo": modo}})


class PeticionGenerar(BaseModel):
    pregunta: str
    historial: list = []
    contexto: list = []


class PeticionFalla(BaseModel):
    activar: bool


def trabajo_cpu(milisegundos: int) -> None:
    """
    Simula el costo de "pensar" la respuesta: calcula hashes en bucle durante N ms.
    Así el modo mock consume CPU real y en MD-04 el HPA puede escalar por uso de CPU.
    """
    fin = time.perf_counter() + milisegundos / 1000
    dato = b"jarvis-utp"
    while time.perf_counter() < fin:
        dato = hashlib.sha256(dato).digest()


def generar_mock(p: PeticionGenerar) -> str:
    trabajo_cpu(config.MOCK_CPU_MS)
    if not p.contexto:
        return (f"No encontré información sobre «{p.pregunta}» en los sílabos cargados. "
                "Prueba a subir el sílabo del curso o a reformular la pregunta.")
    # Elegimos, del fragmento más relevante, las 2 oraciones que comparten más palabras con la pregunta.
    mejor = p.contexto[0]
    oraciones = [o.strip() for o in re.split(r"(?<=[.!?])\s+", " ".join(str(mejor.get("texto", "")).split()))
                 if o.strip()]
    palabras = {w for w in re.findall(r"\w+", sin_tildes(p.pregunta)) if len(w) > 3}
    puntaje = lambda o: sum(1 for w in re.findall(r"\w+", sin_tildes(o)) if w in palabras)
    elegidas = sorted(oraciones, key=puntaje, reverse=True)[:2]
    texto = " ".join(o for o in oraciones if o in elegidas)[:400]  # en su orden original
    return f"Según el sílabo de {mejor.get('curso', 'tu curso')}: {texto}"


def sin_tildes(texto: str) -> str:
    t = unicodedata.normalize("NFKD", texto.lower())
    return "".join(ch for ch in t if not unicodedata.combining(ch))


def generar_gemini(p: PeticionGenerar) -> str:
    from google.genai import types
    contexto = "\n\n".join(f"[{c.get('curso')}] {c.get('texto')}" for c in p.contexto) or "(vacío)"
    historial = "\n".join(f"{m.get('rol')}: {m.get('contenido')}" for m in p.historial) or "(vacío)"
    contenido = (f"Contexto de los sílabos:\n{contexto}\n\nConversación previa:\n{historial}\n\n"
                 f"Pregunta del estudiante: {p.pregunta}")
    r = cliente_gemini.models.generate_content(
        model=config.GEMINI_MODELO, contents=contenido,
        config=types.GenerateContentConfig(system_instruction=SYSTEM_PROMPT))
    return r.text or "No pude generar una respuesta."


@app.post("/generar")
def generar(p: PeticionGenerar):
    # 'def' (no async): FastAPI lo ejecuta en un hilo aparte y el trabajo de CPU no bloquea /health.
    if estado["falla_simulada"]:
        return JSONResponse({"detalle": "Falla simulada activa"}, status_code=503)
    try:
        respuesta = generar_gemini(p) if modo == "gemini" else generar_mock(p)
    except Exception as e:
        log.error("Error generando respuesta", extra={"datos": {"error": repr(e)}})
        return JSONResponse({"detalle": "Error del proveedor de IA"}, status_code=502)
    modelo = config.GEMINI_MODELO if modo == "gemini" else "mock"
    return {"respuesta": respuesta, "modelo": modelo, "modo": modo}


@app.post("/admin/falla")
def admin_falla(p: PeticionFalla, x_admin_token: str = Header(default="")):
    """Activa/desactiva la caída simulada. Requiere la cabecera X-Admin-Token."""
    if not config.ADMIN_TOKEN or x_admin_token != config.ADMIN_TOKEN:
        return JSONResponse({"detalle": "Token de administración inválido"}, status_code=401)
    estado["falla_simulada"] = p.activar
    log.warning("Falla simulada cambiada", extra={"datos": {"activa": p.activar}})
    return {"falla_simulada": p.activar}


@app.get("/health")
def health():
    return {"estado": "ok"}


@app.get("/ready")
def ready():
    """No está listo mientras la falla simulada esté activa (Kubernetes dejaría de enviarle tráfico)."""
    if estado["falla_simulada"]:
        return JSONResponse({"estado": "no_listo", "motivo": "falla simulada"}, status_code=503)
    return {"estado": "listo", "modo": modo}
