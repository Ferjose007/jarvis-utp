"""
Genera los diagramas de arquitectura de Jarvis UTP en SVG (y PNG si está instalado pymupdf):

  1_arquitectura_logica.svg      componentes, responsabilidades y flujos (patrones)
  2_arquitectura_fisica_local.svg dónde corre cada contenedor: anfitrión, redes, puertos y volúmenes
  3_arquitectura_gcp.svg          diseño de referencia equivalente en Google Cloud

Uso:  python generar_diagramas.py          (PNG opcional: pip install pymupdf)
"""
import math
import os

DIR = os.path.dirname(os.path.abspath(__file__))
FUENTE = "Segoe UI, Arial, sans-serif"
COLORES = {
    "servicio": ("#8a1538", "#ffffff"), "dato": ("#1f4e79", "#ffffff"), "externo": ("#ffffff", "#333333"),
    "monitoreo": ("#475467", "#ffffff"), "actor": ("#e4e7ec", "#1d2230"), "nota": ("#fff8e1", "#5c4400"),
    "gcp": ("#1a73e8", "#ffffff"), "gestionado": ("#0b8043", "#ffffff"),
}


class Lienzo:
    def __init__(self, ancho, alto, titulo, subtitulo=""):
        self.ancho, self.alto, self.partes = ancho, alto, []
        self.texto(ancho / 2, 34, titulo, 22, "#1d2230", negrita=True)
        if subtitulo:
            self.texto(ancho / 2, 58, subtitulo, 13, "#667085")

    def texto(self, x, y, contenido, tam=13, color="#1d2230", negrita=False, ancla="middle", cursiva=False):
        lineas = contenido.split("\n")
        y0 = y - (len(lineas) - 1) * tam * 0.6
        tsp = "".join(f'<tspan x="{x}" y="{y0 + i * tam * 1.2:.1f}">{esc(l)}</tspan>' for i, l in enumerate(lineas))
        self.partes.append(f'<text font-family="{FUENTE}" font-size="{tam}" fill="{color}" text-anchor="{ancla}" '
                           f'{"font-weight=\"700\" " if negrita else ""}{"font-style=\"italic\" " if cursiva else ""}'
                           f'dominant-baseline="middle">{tsp}</text>')

    def caja(self, x, y, w, h, texto, tipo="servicio", replicas=1, tam=13, discontinua=False):
        fondo, letra = COLORES[tipo]
        borde = "#98a2b3" if tipo in ("externo", "actor", "nota") else fondo
        for i in range(min(replicas, 3) - 1, 0, -1):  # "sombras" que representan réplicas
            self.partes.append(f'<rect x="{x + 6 * i}" y="{y - 6 * i}" width="{w}" height="{h}" rx="10" '
                               f'fill="{fondo}" opacity="{0.35 / i:.2f}" stroke="{borde}"/>')
        guion = ' stroke-dasharray="6 4"' if discontinua else ""
        self.partes.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="10" fill="{fondo}" '
                           f'stroke="{borde}" stroke-width="1.5"{guion}/>')
        primera, *resto = texto.split("\n")
        if resto:
            self.texto(x + w / 2, y + h / 2 - 8 * len(resto), primera, tam + 1, letra, negrita=True)
            self.texto(x + w / 2, y + h / 2 + 10, "\n".join(resto), tam - 2, letra)
        else:
            self.texto(x + w / 2, y + h / 2, primera, tam + 1, letra, negrita=True)

    def zona(self, x, y, w, h, etiqueta, color, relleno):
        self.partes.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="14" fill="{relleno}" '
                           f'stroke="{color}" stroke-width="2" stroke-dasharray="8 5"/>')
        self.texto(x + 14, y + 16, etiqueta, 12, color, negrita=True, ancla="start")

    def flecha(self, puntos, etiqueta="", color="#475467", discontinua=False, pos=0.5, dx=0, dy=-10, doble=False):
        d = " ".join(f"{px},{py}" for px, py in puntos)
        guion = ' stroke-dasharray="5 4"' if discontinua else ""
        self.partes.append(f'<polyline points="{d}" fill="none" stroke="{color}" stroke-width="1.8"{guion}/>')
        # Puntas dibujadas como triángulos: los marcadores SVG no aparecen al convertir a PNG.
        self.punta(puntos[-2], puntos[-1], color)
        if doble:
            self.punta(puntos[1], puntos[0], color)
        if etiqueta:
            # La etiqueta va en el tramo más largo, en la posición relativa "pos".
            tramos = list(zip(puntos, puntos[1:]))
            (x1, y1), (x2, y2) = max(tramos, key=lambda t: abs(t[1][0] - t[0][0]) + abs(t[1][1] - t[0][1]))
            lx, ly = x1 + (x2 - x1) * pos + dx, y1 + (y2 - y1) * pos + dy
            self.texto(lx, ly, etiqueta, 11, "#344054", cursiva=True)

    def punta(self, desde, hasta, color):
        """Triángulo en el extremo 'hasta', orientado según el último tramo de la línea."""
        (x1, y1), (x2, y2) = desde, hasta
        ang = math.atan2(y2 - y1, x2 - x1)
        p = [(x2, y2)] + [(x2 + 11 * math.cos(ang + da), y2 + 11 * math.sin(ang + da)) for da in (2.7, -2.7)]
        self.partes.append('<polygon points="' + " ".join(f"{a:.1f},{b:.1f}" for a, b in p) + f'" fill="{color}"/>')

    def guardar(self, nombre):
        svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.ancho}" height="{self.alto}" '
               f'viewBox="0 0 {self.ancho} {self.alto}">'
               '<defs><marker id="flecha" markerWidth="10" markerHeight="8" refX="9" refY="4" orient="auto">'
               '<path d="M0,0 L10,4 L0,8 z" fill="#475467"/></marker>'
               '<marker id="flecha_inicio" markerWidth="10" markerHeight="8" refX="1" refY="4" orient="auto">'
               '<path d="M10,0 L0,4 L10,8 z" fill="#475467"/></marker></defs>'
               f'<rect width="100%" height="100%" fill="#ffffff"/>{"".join(self.partes)}</svg>')
        ruta = os.path.join(DIR, nombre + ".svg")
        with open(ruta, "w", encoding="utf-8") as f:
            f.write(svg)
        try:
            import pymupdf
            doc = pymupdf.open(ruta)
            doc[0].get_pixmap(dpi=150).save(os.path.join(DIR, nombre + ".png"))
            print("Generado", nombre, "(svg + png)")
        except ImportError:
            print("Generado", nombre, "(svg; instala pymupdf para el png)")


def esc(t):
    return t.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


# =====================================================================
# 1. Arquitectura lógica
# =====================================================================
L = Lienzo(1280, 800, "Arquitectura lógica · Jarvis UTP",
           "Microservicios, responsabilidades y patrones de diseño cloud")
L.caja(30, 300, 130, 70, "Estudiante\nnavegador web", "actor")
L.caja(210, 290, 170, 90, "web\nNginx · interfaz\nbalanceador de carga")
L.caja(440, 280, 200, 110, "api-gateway ×3\nAPI Gateway · Cache-Aside\nCircuit Breaker · encola", replicas=3)
L.caja(730, 90, 200, 90, "servicio-ia ×2–5\ngenera respuestas\nautoescalado por CPU", replicas=3)
L.caja(730, 300, 200, 90, "servicio-memoria ×2\nhistorial · sílabos\nbúsqueda full-text", replicas=2)
L.caja(440, 520, 200, 80, "worker-recordatorios\nconsume la cola\nnotifica entregas")
L.caja(730, 520, 200, 80, "Redis\ncaché de respuestas\ncola de recordatorios", "dato")
L.caja(1020, 90, 220, 90, "API de Gemini\n(o modo mock local,\nsin clave)", "externo", discontinua=True)
L.caja(1020, 260, 220, 70, "PostgreSQL primario\ndatos relacionales + FTS", "dato")
L.caja(1020, 370, 220, 60, "PostgreSQL réplica\nhot standby", "dato")
L.caja(1020, 460, 220, 50, "Volumen «archivos» (PDF)", "dato")
L.caja(1020, 545, 220, 60, "respaldo cada 6 h\npg_dump + PDF → ./respaldos", "dato")
L.flecha([(160, 335), (210, 335)], "HTTP", dy=-12)
L.flecha([(380, 335), (440, 335)], "/api/*", dy=-12)
L.texto(410, 400, "round-robin", 11, "#344054", cursiva=True)
L.flecha([(640, 300), (685, 300), (685, 135), (730, 135)], "POST /generar\n(circuit breaker\n+ timeout 10 s)", dx=-52, dy=0)
L.flecha([(640, 345), (730, 345)], "historial\nbúsqueda", dy=-20)
L.flecha([(640, 375), (705, 375), (705, 545), (730, 545)], "caché\nLPUSH", pos=0.78, dx=-28, dy=0)
L.flecha([(640, 580), (730, 580)], "BRPOP", dy=-12)
L.flecha([(540, 520), (540, 470), (800, 470), (800, 390)], "guarda recordatorios", pos=0.22, dy=-10)
L.flecha([(930, 135), (1020, 135)], "HTTPS\n(salida NAT)", dy=-22)
L.flecha([(930, 320), (970, 320), (970, 295), (1020, 295)], "SQL", dx=0, dy=-12)
L.flecha([(1130, 330), (1130, 370)], "replicación\nstreaming", dx=55, dy=0)
L.flecha([(930, 365), (990, 365), (990, 485), (1020, 485)], "PDF", dx=-14, dy=0)
L.flecha([(1240, 575), (1262, 575), (1262, 295), (1240, 295)], discontinua=True)
L.texto(1205, 528, "pg_dump", 11, "#344054", cursiva=True)
L.zona(30, 650, 1220, 130, "Observabilidad (red_monitoreo) · Prometheus lee /metrics de todos los servicios "
       "cada 5 s · Promtail recoge sus logs", "#475467", "#f2f4f7")
L.caja(60, 685, 210, 75, "Prometheus\nmétricas cada 5 s\nreglas de alerta", "monitoreo")
L.caja(300, 685, 210, 75, "Grafana\ntablero en tiempo real", "monitoreo")
L.caja(540, 685, 210, 75, "Loki + Promtail\nlogs JSON centralizados", "monitoreo")
L.caja(780, 685, 210, 75, "cAdvisor + exporters\nCPU · RAM · disco · BD", "monitoreo")
L.caja(1020, 685, 210, 75, "autoescalador.py\nfórmula del HPA", "monitoreo", discontinua=True)
L.guardar("1_arquitectura_logica")

# =====================================================================
# 2. Arquitectura física (entorno local simulado)
# =====================================================================
F = Lienzo(1400, 900, "Arquitectura física · entorno local (Docker Compose)",
           "Un anfitrión, cuatro redes (≈ subredes de una VPC), puertos publicados y volúmenes persistentes")
F.zona(190, 75, 990, 805, "Equipo anfitrión · Docker Desktop (WSL2) · 6 vCPU · 8 GB RAM", "#1d2230", "#fcfcfd")
F.zona(210, 110, 620, 140, "red_publica (≈ subred pública)", "#0b8043", "#eef8f1")
F.zona(210, 270, 700, 345, "red_privada · internal: true", "#8a1538", "#fbf2f5")
F.zona(930, 270, 230, 130, "red_salida (≈ Cloud NAT)", "#b06000", "#fff6e8")
F.zona(210, 640, 700, 220, "red_monitoreo (administración)", "#475467", "#f2f4f7")
F.zona(930, 420, 230, 440, "Volúmenes persistentes", "#1f4e79", "#eef4fa")
F.caja(20, 150, 150, 60, "Estudiantes\nnavegador", "actor")
F.caja(20, 700, 150, 60, "Operador /\ndocente", "actor")
F.caja(1210, 300, 170, 70, "Internet\nAPI de Gemini", "externo", discontinua=True)
F.caja(240, 150, 160, 60, "web\nNginx :8080")
F.caja(560, 195, 230, 100, "api-gateway ×3\nen red_publica\ny red_privada", replicas=3)
F.caja(240, 310, 200, 60, "servicio-memoria ×2\n:8002", replicas=2)
F.caja(790, 300, 225, 70, "servicio-ia ×2–5\n:8001 · privada + salida", replicas=3)
F.caja(240, 405, 160, 55, "worker-recordatorios\nmétricas :8003")
F.caja(420, 405, 150, 55, "redis\nAOF :6379", "dato")
F.caja(590, 405, 150, 55, "postgres\nprimario :5432", "dato")
F.caja(755, 405, 140, 55, "postgres-replica\nstreaming", "dato")
F.caja(240, 485, 160, 55, "respaldo\ncada 6 h", "dato")
F.caja(420, 485, 150, 55, "postgres-exporter", "monitoreo")
F.caja(590, 485, 150, 55, "redis-exporter", "monitoreo")
F.caja(755, 485, 140, 55, "cadvisor", "monitoreo")
F.caja(240, 555, 160, 45, "promtail → Loki", "monitoreo")
F.texto(560, 560, "sin entrada ni salida a internet:\nsolo se llega a través del gateway", 12, "#8a1538", cursiva=True)
F.caja(590, 590, 150, 70, "prometheus\n:9090", "monitoreo")
F.caja(755, 590, 140, 70, "loki\n:3100", "monitoreo")
F.caja(240, 700, 160, 60, "grafana\n:3000", "monitoreo")
F.caja(590, 760, 300, 60, "autoescalador.py\n(script en el anfitrión)", "nota", discontinua=True)
F.texto(1045, 545, "datos_postgres\ndatos_postgres_replica\ndatos_redis\narchivos (PDF)\ndatos_prometheus\ndatos_grafana\ndatos_loki\n./respaldos (carpeta del host)",
        13, "#1f4e79")
F.texto(1045, 770, "Solo 3 puertos publicados:\n8080 (web) · 3000 (Grafana)\n9090 (Prometheus)\nBD, Redis e IA: inaccesibles\ndesde el anfitrión",
        12, "#1d2230")
F.flecha([(170, 180), (240, 180)], ":8080", dy=-12)
F.flecha([(400, 180), (480, 180), (480, 230), (560, 230)], "round-robin", dx=0, dy=-12)
F.flecha([(170, 730), (240, 730)], ":3000", dy=-12)
F.flecha([(95, 760), (95, 845), (665, 845), (665, 660)], ":9090", pos=0.5, dy=-12)
F.flecha([(1015, 335), (1210, 335)], "HTTPS", pos=0.6, dy=-12)
F.guardar("2_arquitectura_fisica_local")

# =====================================================================
# 3. Diseño de referencia en Google Cloud
# =====================================================================
G = Lienzo(1400, 900, "Arquitectura de referencia en Google Cloud (diseño objetivo)",
           "Misma arquitectura llevada a GCP: GKE regional + servicios gestionados (modelo híbrido)")
G.caja(20, 130, 150, 60, "Estudiantes\nInternet", "actor")
G.caja(210, 115, 220, 90, "Cloud Load Balancing\nHTTPS global\n+ Cloud Armor", "gcp")
G.zona(460, 75, 920, 805, "Proyecto GCP · región southamerica-west1 (Santiago)", "#1a73e8", "#f8fbff")
G.zona(480, 110, 880, 470, "VPC jarvis-vpc · subred-gke 10.10.0.0/20 (nodos privados, sin IP pública)", "#8a1538", "#fbf2f5")
for i, zona in enumerate(["zona a", "zona b", "zona c"]):
    x = 500 + i * 290
    G.zona(x, 175, 270, 300, f"GKE regional · {zona}", "#1a73e8", "#ffffff")
    G.caja(x + 15, 210, 240, 40, "web · api-gateway", tam=12)
    G.caja(x + 15, 260, 240, 40, "servicio-ia (HPA 2–10)", tam=12)
    G.caja(x + 15, 310, 240, 40, "servicio-memoria", tam=12)
    G.caja(x + 15, 360, 240, 40, "worker-recordatorios" if i == 0 else "réplicas según HPA", tam=12)
    G.caja(x + 15, 410, 240, 45, "Managed Prometheus\n(recolector)", "monitoreo", tam=11)
G.zona(500, 490, 840, 75, "Acceso privado a servicios (VPC peering) · IP privadas", "#0b8043", "#effaf3")
G.caja(520, 510, 300, 45, "Cloud SQL PostgreSQL HA (a + b)", "gestionado", tam=12)
G.caja(840, 510, 240, 45, "Memorystore Redis Standard", "gestionado", tam=12)
G.caja(1100, 510, 220, 45, "Cloud NAT + Cloud Router", "gcp", tam=12)
G.caja(480, 610, 280, 70, "Cloud Storage\nbucket de sílabos · versionado", "gestionado")
G.caja(780, 610, 280, 70, "Artifact Registry\nimágenes Docker", "gestionado")
G.caja(1080, 610, 280, 70, "Cloud Monitoring + Logging\ntableros · alertas · logs", "gestionado")
G.caja(480, 700, 280, 70, "Secret Manager\nclaves (Gemini, BD)", "gestionado")
G.caja(780, 700, 280, 70, "Respaldos automáticos\nCloud SQL + PITR (7 días)", "gestionado")
G.caja(1080, 700, 280, 70, "API de Gemini\n(Vertex AI / AI Studio)", "externo", discontinua=True)
G.caja(20, 610, 420, 230, "Reglas de firewall de la VPC\n"
       "1. Permitir 443 desde el balanceador\n   (130.211.0.0/22, 35.191.0.0/16) → nodos\n"
       "2. Permitir tráfico interno de la subred-gke\n"
       "3. Permitir health checks de Google\n"
       "4. Denegar todo lo demás de entrada\n"
       "5. Salida a internet solo por Cloud NAT", "nota", tam=13)
G.flecha([(170, 160), (210, 160)])
G.flecha([(430, 160), (500, 160), (500, 230), (515, 230)])
G.texto(445, 145, "HTTPS", 11, "#344054", cursiva=True)
G.flecha([(1320, 532), (1372, 532), (1372, 735), (1360, 735)], "salida\nHTTPS", pos=0.5, dx=-1, dy=0)
G.guardar("3_arquitectura_gcp")
