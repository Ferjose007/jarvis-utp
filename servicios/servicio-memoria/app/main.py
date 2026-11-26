"""
servicio-memoria: el único servicio que habla con PostgreSQL y con el almacenamiento de archivos.

Guarda: historial de mensajes, documentos (sílabos) y sus fragmentos, y recordatorios.
Ofrece búsqueda full-text en español sobre los sílabos.
"""
import re
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import JSONResponse
from prometheus_fastapi_instrumentator import Instrumentator
from pydantic import BaseModel
from sqlalchemy import func, select

from . import almacenamiento, config, db, pdf
from .db import Documento, Fragmento, Mensaje, Recordatorio, Sesion

log = config.configurar_logs()
ZONA = ZoneInfo(config.ZONA_HORARIA)


@asynccontextmanager
async def ciclo_de_vida(_app: FastAPI):
    db.iniciar_bd()  # reintenta la conexión y crea las tablas antes de aceptar tráfico
    yield


app = FastAPI(title="Jarvis UTP - Servicio Memoria", lifespan=ciclo_de_vida)
Instrumentator().instrument(app).expose(app, include_in_schema=False)


# ---------- Esquemas de entrada ----------
class NuevoMensaje(BaseModel):
    usuario_id: str
    rol: str
    contenido: str
    fuente: str | None = None


class NuevoRecordatorio(BaseModel):
    usuario_id: str
    texto: str
    fecha_entrega: str
    id_solicitud: str | None = None


class CambioEstado(BaseModel):
    estado: str


def a_fecha(valor: str) -> datetime:
    """'2026-12-01' -> 1/12/2026 23:59 hora de Lima. Acepta también fecha y hora ISO."""
    try:
        fecha = datetime.fromisoformat(valor)
    except ValueError:
        raise HTTPException(422, "fecha_entrega debe tener formato AAAA-MM-DD o ISO 8601")
    if len(valor) == 10:  # solo fecha: la entrega vence al final de ese día
        fecha = fecha.replace(hour=23, minute=59)
    return fecha if fecha.tzinfo else fecha.replace(tzinfo=ZONA)


def recordatorio_dict(r: Recordatorio) -> dict:
    return {"id": r.id, "usuario_id": r.usuario_id, "texto": r.texto,
            "fecha_entrega": r.fecha_entrega.astimezone(ZONA).isoformat(),
            "estado": r.estado, "creado_en": r.creado_en.isoformat()}


# ---------- Historial ----------
@app.post("/mensajes", status_code=201)
def crear_mensaje(m: NuevoMensaje):
    if m.rol not in ("usuario", "asistente"):
        raise HTTPException(422, "rol debe ser 'usuario' o 'asistente'")
    with Sesion.begin() as s:
        s.add(Mensaje(**m.model_dump()))
    return {"estado": "guardado"}


@app.get("/mensajes/{usuario_id}")
def listar_mensajes(usuario_id: str, limite: int = 6):
    with Sesion() as s:
        filas = s.scalars(select(Mensaje).where(Mensaje.usuario_id == usuario_id)
                          .order_by(Mensaje.id.desc()).limit(limite)).all()
    # Pedimos los más recientes y los devolvemos en orden cronológico.
    return [{"rol": m.rol, "contenido": m.contenido, "fuente": m.fuente,
             "creado_en": m.creado_en.isoformat()} for m in reversed(filas)]


# ---------- Documentos ----------
@app.post("/documentos", status_code=201)
def subir_documento(archivo: UploadFile = File(...), curso: str = Form(...)):
    contenido = archivo.file.read()
    try:
        texto, paginas = pdf.extraer_texto(contenido)
    except Exception:
        raise HTTPException(422, "El archivo no es un PDF válido")
    ruta = almacenamiento.guardar(archivo.filename, contenido)
    trozos = pdf.fragmentar(texto)
    with Sesion.begin() as s:
        doc = Documento(nombre=archivo.filename, curso=curso, ruta_archivo=ruta, paginas=paginas)
        s.add(doc)
        s.flush()  # para obtener doc.id antes de insertar los fragmentos
        s.add_all([Fragmento(documento_id=doc.id, curso=curso, texto=t) for t in trozos])
    log.info("Documento guardado", extra={"datos": {"nombre": archivo.filename, "curso": curso,
                                                    "paginas": paginas, "fragmentos": len(trozos)}})
    return {"id": doc.id, "nombre": doc.nombre, "curso": curso, "paginas": paginas,
            "fragmentos": len(trozos)}


@app.get("/documentos")
def listar_documentos():
    with Sesion() as s:
        docs = s.scalars(select(Documento).order_by(Documento.id.desc())).all()
    return [{"id": d.id, "nombre": d.nombre, "curso": d.curso, "paginas": d.paginas,
             "creado_en": d.creado_en.isoformat()} for d in docs]


@app.get("/buscar")
def buscar(q: str, curso: str | None = None, limite: int = 3):
    """
    Búsqueda full-text: convertimos la pregunta en 'palabra1 | palabra2 | ...' (OR) para que
    basta con que coincidan algunas palabras; ts_rank ordena por relevancia.
    """
    palabras = [p for p in re.findall(r"\w+", q.lower()) if len(p) > 2]
    if not palabras:
        return []
    consulta = func.to_tsquery("spanish", " | ".join(palabras))
    rango = func.ts_rank(Fragmento.busqueda, consulta).label("rango")
    sentencia = (select(Fragmento.texto, Fragmento.curso, rango)
                 .where(Fragmento.busqueda.op("@@")(consulta))
                 .order_by(rango.desc()).limit(limite))
    if curso:
        sentencia = sentencia.where(func.lower(Fragmento.curso) == curso.lower())
    with Sesion() as s:
        filas = s.execute(sentencia).all()
    return [{"texto": f.texto, "curso": f.curso, "rango": round(float(f.rango), 4)} for f in filas]


# ---------- Recordatorios ----------
@app.post("/recordatorios", status_code=201)
def crear_recordatorio(r: NuevoRecordatorio):
    with Sesion.begin() as s:
        # Idempotencia: si el worker reintenta la misma solicitud, devolvemos la existente.
        if r.id_solicitud:
            existente = s.scalar(select(Recordatorio)
                                 .where(Recordatorio.id_solicitud == r.id_solicitud))
            if existente:
                return recordatorio_dict(existente)
        nuevo = Recordatorio(usuario_id=r.usuario_id, texto=r.texto, id_solicitud=r.id_solicitud,
                             fecha_entrega=a_fecha(r.fecha_entrega), estado="pendiente")
        s.add(nuevo)
        s.flush()
        return recordatorio_dict(nuevo)


# OJO: esta ruta va ANTES de /recordatorios/{usuario_id} para que "vencidos" no se tome como usuario.
@app.get("/recordatorios/vencidos")
def recordatorios_vencidos():
    """Pendientes cuya entrega es dentro de las próximas 24 h (o ya pasó sin avisar)."""
    limite = datetime.now(timezone.utc) + timedelta(hours=24)
    with Sesion() as s:
        filas = s.scalars(select(Recordatorio).where(Recordatorio.estado == "pendiente",
                                                     Recordatorio.fecha_entrega <= limite)).all()
    return [recordatorio_dict(r) for r in filas]


@app.get("/recordatorios/{usuario_id}")
def listar_recordatorios(usuario_id: str):
    with Sesion() as s:
        filas = s.scalars(select(Recordatorio).where(Recordatorio.usuario_id == usuario_id)
                          .order_by(Recordatorio.fecha_entrega)).all()
    return [recordatorio_dict(r) for r in filas]


@app.patch("/recordatorios/{recordatorio_id}")
def cambiar_estado(recordatorio_id: int, c: CambioEstado):
    if c.estado not in ("pendiente", "notificado"):
        raise HTTPException(422, "estado debe ser 'pendiente' o 'notificado'")
    with Sesion.begin() as s:
        r = s.get(Recordatorio, recordatorio_id)
        if not r:
            raise HTTPException(404, "Recordatorio no encontrado")
        r.estado = c.estado
        return recordatorio_dict(r)


# ---------- Salud ----------
@app.get("/health")
def health():
    return {"estado": "ok"}


@app.get("/ready")
def ready():
    """Listo solo si PostgreSQL responde a SELECT 1."""
    if db.bd_disponible():
        return {"estado": "listo", "almacenamiento": config.STORAGE_BACKEND}
    return JSONResponse({"estado": "no_listo", "motivo": "PostgreSQL no responde"}, status_code=503)
