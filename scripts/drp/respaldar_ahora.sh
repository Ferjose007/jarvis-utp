#!/usr/bin/env bash
# =====================================================================
# DRP · Respaldo MANUAL inmediato (además de los automáticos cada 6 h).
# Uso: bash scripts/drp/respaldar_ahora.sh
# Deja en ./respaldos/ la base de datos (.dump) y los PDF (.tar.gz).
# =====================================================================
set -euo pipefail
cd "$(dirname "$0")/../.."
FECHA=$(date +%Y%m%d_%H%M%S)
docker compose exec -T respaldo sh -c "
  PGPASSWORD=\"\$POSTGRES_PASSWORD\" pg_dump -h postgres -U \"\$POSTGRES_USER\" -d \"\$POSTGRES_DB\" -Fc -f /respaldos/manual_$FECHA.dump &&
  tar -czf /respaldos/manual_archivos_$FECHA.tar.gz -C /datos/archivos ."
echo "✅ Respaldo creado:"
ls -lh "respaldos/manual_$FECHA.dump" "respaldos/manual_archivos_$FECHA.tar.gz"
