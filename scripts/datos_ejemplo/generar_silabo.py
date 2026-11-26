"""
Genera dos sílabos FICTICIOS en PDF para probar Jarvis UTP:
  - silabo_servicios_cloud.pdf
  - silabo_base_de_datos.pdf

Uso:  python scripts/datos_ejemplo/generar_silabo.py
Usa reportlab si está instalado (pip install reportlab); si no, escribe un PDF mínimo a mano.
"""
import os

CARPETA = os.path.dirname(os.path.abspath(__file__))

SILABOS = {
    "silabo_servicios_cloud.pdf": {
        "titulo": "Sílabo del curso Servicios Cloud",
        "lineas": [
            "Universidad Tecnológica del Perú - Facultad de Ingeniería",
            "Curso: Servicios Cloud. Ciclo 2026-II. Créditos: 4. Modalidad: presencial.",
            "Sumilla: el curso desarrolla competencias para diseñar, contenedorizar y desplegar",
            "arquitecturas en la nube altamente disponibles, resilientes y escalables.",
            "Unidad 1 (semanas 1 a 4): fundamentos de computación en la nube, modelos IaaS, PaaS y SaaS.",
            "Unidad 2 (semanas 5 a 8): virtualización y contenedores con Docker y Docker Compose.",
            "Unidad 3 (semanas 9 a 12): orquestación con Kubernetes, despliegues, servicios y HPA.",
            "Unidad 4 (semanas 13 a 16): Google Cloud: VPC, GKE, Cloud SQL, Cloud Storage y monitoreo.",
            "Evaluaciones: Práctica calificada 1 en la semana 4 (15%).",
            "Examen parcial en la semana 8, el 15 de octubre de 2026 (20%).",
            "Práctica calificada 2 en la semana 12 (15%).",
            "Proyecto final en equipos de 4 a 5 estudiantes, sustentación en la semana 16,",
            "el 10 de diciembre de 2026 (40%). Participación en clase (10%).",
            "Bibliografía: Kubernetes Up and Running; Google Cloud Architecture Framework.",
            "Docente: horario de asesoría los jueves de 18:00 a 19:00 en el laboratorio de cómputo.",
        ],
    },
    "silabo_base_de_datos.pdf": {
        "titulo": "Sílabo del curso Base de Datos",
        "lineas": [
            "Universidad Tecnológica del Perú - Facultad de Ingeniería",
            "Curso: Base de Datos. Ciclo 2026-II. Créditos: 4.",
            "Sumilla: modelado relacional, normalización, SQL y administración de bases de datos.",
            "Unidad 1 (semanas 1 a 4): modelo entidad-relación y modelo relacional.",
            "Unidad 2 (semanas 5 a 8): normalización hasta la tercera forma normal.",
            "Unidad 3 (semanas 9 a 12): lenguaje SQL: consultas, joins, vistas y procedimientos.",
            "Unidad 4 (semanas 13 a 16): transacciones, índices, respaldos y bases NoSQL.",
            "Evaluaciones: Laboratorio 1 en la semana 3 (10%). Examen parcial en la semana 8 (25%).",
            "Laboratorio 2 en la semana 11 (15%). Proyecto de base de datos, entrega en la semana 15,",
            "el 3 de diciembre de 2026 (30%). Examen final en la semana 16 (20%).",
            "Herramientas: PostgreSQL 16, pgAdmin y DBeaver.",
            "Bibliografía: Elmasri y Navathe, Fundamentos de Sistemas de Bases de Datos.",
        ],
    },
}


def con_reportlab(ruta: str, titulo: str, lineas: list[str]) -> None:
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas

    c = canvas.Canvas(ruta, pagesize=A4)
    _, alto = A4
    c.setFont("Helvetica-Bold", 15)
    c.drawString(50, alto - 60, titulo)
    c.setFont("Helvetica", 10.5)
    y = alto - 95
    for linea in lineas:
        c.drawString(50, y, linea)
        y -= 18
    c.save()


def pdf_minimo(ruta: str, titulo: str, lineas: list[str]) -> None:
    """PDF de una página escrito a mano (formato PDF 1.4 básico) por si no hay reportlab."""
    def esc(t: str) -> str:
        return t.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")

    texto = ["BT /F1 14 Tf 50 790 Td (" + esc(titulo) + ") Tj ET"]
    y = 760
    for linea in lineas:
        texto.append(f"BT /F1 10 Tf 50 {y} Td ({esc(linea)}) Tj ET")
        y -= 16
    flujo = "\n".join(texto).encode("latin-1", "replace")
    objetos = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R "
        b"/Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length " + str(len(flujo)).encode() + b" >>\nstream\n" + flujo + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
    ]
    salida, posiciones = b"%PDF-1.4\n", []
    for i, obj in enumerate(objetos, 1):
        posiciones.append(len(salida))
        salida += f"{i} 0 obj\n".encode() + obj + b"\nendobj\n"
    inicio_xref = len(salida)
    salida += f"xref\n0 {len(objetos) + 1}\n0000000000 65535 f \n".encode()
    salida += b"".join(f"{p:010d} 00000 n \n".encode() for p in posiciones)
    salida += f"trailer\n<< /Size {len(objetos) + 1} /Root 1 0 R >>\nstartxref\n{inicio_xref}\n%%EOF\n".encode()
    with open(ruta, "wb") as f:
        f.write(salida)


if __name__ == "__main__":
    try:
        import reportlab  # noqa: F401
        generar, metodo = con_reportlab, "reportlab"
    except ImportError:
        generar, metodo = pdf_minimo, "PDF mínimo (sin reportlab)"
    for nombre, datos in SILABOS.items():
        ruta = os.path.join(CARPETA, nombre)
        generar(ruta, datos["titulo"], datos["lineas"])
        print(f"Generado {ruta} con {metodo}")
