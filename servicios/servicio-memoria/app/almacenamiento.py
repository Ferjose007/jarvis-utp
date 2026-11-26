"""
Almacenamiento de los PDF de sílabos. Se elige con la variable STORAGE_BACKEND:

  - local -> carpeta /datos/archivos, montada como VOLUMEN en Docker Compose
             (el archivo sobrevive aunque se recree el contenedor).
  - gcs   -> bucket de Cloud Storage (GCS_BUCKET). Se usa en GCP (MD-03).

¿Por qué Cloud Storage en la nube?
  * Durabilidad muy alta: Google guarda varias réplicas del objeto.
  * El pod queda SIN ESTADO: si Kubernetes lo mata o lo mueve de nodo, no se pierde nada,
    y todas las réplicas ven los mismos archivos.
  * Es barato para objetos binarios como PDF y no hay que administrar discos.
"""
import os
import uuid

from . import config


def guardar(nombre: str, contenido: bytes) -> str:
    """Guarda el archivo y devuelve su ruta (ruta local o gs://bucket/objeto)."""
    # Prefijo único para que dos sílabos con el mismo nombre no se sobrescriban.
    nombre_seguro = f"{uuid.uuid4().hex[:8]}_{os.path.basename(nombre)}"

    if config.STORAGE_BACKEND == "gcs":
        from google.cloud import storage  # solo se importa si de verdad usamos GCS
        bucket = storage.Client().bucket(config.GCS_BUCKET)
        blob = bucket.blob(f"silabos/{nombre_seguro}")
        blob.upload_from_string(contenido, content_type="application/pdf")
        return f"gs://{config.GCS_BUCKET}/silabos/{nombre_seguro}"

    # Modo local (por defecto)
    os.makedirs(config.CARPETA_LOCAL, exist_ok=True)
    ruta = os.path.join(config.CARPETA_LOCAL, nombre_seguro)
    with open(ruta, "wb") as f:
        f.write(contenido)
    return ruta
