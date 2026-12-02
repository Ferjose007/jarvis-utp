# Capturas a tomar para el informe

Guardarlas en esta carpeta con el nombre indicado (PNG). Cada una corresponde a un `[EVIDENCIA: …]` del informe.
Antes de empezar: `docker compose up -d` y esperar a que todos los contenedores estén sanos.

| # | Archivo sugerido | Qué capturar | Cómo obtenerla |
|---|---|---|---|
| 1 | `01_compose_ps.png` | Los 20 contenedores en estado *healthy* / *running* | `docker compose ps` |
| 2 | `02_docker_images.png` | Tamaño de las imágenes `jarvis-utp/*` | `docker images "jarvis-utp/*"` |
| 3 | `03_chat_ia.png` | Respuesta con la etiqueta «IA» (latencia y `atendido por`) | Hacer una pregunta nueva en http://localhost:8080 |
| 4 | `04_chat_cache.png` | La misma pregunta repetida con la etiqueta «Caché» (latencia menor) | Repetir la pregunta |
| 5 | `05_chat_modo_basico.png` | Respuesta con la etiqueta «Modo básico» y el indicador superior en rojo | `bash scripts/falla_ia.sh on` y preguntar (luego `off`) |
| 6 | `06_prueba_humo.png` | Salida completa de la prueba con el resumen final (todas superadas) | `bash scripts/prueba_humo.sh` |
| 7 | `07_red_privada_interna.png` | `"Internal": true` en la red privada | `docker network inspect jarvis-utp_red_privada` |
| 8 | `08_grafana_tablero.png` | Tablero "Jarvis UTP · Monitoreo en tiempo real" completo | http://localhost:3000 |
| 9 | `09_grafana_autoescalado.png` | Paneles "Réplicas IA" (2 → 5) y "CPU por servicio" durante la carga | Terminal 1: `python scripts/autoescalador.py` · Terminal 2: `python scripts/prueba_carga.py --usuarios 25 --segundos 90` |
| 10 | `10_autoescalador_terminal.png` | Las líneas "⬆ ESCALANDO" y "⬇ REDUCIENDO" del autoescalador | La terminal 1 del paso anterior |
| 11 | `11_prometheus_targets.png` | Todos los objetivos en estado UP | http://localhost:9090/targets |
| 12 | `12_prometheus_alerta.png` | Alerta `CircuitBreakerAbierto` disparada | http://localhost:9090/alerts mientras la falla de la IA está activa |
| 13 | `13_grafana_logs.png` | Panel de logs de Loki con advertencias | Tablero de Grafana, durante la falla de la IA o con memoria detenida |
| 14 | `14_drp_conmutacion.png` | Salida con "RTO medido" | `bash scripts/drp/promover_replica.sh --simular-caida` (luego `volver_al_primario.sh`) |
| 15 | `15_replicacion.png` | Réplica en estado `streaming` | `docker compose exec postgres psql -U jarvis -c "select client_addr, state from pg_stat_replication"` |

Las salidas de texto de las pruebas del 02/12/2026 ya están guardadas en esta carpeta:
`prueba_humo_salida.txt`, `autoescalador_salida.txt` y `prueba_carga_y_drp_resultados.txt`.
