// Lógica del frontend de Jarvis UTP (JavaScript puro, sin frameworks).
// Todas las llamadas van a /api/..., que Nginx reenvía al api-gateway (mismo origen, sin CORS).

const $ = (id) => document.getElementById(id);
const CURSOS_BASE = ["Servicios Cloud", "Base de Datos"];
const ETIQUETAS = { ia: "IA", cache: "Caché", modo_basico: "Modo básico" };

// ---------- Código de estudiante (guardado en localStorage) ----------
function leerUsuario() {
  try { return localStorage.getItem("jarvis_usuario") || ""; } catch { return ""; }
}
function guardarUsuario(valor) {
  try { localStorage.setItem("jarvis_usuario", valor); } catch { /* modo privado: no pasa nada */ }
}
function usuarioActual() {
  const u = $("usuario").value.trim();
  if (!u) { $("usuario").focus(); throw new Error("Escribe primero tu código de estudiante"); }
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

function avisar(id, texto, tipo) {
  $(id).textContent = texto;
  $(id).className = `ayuda ${tipo || ""}`;
}

// ---------- Chat ----------
function ocultarBienvenida() {
  const b = $("bienvenida");
  if (b) b.remove();
}

// Crea un mensaje: avatar + burbuja (+ etiqueta de fuente, latencia y réplica si es del asistente).
function agregarMensaje(rol, texto, meta) {
  ocultarBienvenida();
  const fila = elemento("div", `mensaje mensaje--${rol}`);
  fila.append(elemento("div", "avatar", rol === "usuario" ? "Tú" : "J"));
  const contenedor = elemento("div");
  const burbuja = elemento("div", "burbuja", texto);
  contenedor.append(burbuja);
  if (meta) {
    const m = elemento("div", "meta");
    m.append(elemento("span", `etiqueta etiqueta--${meta.fuente}`, ETIQUETAS[meta.fuente] || meta.fuente));
    if (meta.latencia_ms !== undefined) m.append(elemento("span", "", `${meta.latencia_ms} ms`));
    if (meta.atendido_por) m.append(elemento("span", "", `· atendido por ${meta.atendido_por}`));
    contenedor.append(m);
  }
  fila.append(contenedor);
  $("mensajes").append(fila);
  $("mensajes").scrollTop = $("mensajes").scrollHeight;
  return { fila, burbuja };
}

function mostrarEscribiendo() {
  const { fila, burbuja } = agregarMensaje("asistente", "");
  const puntos = elemento("span", "escribiendo");
  puntos.append(elemento("span"), elemento("span"), elemento("span"));
  burbuja.append(puntos);
  return fila;
}

async function enviarPregunta(pregunta) {
  let usuario;
  try { usuario = usuarioActual(); } catch (e) { alert(e.message); return; }
  agregarMensaje("usuario", pregunta);
  const escribiendo = mostrarEscribiendo();
  try {
    const d = await pedir("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ usuario_id: usuario, mensaje: pregunta, curso: $("curso").value || null }),
    });
    escribiendo.remove();
    agregarMensaje("asistente", d.respuesta, d);
  } catch (e) {
    escribiendo.remove();
    agregarMensaje("asistente mensaje--error", "No pude contactar con el servidor: " + e.message);
  }
}

$("form-chat").addEventListener("submit", (ev) => {
  ev.preventDefault();
  const pregunta = $("pregunta").value.trim();
  if (!pregunta) return;
  $("pregunta").value = "";
  enviarPregunta(pregunta);
});

// Botones de preguntas sugeridas de la pantalla de bienvenida.
document.querySelectorAll(".sugerencia").forEach((b) =>
  b.addEventListener("click", () => enviarPregunta(b.textContent)));

async function cargarHistorial() {
  const u = $("usuario").value.trim();
  if (!u) return;
  try {
    const mensajes = await pedir(`/api/historial/${encodeURIComponent(u)}`);
    if (!mensajes.length) return;
    $("mensajes").innerHTML = "";
    mensajes.forEach((m) =>
      agregarMensaje(m.rol, m.contenido, m.rol === "asistente" && m.fuente ? { fuente: m.fuente } : null));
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
      const izq = elemento("span", "lista__titulo", d.nombre);
      izq.append(elemento("small", "", `${d.paginas} pág. · ${new Date(d.creado_en).toLocaleDateString("es-PE")}`));
      li.append(izq, elemento("span", "pildora pildora--curso", d.curso));
      lista.append(li);
    });
    if (!docs.length) lista.append(elemento("li", "vacio", "Aún no hay sílabos cargados."));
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

// Zona para elegir o arrastrar el PDF.
const zona = $("zona-archivo");
function mostrarArchivo() {
  const f = $("doc-archivo").files[0];
  $("zona-texto").textContent = f ? `📎 ${f.name}` : "Arrastra un PDF aquí o elige un archivo";
  zona.classList.toggle("lista", !!f);
}
$("doc-archivo").addEventListener("change", mostrarArchivo);
["dragenter", "dragover"].forEach((t) => zona.addEventListener(t, (e) => { e.preventDefault(); zona.classList.add("activa"); }));
["dragleave", "drop"].forEach((t) => zona.addEventListener(t, () => zona.classList.remove("activa")));
zona.addEventListener("drop", (e) => {
  e.preventDefault();
  if (e.dataTransfer.files.length) { $("doc-archivo").files = e.dataTransfer.files; mostrarArchivo(); }
});

$("form-doc").addEventListener("submit", async (ev) => {
  ev.preventDefault();
  const fd = new FormData();
  fd.append("archivo", $("doc-archivo").files[0]);
  fd.append("curso", $("doc-curso").value.trim());
  const boton = ev.submitter; boton.disabled = true;
  avisar("doc-estado", "Subiendo y procesando…");
  try {
    const d = await pedir("/api/documentos", { method: "POST", body: fd });
    avisar("doc-estado", `✔ ${d.nombre}: ${d.paginas} páginas, ${d.fragmentos} fragmentos.`, "ok");
    ev.target.reset();
    mostrarArchivo();
    cargarDocumentos();
  } catch (e) {
    avisar("doc-estado", "✖ " + e.message, "error");
  } finally { boton.disabled = false; }
});

// ---------- Recordatorios ----------
function cuantoFalta(fecha) {
  const dias = Math.ceil((new Date(fecha) - new Date()) / 86400000);
  if (dias < 0) return "vencido";
  if (dias === 0) return "vence hoy";
  if (dias === 1) return "vence mañana";
  return `en ${dias} días`;
}

async function cargarRecordatorios() {
  const u = $("usuario").value.trim();
  const lista = $("recordatorios");
  if (!u) { lista.innerHTML = ""; lista.append(elemento("li", "vacio", "Escribe tu código para ver tus recordatorios.")); return; }
  try {
    const recs = await pedir(`/api/recordatorios/${encodeURIComponent(u)}`);
    lista.innerHTML = "";
    recs.forEach((r) => {
      const li = elemento("li");
      const izq = elemento("span", "lista__titulo", r.texto);
      const fecha = new Date(r.fecha_entrega);
      izq.append(elemento("small", "", `${fecha.toLocaleDateString("es-PE", { weekday: "short", day: "numeric", month: "short" })} · ${cuantoFalta(fecha)}`));
      li.append(izq, elemento("span", `pildora pildora--${r.estado}`, r.estado));
      lista.append(li);
    });
    if (!recs.length) lista.append(elemento("li", "vacio", "Sin recordatorios."));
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
    avisar("rec-estado", "✔ En cola. Aparecerá en unos segundos.", "ok");
    ev.target.reset();
    setTimeout(cargarRecordatorios, 2000);
  } catch (e) {
    avisar("rec-estado", "✖ " + e.message, "error");
  }
});

// ---------- Indicador de estado (cada 5 s) ----------
async function actualizarEstado() {
  const caja = $("estado");
  try {
    const d = await pedir("/api/estado");
    const textos = { cerrado: "IA operativa", abierto: "IA caída · modo básico", "semi-abierto": "IA en prueba" };
    const clases = { cerrado: "ok", abierto: "abierto", "semi-abierto": "semi" };
    caja.className = `estado estado--${clases[d.circuit_breaker] || "desconocido"}`;
    $("estado-texto").textContent = `${textos[d.circuit_breaker]}${d.redis_disponible ? "" : " · sin caché"}`;
    $("estado-replica").textContent = d.atendido_por;
    caja.title = `Circuit breaker: ${d.circuit_breaker} · Redis: ${d.redis_disponible ? "disponible" : "caído"} · Réplica: ${d.atendido_por}`;
  } catch {
    caja.className = "estado estado--abierto";
    $("estado-texto").textContent = "Sin conexión con el gateway";
    $("estado-replica").textContent = "";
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
