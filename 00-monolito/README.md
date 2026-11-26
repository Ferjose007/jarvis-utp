# 00-monolito · Jarvis UTP v0

Versión inicial "antes de la nube": **un solo proceso FastAPI** que hace todo (chat con IA simulada,
historial, subida de sílabos con búsqueda por palabras y recordatorios). Es el punto de partida que
diagnosticamos en la **Fase 1** del informe.

## Cómo ejecutarlo

```bash
cd 00-monolito
pip install -r requirements.txt
uvicorn app:app --reload
# Abrir http://localhost:8000
```

Crea `jarvis.db` (SQLite) y la carpeta `uploads/` en el mismo directorio.

## Componentes (todos en `app.py`)

| Función | Implementación en v0 |
|---|---|
| Chat | "IA" simulada en el mismo proceso: devuelve el fragmento más parecido |
| Historial | Tabla `mensajes` en SQLite |
| Sílabos | PDF guardado en `uploads/`, texto en tabla `fragmentos` |
| Búsqueda | Conteo simple de palabras coincidentes |
| Recordatorios | Se procesan de forma **síncrona** (el usuario espera ~2 s) |
| Interfaz | HTML mínimo servido por el mismo FastAPI |

## Limitaciones de esta arquitectura

1. **Punto único de fallo:** si cae el proceso (o la máquina), cae todo el sistema: chat, historial,
   documentos y recordatorios a la vez.
2. **No escala por partes:** si la IA se vuelve lenta, bloquea también el historial y los recordatorios,
   porque comparten proceso, CPU y memoria. Para escalar la IA habría que replicar *todo* el monolito.
3. **SQLite no admite varias instancias escribiendo a la vez** y vive en el disco de una sola máquina:
   no podemos poner dos copias del monolito detrás de un balanceador.
4. **Archivos en disco local:** los PDF de `uploads/` se pierden si se pierde la máquina, y otra
   instancia no podría verlos.
5. **Recordatorios síncronos:** el usuario espera mientras se procesan; ante un pico de solicitudes
   la aplicación entera se ralentiza.
6. **Sin observabilidad:** no hay métricas, ni *health checks*, ni logs estructurados; un orquestador
   no podría saber si el proceso está sano.

Estas limitaciones motivan la arquitectura de microservicios de `servicios/`.
