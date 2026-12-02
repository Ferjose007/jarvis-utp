"""
Genera el tablero de Grafana (dashboards/jarvis.json) a partir de esta lista de paneles.
Editar aquí es más fácil que editar el JSON a mano.  Uso:  python generar_tablero.py
"""
import json
import os

PROM = {"type": "prometheus", "uid": "prometheus"}
LOKI = {"type": "loki", "uid": "loki"}
PROYECTO = 'container_label_com_docker_compose_project="jarvis-utp"'
paneles = []


def panel(tipo, titulo, x, y, w, h, consultas, **extra):
    p = {
        "id": len(paneles) + 1, "type": tipo, "title": titulo,
        "gridPos": {"x": x, "y": y, "w": w, "h": h},
        "datasource": LOKI if tipo == "logs" else PROM,
        "targets": [dict(refId=chr(65 + i), datasource=LOKI if tipo == "logs" else PROM, **c)
                    for i, c in enumerate(consultas)],
    }
    p.update(extra)
    paneles.append(p)


def q(expr, leyenda="", instant=False):
    return {"expr": expr, "legendFormat": leyenda, "instant": instant, "range": not instant}


def stat(titulo, x, expr, unidad="none", mapeos=None, umbrales=None, descripcion=""):
    panel("stat", titulo, x, 0, 4, 4, [q(expr)], description=descripcion,
          options={"colorMode": "background", "graphMode": "area", "textMode": "value",
                   "reduceOptions": {"calcs": ["lastNotNull"]}},
          fieldConfig={"defaults": {
              "unit": unidad, "mappings": mapeos or [],
              "thresholds": {"mode": "absolute", "steps": umbrales or [{"color": "#2156a5", "value": None}]}},
              "overrides": []})


def serie(titulo, x, y, w, consultas, unidad="none", descripcion="", apilado=False):
    panel("timeseries", titulo, x, y, w, 8, consultas, description=descripcion,
          options={"legend": {"displayMode": "list", "placement": "bottom"}, "tooltip": {"mode": "multi"}},
          fieldConfig={"defaults": {"unit": unidad, "custom": {
              "fillOpacity": 15, "lineWidth": 2, "showPoints": "never",
              "stacking": {"mode": "normal" if apilado else "none"}}}, "overrides": []})


# ---------- Fila 1: estado de un vistazo ----------
stat("Estado IA", 0, "max(jarvis_circuit_breaker_abierto) or vector(0)",
     mapeos=[{"type": "value", "options": {"0": {"text": "CERRADO · IA OK", "color": "green"},
                                           "1": {"text": "ABIERTO · modo básico", "color": "red"}}}],
     umbrales=[{"color": "green", "value": None}, {"color": "red", "value": 1}],
     descripcion="Si alguna réplica del gateway tiene el circuito abierto, se muestra ABIERTO.")
stat("Gateways", 4, 'count(up{job="api-gateway"} == 1) or vector(0)',
     umbrales=[{"color": "red", "value": None}, {"color": "orange", "value": 1}, {"color": "green", "value": 2}])
stat("Réplicas IA", 8, 'count(up{job="servicio-ia"} == 1) or vector(0)',
     umbrales=[{"color": "red", "value": None}, {"color": "orange", "value": 1}, {"color": "green", "value": 2}],
     descripcion="Cambia cuando el autoescalador agrega o quita réplicas.")
stat("Réplicas memoria", 12, 'count(up{job="servicio-memoria"} == 1) or vector(0)',
     umbrales=[{"color": "red", "value": None}, {"color": "orange", "value": 1}, {"color": "green", "value": 2}])
stat("Peticiones/s", 16, 'sum(rate(http_requests_total{job="api-gateway"}[1m])) or vector(0)',
     unidad="reqps")
stat("En cola", 20, "max(jarvis_cola_longitud) or vector(0)",
     umbrales=[{"color": "green", "value": None}, {"color": "orange", "value": 5}, {"color": "red", "value": 10}])

# ---------- Fila 2: el chat ----------
serie("Respuestas del chat por fuente (por minuto)", 0, 4, 12,
      [q("sum by (fuente) (rate(jarvis_respuestas_total[1m])) * 60", "{{fuente}}")],
      descripcion="ia = respondió la IA · cache = desde Redis · modo_basico = fallback del circuit breaker",
      apilado=True)
serie("Latencia del chat", 12, 4, 12, [
    q('histogram_quantile(0.50, sum by (le) (rate(http_request_duration_seconds_bucket{job="api-gateway",handler="/api/chat"}[1m])))', "mediana (p50)"),
    q('histogram_quantile(0.95, sum by (le) (rate(http_request_duration_seconds_bucket{job="api-gateway",handler="/api/chat"}[1m])))', "p95"),
], unidad="s")

# ---------- Fila 3: recursos por servicio (cAdvisor) ----------
serie("CPU por servicio (1 = un núcleo completo)", 0, 12, 12,
      [q(f"sum by (container_label_com_docker_compose_service) (rate(container_cpu_usage_seconds_total{{{PROYECTO}}}[1m]))",
         "{{container_label_com_docker_compose_service}}")])
serie("Memoria por servicio", 12, 12, 12,
      [q(f"sum by (container_label_com_docker_compose_service) (container_memory_working_set_bytes{{{PROYECTO}}})",
         "{{container_label_com_docker_compose_service}}")], unidad="bytes")

# ---------- Fila 4: balanceo, escalado y almacenamiento ----------
serie("Balanceo: peticiones por réplica del gateway", 0, 20, 8,
      [q('sum by (instance) (rate(http_requests_total{job="api-gateway"}[1m]))', "{{instance}}")], unidad="reqps")
serie("Balanceo: respuestas por réplica de la IA", 8, 20, 8,
      [q('sum by (instance) (rate(http_requests_total{job="servicio-ia",handler="/generar"}[1m]))', "{{instance}}")],
      unidad="reqps")
serie("Almacenamiento", 16, 20, 8, [
    q('sum(pg_database_size_bytes{datname!~"template.*|postgres"})', "PostgreSQL (BD jarvis)"),
    q("sum(redis_memory_used_bytes)", "Redis (memoria)"),
    q(f'sum by (container_label_com_docker_compose_service) (container_fs_usage_bytes{{{PROYECTO}}})',
      "disco {{container_label_com_docker_compose_service}}"),
], unidad="bytes")

# ---------- Fila 5: alertas, replicación y logs ----------
panel("table", "Alertas activas", 0, 28, 8, 9,
      [{"expr": 'ALERTS{alertstate="firing"}', "instant": True, "range": False, "format": "table"}],
      transformations=[{"id": "organize", "options": {
          "excludeByName": {"Time": True, "Value": True, "__name__": True, "alertstate": True, "instance": True},
          "renameByName": {"alertname": "Alerta", "severidad": "Severidad", "job": "Servicio"}}}],
      options={"showHeader": True, "footer": {"show": False}},
      fieldConfig={"defaults": {"noValue": "Sin alertas ✔"}, "overrides": []})
serie("Réplica PostgreSQL: datos pendientes de copiar", 8, 28, 8, [
    q("max(pg_stat_replication_pg_wal_lsn_diff) or vector(0)", "bytes por detrás del primario"),
], descripcion="0 bytes = la réplica tiene exactamente los mismos datos que el primario.")
panel("logs", "Logs de advertencias y errores (Loki)", 16, 28, 8, 9,
      [{"expr": '{servicio=~".+", nivel=~"WARNING|ERROR|CRITICAL"}'}],
      options={"showTime": True, "wrapLogMessage": True, "sortOrder": "Descending", "enableLogDetails": True})
panel("logs", "Logs de la aplicación (sin sondas de salud ni métricas)", 0, 37, 24, 10,
      [{"expr": '{servicio=~".+"} != "GET /metrics" != "GET /health" != "GET /ready" != "nginx-health"'}],
      options={"showTime": True, "wrapLogMessage": True, "sortOrder": "Descending", "enableLogDetails": True})

tablero = {
    "uid": "jarvis-utp", "title": "Jarvis UTP · Monitoreo en tiempo real",
    "tags": ["jarvis"], "timezone": "browser", "schemaVersion": 39, "version": 1,
    "refresh": "5s", "time": {"from": "now-15m", "to": "now"}, "panels": paneles,
}
ruta = os.path.join(os.path.dirname(os.path.abspath(__file__)), "dashboards", "jarvis.json")
os.makedirs(os.path.dirname(ruta), exist_ok=True)
with open(ruta, "w", encoding="utf-8") as f:
    json.dump(tablero, f, ensure_ascii=False, indent=2)
print("Tablero generado:", ruta, f"({len(paneles)} paneles)")
