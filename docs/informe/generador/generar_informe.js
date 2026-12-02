/*
 * Genera el informe en Word (docs/informe/Informe_Jarvis_UTP.docx) a partir de los
 * archivos Markdown de docs/informe/. Así el texto se edita en Markdown (junto al código)
 * y el Word se regenera al terminar cada MD.
 *
 * Uso (desde esta carpeta):  npm install   ->   node generar_informe.js
 * Al abrirlo, Word pregunta si desea actualizar los campos: responder "Sí" para rellenar el índice
 * (o clic derecho sobre el índice -> "Actualizar campos" -> "Actualizar toda la tabla").
 *
 * Markdown admitido: # ## ### títulos, párrafos, tablas |, listas "- " y "1. ",
 * **negrita**, *cursiva*, `código`, [texto](url), "> nota" y [EVIDENCIA: ...].
 * Directiva: <!-- incluir: archivo.md --> inserta otro archivo un nivel más abajo.
 */
const fs = require("fs");
const path = require("path");
const {
  AlignmentType, BorderStyle, Document, Footer, Header, HeadingLevel, LevelFormat, Packer,
  ImageRun, PageBreak, PageNumber, Paragraph, ShadingType, Table, TableCell, TableOfContents, TableRow,
  TextRun, WidthType,
} = require("docx");

const DIR = path.join(__dirname, "..");
const SALIDA = path.join(DIR, "Informe_Jarvis_UTP.docx");

// ---------------- Configuración del documento ----------------
// Datos de la carátula: reemplazar los textos entre corchetes.
const CARATULA = {
  universidad: "Universidad Tecnológica del Perú",
  facultad: "Facultad de Ingeniería",
  curso: "Servicios Cloud",
  titulo: "Jarvis UTP: diseño, contenedorización y despliegue de una arquitectura cloud altamente disponible, resiliente y escalable",
  tipo: "Informe del proyecto final",
  integrantes: [
    "[Apellidos, Nombres – Código]",
    "[Apellidos, Nombres – Código]",
    "[Apellidos, Nombres – Código]",
    "[Apellidos, Nombres – Código]",
    "[Apellidos, Nombres – Código]",
  ],
  docente: "[Nombre del docente]",
  seccion: "[Sección]",
  lugarFecha: "Lima, [fecha de entrega]",
};

// Capítulos en orden. numerar: false -> capítulo sin número (Referencias, Anexos).
const CAPITULOS = [
  { archivo: "introduccion.md" },
  { archivo: "fase1_analisis.md" },
  { archivo: "fase2_microservicios.md", titulo: "Fase 2: Microservicios y contenedores" },
  { archivo: "fase2_infraestructura.md" },
  { archivo: "fase3_resiliencia.md" },
  { archivo: "conclusiones.md" },
  { archivo: "referencias.md", numerar: false, lista: "referencias" },
  { archivo: "../evidencias/LISTA_CAPTURAS.md", numerar: false, titulo: "Anexo A. Lista de capturas de evidencia" },
];

// ---------------- Estilo ----------------
const FUENTE = "Arial";
const COLOR = "8A1538";              // granate, el mismo de la interfaz
const ANCHO_TEXTO = 11906 - 2 * 1418; // A4 con márgenes de 2,5 cm -> 9070 DXA
const BORDE = { style: BorderStyle.SINGLE, size: 4, color: "BFBFBF" };
const BORDES = { top: BORDE, bottom: BORDE, left: BORDE, right: BORDE };

// ---------------- Texto con formato en línea ----------------
function runs(texto, base = {}) {
  texto = texto.replace(/\[([^\]]+)\]\((https?:[^)]+)\)/g, "$1 ($2)"); // [texto](url) -> texto (url)
  const partes = [];
  const re = /(\*\*[^*]+\*\*|`[^`]+`|\*[^*\s][^*]*\*)/g;
  let ultimo = 0, m;
  while ((m = re.exec(texto))) {
    if (m.index > ultimo) partes.push(new TextRun({ text: texto.slice(ultimo, m.index), ...base }));
    const t = m[0];
    if (t.startsWith("**")) partes.push(new TextRun({ text: t.slice(2, -2), bold: true, ...base }));
    else if (t.startsWith("`")) partes.push(new TextRun({ text: t.slice(1, -1), font: "Consolas", size: base.size ? base.size - 1 : 20, ...omit(base, "size") }));
    else partes.push(new TextRun({ text: t.slice(1, -1), italics: true, ...base }));
    ultimo = m.index + t.length;
  }
  if (ultimo < texto.length) partes.push(new TextRun({ text: texto.slice(ultimo), ...base }));
  return partes;
}
const omit = (o, k) => Object.fromEntries(Object.entries(o).filter(([c]) => c !== k));

// ---------------- Tablas ----------------
function tabla(filas) {
  const celdas = filas.map((f) => f.replace(/^\||\|$/g, "").split("|").map((c) => c.trim()));
  const n = celdas[0].length;
  // Ancho de cada columna proporcional a su texto más largo (con mínimo y máximo razonables).
  const largo = Array.from({ length: n }, (_, i) =>
    Math.min(60, Math.max(8, ...celdas.map((f) => (f[i] || "").replace(/[*`]/g, "").length))));
  const total = largo.reduce((a, b) => a + b, 0);
  const anchos = largo.map((l) => Math.floor((l / total) * ANCHO_TEXTO));
  anchos[n - 1] += ANCHO_TEXTO - anchos.reduce((a, b) => a + b, 0);
  return new Table({
    width: { size: ANCHO_TEXTO, type: WidthType.DXA },
    columnWidths: anchos,
    rows: celdas.map((fila, r) => new TableRow({
      tableHeader: r === 0,
      cantSplit: true,
      children: anchos.map((ancho, i) => new TableCell({
        width: { size: ancho, type: WidthType.DXA },
        borders: BORDES,
        margins: { top: 50, bottom: 50, left: 90, right: 90 },
        shading: r === 0 ? { type: ShadingType.CLEAR, fill: COLOR, color: "auto" }
          : r % 2 === 0 ? { type: ShadingType.CLEAR, fill: "F6EEF1", color: "auto" } : undefined,
        children: [new Paragraph({
          spacing: { before: 0, after: 0, line: 252 },
          children: runs(fila[i] || "", r === 0 ? { bold: true, color: "FFFFFF", size: 19 } : { size: 19 }),
        })],
      })),
    })),
  });
}

// ---------------- Imágenes ----------------
// Lee ancho y alto de un PNG (cabecera IHDR) para escalarlo al ancho del texto sin deformarlo.
function imagen(ruta, pie) {
  const datos = fs.readFileSync(ruta);
  const ancho = datos.readUInt32BE(16), alto = datos.readUInt32BE(20);
  const anchoPx = Math.round((ANCHO_TEXTO / 1440) * 96); // ancho del texto en píxeles (96 ppp)
  const altoPx = Math.round(anchoPx * (alto / ancho));
  return [
    new Paragraph({
      alignment: AlignmentType.CENTER, keepNext: true, spacing: { before: 120, after: 60 },
      children: [new ImageRun({ type: "png", data: datos, transformation: { width: anchoPx, height: altoPx } })],
    }),
    new Paragraph({
      alignment: AlignmentType.CENTER, spacing: { after: 200 },
      children: [new TextRun({ text: pie, italics: true, size: 19, color: "595959" })],
    }),
  ];
}

// ---------------- Conversión Markdown -> elementos de Word ----------------
let numCap = 0, numSec = 0, numSub = 0, listaNum = 0;

function titulo(nivel, texto, numerar) {
  texto = texto.replace(/^\d+(\.\d+)*\.?\s+/, "").replace(/\s·\s/, ": "); // quita la numeración manual
  let prefijo = "";
  if (numerar) {
    if (nivel === 1) { numCap++; numSec = 0; numSub = 0; prefijo = `${numCap}. `; }
    if (nivel === 2) { numSec++; numSub = 0; prefijo = `${numCap}.${numSec}. `; }
    if (nivel === 3) { numSub++; prefijo = `${numCap}.${numSec}.${numSub}. `; }
  }
  const niveles = [HeadingLevel.HEADING_1, HeadingLevel.HEADING_2, HeadingLevel.HEADING_3];
  return new Paragraph({
    heading: niveles[Math.min(nivel, 3) - 1],
    pageBreakBefore: nivel === 1,
    children: [new TextRun(prefijo + texto)],
  });
}

function convertir(archivo, { desplazar = 0, numerar = true, tituloForzado, lista } = {}) {
  const lineas = fs.readFileSync(path.join(DIR, archivo), "utf8").replace(/\r/g, "").split("\n");
  const salida = [];
  let parrafo = [];
  const cerrarParrafo = () => {
    if (parrafo.length) salida.push(new Paragraph({ style: "Cuerpo", children: runs(parrafo.join(" ")) }));
    parrafo = [];
  };
  let enLista = false;
  for (let i = 0; i < lineas.length; i++) {
    const l = lineas[i];
    const inc = l.match(/^<!--\s*incluir:\s*(\S+)\s*-->/);
    if (inc) { cerrarParrafo(); salida.push(...convertir(inc[1], { desplazar: desplazar + 1, numerar })); continue; }
    const h = l.match(/^(#{1,3})\s+(.*)/);
    if (h) {
      cerrarParrafo();
      const nivel = h[1].length + desplazar;
      let texto = h[2];
      if (nivel === 1 && tituloForzado) texto = tituloForzado;
      if (nivel > 1) texto = texto.replace(/^Fase \d+\s·\s/, "");
      salida.push(titulo(nivel, texto, numerar));
      continue;
    }
    if (/^\*Borrador.*\*$/.test(l.trim())) continue; // nota interna del borrador
    // Imagen: ![Figura N. Pie de figura](ruta/relativa.png) -> imagen centrada + pie de figura
    const img = l.trim().match(/^!\[(.*)\]\((.+\.png)\)$/);
    if (img) {
      cerrarParrafo();
      salida.push(...imagen(path.join(DIR, path.dirname(archivo), img[2]), img[1]));
      continue;
    }
    // Bloque de código ``` ... ``` -> texto monoespaciado sobre fondo gris
    if (l.trim().startsWith("```")) {
      cerrarParrafo();
      const codigo = [];
      while (++i < lineas.length && !lineas[i].trim().startsWith("```")) codigo.push(lineas[i]);
      salida.push(...codigo.map((c, k) => new Paragraph({
        shading: { type: ShadingType.CLEAR, fill: "F2F4F7", color: "auto" },
        spacing: { before: k === 0 ? 60 : 0, after: k === codigo.length - 1 ? 160 : 0, line: 240 },
        indent: { left: 113, right: 113 },
        children: [new TextRun({ text: c.replace(/ /g, " ") || " ", font: "Consolas", size: 17 })],
      })));
      continue;
    }
    if (l.startsWith("|")) {
      cerrarParrafo();
      const filas = [];
      while (i < lineas.length && lineas[i].startsWith("|")) {
        if (!/^\|[\s:|-]+\|$/.test(lineas[i])) filas.push(lineas[i]); // salta la fila separadora ---
        i++;
      }
      i--;
      salida.push(tabla(filas), new Paragraph({ style: "Cuerpo", spacing: { after: 60 }, children: [] }));
      continue;
    }
    const vi = l.match(/^- (.*)/);
    const nu = l.match(/^\d+\.\s+(.*)/);
    if (vi || nu) {
      cerrarParrafo();
      if (nu && !enLista) listaNum++;
      enLista = true;
      // Un elemento de lista puede seguir en las líneas siguientes (indentadas con espacios).
      let extra = "";
      while (i + 1 < lineas.length && /^\s{2,}\S/.test(lineas[i + 1])) extra += " " + lineas[++i].trim();
      if (vi) vi[1] += extra; else nu[1] += extra;
      salida.push(lista === "referencias"
        ? new Paragraph({ style: "Cuerpo", alignment: AlignmentType.LEFT, indent: { left: 567, hanging: 567 }, children: runs(vi[1]) })
        : new Paragraph({
          style: "Cuerpo", spacing: { after: 60 },
          numbering: vi ? { reference: "vinetas", level: 0 } : { reference: "numeros", level: 0, instance: listaNum },
          children: runs((vi || nu)[1]),
        }));
      continue;
    }
    enLista = false;
    if (l.startsWith(">")) {
      cerrarParrafo();
      salida.push(new Paragraph({
        style: "Cuerpo",
        shading: { type: ShadingType.CLEAR, fill: "FFF4D6", color: "auto" },
        border: { left: { style: BorderStyle.SINGLE, size: 18, color: "D99A00", space: 6 } },
        children: runs(l.replace(/^>\s?/, ""), { italics: true, color: "7A5A00" }),
      }));
      continue;
    }
    if (/^\[EVIDENCIA:.*\]$/.test(l.trim())) {
      cerrarParrafo();
      salida.push(new Paragraph({
        style: "Cuerpo", alignment: AlignmentType.CENTER,
        border: { top: BORDE, bottom: BORDE, left: BORDE, right: BORDE },
        children: [new TextRun({ text: l.trim().replace(/`/g, ""), italics: true, color: "7F7F7F", highlight: "yellow" })],
      }));
      continue;
    }
    if (l.trim() === "") { cerrarParrafo(); continue; }
    parrafo.push(l.trim());
  }
  cerrarParrafo();
  return salida;
}

// ---------------- Carátula ----------------
function caratula() {
  const c = (texto, opciones = {}, espacio = 0) => new Paragraph({
    alignment: AlignmentType.CENTER, spacing: { before: espacio, after: 80 },
    children: [new TextRun({ text: texto, font: FUENTE, ...opciones })],
  });
  const marcador = (t) => (t.startsWith("[") || t.includes("[") ? { highlight: "yellow" } : {});
  return [
    c(CARATULA.universidad.toUpperCase(), { bold: true, size: 32, color: COLOR }, 600),
    c(CARATULA.facultad, { size: 26 }),
    c(`Curso: ${CARATULA.curso}`, { size: 24 }, 360),
    c(CARATULA.tipo.toUpperCase(), { bold: true, size: 24, color: "595959" }, 1200),
    c(CARATULA.titulo, { bold: true, size: 34 }, 240),
    c("Integrantes:", { bold: true, size: 24 }, 1400),
    ...CARATULA.integrantes.map((n) => c(n, { size: 22, ...marcador(n) })),
    c(`Docente: ${CARATULA.docente}`, { size: 22, ...marcador(CARATULA.docente) }, 400),
    c(`Sección: ${CARATULA.seccion}`, { size: 22, ...marcador(CARATULA.seccion) }),
    c(CARATULA.lugarFecha, { size: 22, ...marcador(CARATULA.lugarFecha) }, 1200),
  ];
}

// ---------------- Ensamblado ----------------
const cuerpo = [];
for (const cap of CAPITULOS) {
  cuerpo.push(...convertir(cap.archivo, { numerar: cap.numerar !== false, tituloForzado: cap.titulo, lista: cap.lista }));
}

const pie = new Footer({
  children: [new Paragraph({
    alignment: AlignmentType.CENTER,
    children: [new TextRun({ children: [PageNumber.CURRENT], size: 18, color: "7F7F7F" })],
  })],
});
const cabecera = new Header({
  children: [new Paragraph({
    alignment: AlignmentType.RIGHT,
    border: { bottom: { style: BorderStyle.SINGLE, size: 4, color: COLOR, space: 4 } },
    children: [new TextRun({ text: "Jarvis UTP · Informe del proyecto final · Servicios Cloud", size: 16, color: "7F7F7F" })],
  })],
});
const pagina = { margin: { top: 1418, bottom: 1418, left: 1418, right: 1418 } };

const doc = new Document({
  creator: "Equipo Jarvis UTP",
  title: "Informe del proyecto final - Jarvis UTP",
  features: { updateFields: true }, // al abrirlo, Word pregunta si actualiza el índice: responder "Sí"
  styles: {
    default: { document: { run: { font: FUENTE, size: 22 } } },
    paragraphStyles: [
      { id: "Heading1", name: "Heading 1", basedOn: "Normal", next: "Cuerpo", quickFormat: true,
        run: { font: FUENTE, size: 32, bold: true, color: COLOR },
        paragraph: { spacing: { before: 0, after: 240 }, keepNext: true, outlineLevel: 0 } },
      { id: "Heading2", name: "Heading 2", basedOn: "Normal", next: "Cuerpo", quickFormat: true,
        run: { font: FUENTE, size: 26, bold: true, color: "262626" },
        paragraph: { spacing: { before: 320, after: 120 }, keepNext: true, outlineLevel: 1 } },
      { id: "Heading3", name: "Heading 3", basedOn: "Normal", next: "Cuerpo", quickFormat: true,
        run: { font: FUENTE, size: 23, bold: true, color: "404040" },
        paragraph: { spacing: { before: 240, after: 100 }, keepNext: true, outlineLevel: 2 } },
      { id: "Cuerpo", name: "Cuerpo", basedOn: "Normal", quickFormat: true,
        run: { font: FUENTE, size: 22 },
        paragraph: { spacing: { before: 0, after: 140, line: 300 }, alignment: AlignmentType.JUSTIFIED } },
    ],
  },
  numbering: {
    config: [
      { reference: "vinetas", levels: [{ level: 0, format: LevelFormat.BULLET, text: "•", alignment: AlignmentType.LEFT,
        style: { paragraph: { indent: { left: 567, hanging: 283 } } } }] },
      { reference: "numeros", levels: [{ level: 0, format: LevelFormat.DECIMAL, text: "%1.", alignment: AlignmentType.LEFT,
        style: { paragraph: { indent: { left: 567, hanging: 340 } } } }] },
    ],
  },
  sections: [
    { properties: { page: pagina }, children: caratula() },
    {
      properties: { page: pagina },
      headers: { default: cabecera }, footers: { default: pie },
      children: [
        new Paragraph({ spacing: { after: 240 }, children: [new TextRun({ text: "Índice", bold: true, size: 32, color: COLOR })] }),
        new TableOfContents("Índice", { hyperlink: true, headingStyleRange: "1-3" }),
        ...cuerpo,
      ],
    },
  ],
});

Packer.toBuffer(doc).then((buffer) => {
  try {
    fs.writeFileSync(SALIDA, buffer);
    console.log("Generado:", SALIDA);
  } catch (e) {
    if (e.code !== "EBUSY" && e.code !== "EPERM") throw e;
    // El informe está abierto en Word: no lo tocamos y escribimos una copia aparte.
    const alternativa = SALIDA.replace(/\.docx$/, "_nuevo.docx");
    fs.writeFileSync(alternativa, buffer);
    console.log("El informe está abierto en Word; se generó una copia:", alternativa);
  }
});
