"""
Extracción de texto de PDF y división en fragmentos para la búsqueda.
"""
import io

from pypdf import PdfReader


def extraer_texto(contenido: bytes) -> tuple[str, int]:
    """Devuelve (texto completo, número de páginas)."""
    lector = PdfReader(io.BytesIO(contenido))
    texto = "\n".join(pagina.extract_text() or "" for pagina in lector.pages)
    # PostgreSQL no acepta el carácter nulo dentro de un texto.
    return texto.replace("\x00", ""), len(lector.pages)


def fragmentar(texto: str, tamano: int = 800, solape: int = 100) -> list[str]:
    """
    Parte el texto en trozos de ~800 caracteres que se solapan 100.
    El solape evita que una idea quede cortada justo en el borde entre dos fragmentos.
    """
    texto = " ".join(texto.split())  # normaliza espacios y saltos de línea
    paso = tamano - solape
    return [texto[i:i + tamano] for i in range(0, len(texto), paso) if texto[i:i + tamano].strip()]
