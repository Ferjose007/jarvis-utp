# Capturas a tomar tras MD-01

Guardarlas en esta carpeta con el nombre indicado (PNG). Cada una corresponde a un `[EVIDENCIA: …]` del informe.

| # | Archivo sugerido | Qué capturar | Cómo obtenerla |
|---|---|---|---|
| 1 | `01_compose_ps.png` | Los 7 contenedores en estado *healthy* | `docker compose ps` |
| 2 | `02_docker_images.png` | Tamaño de las imágenes `jarvis-utp/*` | `docker images "jarvis-utp/*"` |
| 3 | `03_chat_ia.png` | Respuesta con la etiqueta «IA» (latencia y `atendido por`) | Hacer una pregunta nueva en http://localhost:8080 |
| 4 | `04_chat_cache.png` | La misma pregunta repetida con la etiqueta «Caché» (latencia menor) | Repetir la pregunta |
| 5 | `05_chat_modo_basico.png` | Respuesta con la etiqueta «Modo básico» y el indicador superior en rojo "circuito ABIERTO" | Activar `/admin/falla` (lo hace `prueba_humo.sh`, paso 5) y preguntar |
| 6 | `06_prueba_humo.png` | Salida completa de la prueba con el resumen final (todas superadas) | `bash scripts/prueba_humo.sh` |
| 7 | `07_red_privada_interna.png` | `"Internal": true` en la red privada | `docker network inspect jarvis-utp_red_privada` |

Capturas opcionales útiles: los recordatorios en la interfaz con estado `pendiente`/`notificado`,
un log JSON (`docker compose logs api-gateway`) y `/metrics` del gateway mostrando `jarvis_respuestas_total`.
