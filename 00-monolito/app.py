"""
Jarvis UTP - Versión v0 (MONOLITO).

Todo vive en un solo proceso: chat, historial, documentos y recordatorios.
Es la arquitectura "antes de la nube" que analizamos en la Fase 1 del informe
para justificar por qué la partimos en microservicios.

Ejecutar:  pip install -r requirements.txt && uvicorn app:app --reload
"""
import os
import re
import sqlite3
import time
import unicodedata
from datetime import datetime

from fastapi import FastAPI, File, Form, UploadFile
from fastapi.responses import HTMLResponse
from pydantic import BaseModel
from pypdf import PdfReader

# Base de datos SQLite: un ARCHIVO en el disco de esta máquina (limitación clave).
DB = "jarvis.db"
# Los PDF se guardan en una carpeta local (se pierden si se pierde la máquina).
CARPETA = "uploads"
os.makedirs(CARPETA, exist_ok=True)

app = FastAPI(title="Jarvis UTP - Monolito v0")


def conexion():
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    return con


# Creamos las tablas al iniciar (si no existen).
with conexion() as c:
    c.executescript("""
    CREATE TABLE IF NOT EXISTS mensajes (id INTEGER PRIMARY KEY, usuario_id TEXT,
        rol TEXT, contenido TEXT, creado_en TEXT);
    CREATE TABLE IF NOT EXISTS fragmentos (id INTEGER PRIMARY KEY, documento TEXT,
        curso TEXT, texto TEXT);
    CREATE TABLE IF NOT EXISTS recordatorios (id INTEGER PRIMARY KEY, usuario_id TEXT,
        texto TEXT, fecha_entrega TEXT, estado TEXT);
    """)


def normalizar(texto: str) -> str:
    """Minúsculas y sin tildes, para comparar palabras."""
    t = unicodedata.normalize("NFKD", texto.lower())
    return "".join(ch for ch in t if not unicodedata.combining(ch))


def buscar(pregunta: str, curso: str | None, limite: int = 3) -> list[str]:
    """Búsqueda MUY simple: cuenta cuántas palabras de la pregunta aparecen en cada fragmento."""
    palabras = [p for p in re.findall(r"\w+", normalizar(pregunta)) if len(p) > 3]
    with conexion() as c:
        filas = c.execute("SELECT * FROM fragmentos").fetchall()
    puntuados = []
    for f in filas:
        if curso and f["curso"] != curso:
            continue
        texto_norm = normalizar(f["texto"])
        puntos = sum(texto_norm.count(p) for p in palabras)
        if puntos:
            puntuados.append((puntos, f["texto"]))
    puntuados.sort(reverse=True)
    return [t for _, t in puntuados[:limite]]


class Chat(BaseModel):
    usuario_id: str
    mensaje: str
    curso: str | None = None


class Recordatorio(BaseModel):
    usuario_id: str
    texto: str
    fecha_entrega: str


@app.post("/api/chat")
def chat(datos: Chat):
    inicio = time.time()
    fragmentos = buscar(datos.mensaje, datos.curso)
    # "IA" simulada: dentro del mismo proceso. Si fuera lenta, bloquearía TODO lo demás.
    if fragmentos:
        respuesta = "Según el sílabo: " + fragmentos[0][:300] + "…"
    else:
        respuesta = "No encontré información sobre eso en los sílabos cargados."
    ahora = datetime.now().isoformat()
    with conexion() as c:
        c.execute("INSERT INTO mensajes (usuario_id, rol, contenido, creado_en) VALUES (?,?,?,?)",
                  (datos.usuario_id, "usuario", datos.mensaje, ahora))
        c.execute("INSERT INTO mensajes (usuario_id, rol, contenido, creado_en) VALUES (?,?,?,?)",
                  (datos.usuario_id, "asistente", respuesta, ahora))
    return {"respuesta": respuesta, "latencia_ms": int((time.time() - inicio) * 1000)}


@app.get("/api/historial/{usuario_id}")
def historial(usuario_id: str):
    with conexion() as c:
        filas = c.execute("SELECT rol, contenido, creado_en FROM mensajes WHERE usuario_id=? "
                          "ORDER BY id", (usuario_id,)).fetchall()
    return [dict(f) for f in filas]


@app.post("/api/documentos")
async def subir(archivo: UploadFile = File(...), curso: str = Form(...)):
    ruta = os.path.join(CARPETA, archivo.filename)
    with open(ruta, "wb") as f:          # Guardado en el disco LOCAL
        f.write(await archivo.read())
    texto = "\n".join(p.extract_text() or "" for p in PdfReader(ruta).pages)
    trozos = [texto[i:i + 800] for i in range(0, len(texto), 700)]  # 800 car. con solape de 100
    with conexion() as c:
        c.executemany("INSERT INTO fragmentos (documento, curso, texto) VALUES (?,?,?)",
                      [(archivo.filename, curso, t) for t in trozos if t.strip()])
    return {"nombre": archivo.filename, "fragmentos": len(trozos)}


@app.get("/api/documentos")
def documentos():
    with conexion() as c:
        filas = c.execute("SELECT documento, curso, COUNT(*) AS fragmentos FROM fragmentos "
                          "GROUP BY documento, curso").fetchall()
    return [dict(f) for f in filas]


@app.post("/api/recordatorios")
def crear_recordatorio(r: Recordatorio):
    # SÍNCRONO: el usuario espera mientras se "procesa" (simulamos un envío lento de 2 s).
    time.sleep(2)
    with conexion() as c:
        c.execute("INSERT INTO recordatorios (usuario_id, texto, fecha_entrega, estado) "
                  "VALUES (?,?,?,?)", (r.usuario_id, r.texto, r.fecha_entrega, "pendiente"))
    return {"estado": "creado"}


@app.get("/api/recordatorios/{usuario_id}")
def listar_recordatorios(usuario_id: str):
    with conexion() as c:
        filas = c.execute("SELECT texto, fecha_entrega, estado FROM recordatorios "
                          "WHERE usuario_id=? ORDER BY fecha_entrega", (usuario_id,)).fetchall()
    return [dict(f) for f in filas]


# Página HTML mínima servida por el MISMO proceso.
PAGINA = """<!DOCTYPE html><html lang="es"><head><meta charset="utf-8">
<title>Jarvis UTP v0</title><style>body{font-family:sans-serif;max-width:700px;margin:2rem auto}
#chat div{margin:.3rem 0;padding:.4rem;border-radius:6px;background:#eef}</style></head><body>
<h1>Jarvis UTP · Monolito v0</h1>
<p>Usuario: <input id="u" value="u001"> Curso: <input id="c" placeholder="Servicios Cloud"></p>
<div id="chat"></div>
<input id="m" size="60" placeholder="Escribe tu pregunta"><button onclick="enviar()">Enviar</button>
<h3>Subir sílabo</h3><input type="file" id="f" accept="application/pdf">
<button onclick="subir()">Subir</button> <span id="s"></span>
<h3>Recordatorio</h3><input id="rt" placeholder="Tarea"><input id="rf" type="date">
<button onclick="recordar()">Crear (tarda 2 s)</button> <span id="r"></span>
<script>
const $=id=>document.getElementById(id);
async function enviar(){const r=await fetch('/api/chat',{method:'POST',headers:{'Content-Type':'application/json'},
 body:JSON.stringify({usuario_id:$('u').value,mensaje:$('m').value,curso:$('c').value||null})});
 const d=await r.json();const e=document.createElement('div');e.textContent='Tú: '+$('m').value+' → '+d.respuesta;$('chat').append(e);}
async function subir(){const fd=new FormData();fd.append('archivo',$('f').files[0]);fd.append('curso',$('c').value||'General');
 const r=await fetch('/api/documentos',{method:'POST',body:fd});$('s').textContent=JSON.stringify(await r.json());}
async function recordar(){$('r').textContent='esperando…';const r=await fetch('/api/recordatorios',{method:'POST',
 headers:{'Content-Type':'application/json'},body:JSON.stringify({usuario_id:$('u').value,texto:$('rt').value,fecha_entrega:$('rf').value})});
 $('r').textContent=JSON.stringify(await r.json());}
</script></body></html>"""


@app.get("/", response_class=HTMLResponse)
def inicio():
    return PAGINA
