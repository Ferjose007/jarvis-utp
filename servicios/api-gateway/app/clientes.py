"""
Clientes HTTP hacia los servicios internos (servicio-ia y servicio-memoria).
Usamos httpx asíncrono para no bloquear el gateway mientras esperamos respuestas.
"""
import httpx

from . import config

# Un cliente compartido reutiliza conexiones (más eficiente que abrir una por petición).
http = httpx.AsyncClient(timeout=10.0)

# Para servicio-ia NO reutilizamos conexiones: así cada llamada vuelve a consultar el DNS, que
# devuelve las réplicas en distinto orden, y la carga se REPARTE entre todas las réplicas de la IA
# (incluidas las que agregue el autoescalador). Es un balanceo sencillo del lado del cliente.
http_ia = httpx.AsyncClient(timeout=10.0, limits=httpx.Limits(max_keepalive_connections=0))


async def generar_respuesta(pregunta: str, historial: list, contexto: list) -> dict:
    """Llama a servicio-ia. Lanza excepción ante timeout o error HTTP (lo cuenta el circuit breaker)."""
    r = await http_ia.post(f"{config.URL_IA}/generar",
                        json={"pregunta": pregunta, "historial": historial, "contexto": contexto},
                        timeout=config.TIMEOUT_IA_SEGUNDOS)
    r.raise_for_status()
    return r.json()


async def historial(usuario_id: str, limite: int = 6) -> list:
    r = await http.get(f"{config.URL_MEMORIA}/mensajes/{usuario_id}", params={"limite": limite})
    r.raise_for_status()
    return r.json()


async def buscar(pregunta: str, curso: str | None, limite: int = 3) -> list:
    params = {"q": pregunta, "limite": limite}
    if curso:
        params["curso"] = curso
    r = await http.get(f"{config.URL_MEMORIA}/buscar", params=params)
    r.raise_for_status()
    return r.json()


async def guardar_mensaje(usuario_id: str, rol: str, contenido: str, fuente: str | None) -> None:
    r = await http.post(f"{config.URL_MEMORIA}/mensajes",
                        json={"usuario_id": usuario_id, "rol": rol, "contenido": contenido,
                              "fuente": fuente})
    r.raise_for_status()


async def reenviar_get(ruta: str) -> httpx.Response:
    """Reenvía un GET tal cual a servicio-memoria (historial, documentos, recordatorios)."""
    return await http.get(f"{config.URL_MEMORIA}{ruta}")


async def subir_documento(nombre: str, contenido: bytes, tipo: str, curso: str) -> httpx.Response:
    return await http.post(f"{config.URL_MEMORIA}/documentos",
                           files={"archivo": (nombre, contenido, tipo)},
                           data={"curso": curso}, timeout=60.0)
