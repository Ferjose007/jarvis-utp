#!/usr/bin/env bash
# =====================================================================
# DRP · RESTAURAR la base de datos desde un respaldo (.dump de ./respaldos).
# Úsalo ante corrupción o borrado accidental de datos.
# Uso: bash scripts/drp/restaurar.sh jarvis_20261202_052842.dump [--si]
#
# ⚠ REEMPLAZA los datos actuales del primario por los del respaldo.
#   La réplica recibe el cambio automáticamente (replicación).
# =====================================================================
set -euo pipefail
cd "$(dirname "$0")/../.."
ARCHIVO="${1:-}"
if [ -z "$ARCHIVO" ] || [ ! -f "respaldos/$ARCHIVO" ]; then
  echo "Uso: $0 <archivo.dump> [--si]"; echo "Respaldos disponibles:"; ls -1 respaldos/*.dump 2>/dev/null | xargs -n1 basename
  exit 1
fi
if [ "${2:-}" != "--si" ]; then
  read -r -p "Esto REEMPLAZA la base de datos actual por '$ARCHIVO'. Escribe SI para continuar: " r
  [ "$r" = "SI" ] || { echo "Cancelado."; exit 1; }
fi
INICIO=$(date +%s)
docker compose exec -T respaldo sh -c "
  PGPASSWORD=\"\$POSTGRES_PASSWORD\" pg_restore -h postgres -U \"\$POSTGRES_USER\" -d \"\$POSTGRES_DB\" \
    --clean --if-exists --no-owner /respaldos/$ARCHIVO"
echo "✅ Base de datos restaurada desde $ARCHIVO en $(( $(date +%s) - INICIO )) s"
