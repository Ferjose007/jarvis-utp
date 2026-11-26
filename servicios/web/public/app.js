// Lógica del frontend de Jarvis UTP (JavaScript puro, sin frameworks).
// Todas las llamadas van a /api/..., que Nginx reenvía al api-gateway (mismo origen, sin CORS).

const $ = (id) => document.getElementById(id);
const CURSOS_BASE = ["Servicios Cloud", "Base de Datos"];

// ---------- Código de estudiante (guardado en localStorage) ----------
function leerUsuario() {
  try { return localStorage.getItem("jarvis_usuario") || ""; } catch { return ""; }
}
function guardarUsuario(valor) {
  try { localStorage.setItem("jarvis_usuario", valor); } catch { /* modo privado: no pasa nada */ }
}
function usuarioActual() {
  const u = $("usuario").value.trim();
  if (!u) { $("usuario").focus(); throw new Error("Escribe tu código de estudiante"); }
  return u;
}

// ---------- Utilidades ----------
async function pedir(url, opciones = {}) {
  const r = await fetch(url, opciones);
  let datos = null;
  try { datos = await r.json(); } catch { /* respuesta sin JSON */ }
  if (!r.ok) throw new Error((datos && datos.detalle) || `Error ${r.status}`);
  return datos;
}

function elemento(etiqueta, clase, texto) {
  const e = document.createElement(etiqueta);
  if (clase) e.className = clase;
  if (texto !== undefined) e.textContent = texto; // textContent: evita inyección de HTML
  return e;
}

const ETIQUETAS = { ia: "🤖 IA", cache: "⚡ Caché", modo_basico: "🛟 Modo básico" };

function agregarBurbuja(rol, texto, meta) {
  const b = elemento("div", `burbuja burbuja--${rol}`, texto);
  if (meta) {
    const m = elemento("div", "meta");
    m.append(elemento("span", `etiqueta etiqueta--${meta.fuente}`, ETIQUETAS[meta.fuente] || meta.fuente));
    if (meta.latencia_ms !== undefined) m.append(elemento("span", "", `${meta.latencia_ms} ms`));
    if (meta.atendido_por) m.append(elemento("span", "", `atendido por ${meta.atendido_por}`));
    b.append(m);
  }
  $("mensajes").append(b);
  $("mensajes").scrollTop = $("mensajes").scrollHeight;
  return b;
}

// ---------- Chat ----------
$("form-chat").addEventListener("submit", async (ev) => {
  ev.preventDefault();
  let usuario;
  try { usuario = usuarioActual(); } catch (e) { alert(e.message); return; }
  const pregunta = $("pregunta").value.trim();
  if (!pregunta) return;
  agregarBurbuja("usuario", pregunta);
  $("pregunta").value = "";
  const pensando = agregarBurbuja("asistente burbuja--pensando", "Jarvis está pensando…");
  try {
    const d = await pedir("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ usuario_id: usuario, mensaje: pregunta, curso: $("curso").value || null }),
    });
    pensando.remove();
    agregarBurbuja("asistente", d.respuesta, d);
  } catch (e) {
    pensando.remove();
    agregarBurbuja("asistente", "No pude contactar con el servidor: " + e.message);
  }
});

async function cargarHistorial() {
  const u = $("usuario").value.trim();
  if (!u) return;
  try {
    const mensajes = await pedir(`/api/historial/${encodeURIComponent(u)}`);
    if (!mensajes.length) return;
    $("mensajes").innerHTML = "";
    mensajes.forEach((m) =>
      agregarBurbuja(m.rol, m.contenido, m.rol === "asistente" && m.fuente ? { fuente: m.fuente } : null));
  } catch { /* si memoria no está, el chat sigue funcionando */ }
}

// ---------- Documentos ----------
async function cargarDocumentos() {
  try {
    const docs = await pedir("/api/documentos");
    const lista = $("documentos");
    lista.innerHTML = "";
    docs.forEach((d) => {
      const li = elemento("li");
      li.append(elemento("span", "", d.nombre), elemento("small", "", `${d.curso} · ${d.paginas} pág.`));
      lista.append(li);
    });
    if (!docs.length) lista.append(elemento("li", "", "Aún no hay sílabos."));
    actualizarCursos(docs.map((d) => d.curso));
  } catch {
    actualizarCursos([]);
  }
}

function actualizarCursos(cursosDocs) {
  const cursos = [...new Set([...CURSOS_BASE, ...cursosDocs])].sort();
  const sel = $("curso");
  const elegido = sel.value;
  sel.innerHTML = '<option value="">Todos los cursos</option>';
  cursos.forEach((c) => sel.append(new Option(c, c)));
  sel.value = elegido;
  $("lista-cursos").innerHTML = "";
  cursos.forEach((c) => $("lista-cursos").append(new Option(c)));
}

$("form-doc").addEventListener("submit", async (ev) => {
  ev.preventDefault();
  const fd = new FormData();
  fd.append("archivo", $("doc-archivo").files[0]);
  fd.append("curso", $("doc-curso").value.trim());
  const boton = ev.submitter; boton.disabled = true;
  $("doc-estado").textContent = "Subiendo y procesando…";
  try {
    const d = await pedir("/api/documentos", { method: "POST", body: fd });
    $("doc-estado").textContent = `✔ ${d.nombre}: ${d.paginas} páginas, ${d.fragmentos} fragmentos.`;
    ev.target.reset();
    cargarDocumentos();
  } catch (e) {
    $("doc-estado").textContent = "✖ " + e.message;
  } finally { boton.disabled = false; }
});

// ---------- Recordatorios ----------
async function cargarRecordatorios() {
  const u = $("usuario").value.trim();
  const lista = $("recordatorios");
  if (!u) { lista.innerHTML = ""; return; }
  try {
    const recs = await pedir(`/api/recordatorios/${encodeURIComponent(u)}`);
    lista.innerHTML = "";
    recs.forEach((r) => {
      const li = elemento("li");
      const izq = elemento("span", "", r.texto);
      izq.append(document.createElement("br"), elemento("small", "", new Date(r.fecha_entrega).toLocaleString("es-PE")));
      li.append(izq, elemento("span", `pildora pildora--${r.estado}`, r.estado));
      lista.append(li);
    });
    if (!recs.length) lista.append(elemento("li", "", "Sin recordatorios."));
  } catch { /* memoria caída: mantenemos la lista anterior */ }
}

$("form-rec").addEventListener("submit", async (ev) => {
  ev.preventDefault();
  let usuario;
  try { usuario = usuarioActual(); } catch (e) { alert(e.message); return; }
  try {
    await pedir("/api/recordatorios", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ usuario_id: usuario, texto: $("rec-texto").value.trim(), fecha_entrega: $("rec-fecha").value }),
    });
    // 202 Accepted: quedó en la cola; el worker lo guardará en segundos.
    $("rec-estado").textContent = "✔ En cola. Aparecerá en unos segundos.";
    ev.target.reset();
    setTimeout(cargarRecordatorios, 2000);
  } catch (e) {
    $("rec-estado").textContent = "✖ " + e.message;
  }
});

// ---------- Indicador de estado (cada 5 s) ----------
async function actualizarEstado() {
  const caja = $("estado");
  try {
    const d = await pedir("/api/estado");
    const textos = { cerrado: "IA operativa", abierto: "IA caída · circuito ABIERTO", "semi-abierto": "IA en prueba · semi-abierto" };
    const clases = { cerrado: "ok", abierto: "abierto", "semi-abierto": "semi" };
    caja.className = `estado estado--${clases[d.circuit_breaker] || "desconocido"}`;
    $("estado-texto").textContent = `${textos[d.circuit_breaker]} · Redis ${d.redis_disponible ? "✔" : "✖"} · ${d.atendido_por}`;
  } catch {
    caja.className = "estado estado--abierto";
    $("estado-texto").textContent = "Sin conexión con el gateway";
  }
}

// ---------- Inicio ----------
$("usuario").value = leerUsuario();
$("usuario").addEventListener("change", () => {
  guardarUsuario($("usuario").value.trim());
  cargarHistorial();
  cargarRecordatorios();
});
cargarDocumentos();
cargarHistorial();
cargarRecordatorios();
actualizarEstado();
setInterval(actualizarEstado, 5000);
