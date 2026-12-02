#!/usr/bin/env bash
# =====================================================================
# Activa o desactiva la "caída simulada" de la IA en TODAS las réplicas de servicio-ia.
# Uso:  bash scripts/falla_ia.sh on     |     bash scripts/falla_ia.sh off
#
# Cada réplica guarda su propio estado de falla, por eso recorremos todas.
# El token se lee del entorno del propio contenedor (ADMIN_TOKEN): nunca aparece aquí.
# =====================================================================
set -u
cd "$(dirname "$0")/.."
case "${1:-}" in
  on)  ACTIVAR=True ;;
  off) ACTIVAR=False ;;
  *)   echo "Uso: $0 on|off"; exit 2 ;;
esac

TOTAL=0; OK=0
for id in $(docker compose ps -q servicio-ia); do
  TOTAL=$((TOTAL+1))
  if docker exec "$id" python -c "
import json, os, urllib.request
req = urllib.request.Request('http://127.0.0.1:8001/admin/falla', method='POST',
    data=json.dumps({'activar': $ACTIVAR}).encode(),
    headers={'Content-Type': 'application/json', 'X-Admin-Token': os.environ['ADMIN_TOKEN']})
urllib.request.urlopen(req, timeout=5)" ; then OK=$((OK+1)); fi
done
echo "Falla simulada '$1' aplicada en $OK de $TOTAL réplicas de servicio-ia"
[ "$OK" -eq "$TOTAL" ] && [ "$TOTAL" -gt 0 ]
