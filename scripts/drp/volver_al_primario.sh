#!/usr/bin/env bash
# =====================================================================
# DRP · RETORNO (failback) después de promover_replica.sh.
#   1. Copia los datos actuales (los de postgres-replica, que fue el primario) al primario original.
#   2. Vuelve a apuntar servicio-memoria al primario original.
#   3. Recrea la réplica desde cero para que vuelva a seguir al primario.
# Uso: bash scripts/drp/volver_al_primario.sh [--si]
# =====================================================================
set -euo pipefail
cd "$(dirname "$0")/../.."
if [ "${1:-}" != "--si" ]; then
  read -r -p "Se copiarán los datos de postgres-replica al primario y se recreará la réplica. Escribe SI: " r
  [ "$r" = "SI" ] || { echo "Cancelado."; exit 1; }
fi
FECHA=$(date +%Y%m%d_%H%M%S)

echo "1/4 Respaldo de los datos actuales (desde postgres-replica)..."
docker compose start postgres >/dev/null
docker compose exec -T respaldo sh -c "
  PGPASSWORD=\"\$POSTGRES_PASSWORD\" pg_dump -h postgres-replica -U \"\$POSTGRES_USER\" -d \"\$POSTGRES_DB\" -Fc -f /respaldos/failback_$FECHA.dump"

echo "2/4 Restaurando esos datos en el primario original..."
for _ in $(seq 1 30); do docker compose exec -T postgres pg_isready -q && break; sleep 2; done
docker compose exec -T respaldo sh -c "
  PGPASSWORD=\"\$POSTGRES_PASSWORD\" pg_restore -h postgres -U \"\$POSTGRES_USER\" -d \"\$POSTGRES_DB\" \
    --clean --if-exists --no-owner /respaldos/failback_$FECHA.dump"

echo "3/4 Apuntando servicio-memoria al primario original..."
sed -i 's/^DB_HOST=.*/DB_HOST=postgres/' .env
docker compose up -d --no-deps servicio-memoria >/dev/null 2>&1

echo "4/4 Recreando la réplica (copia nueva desde el primario)..."
docker compose rm -sf postgres-replica >/dev/null 2>&1
docker volume rm "$(basename "$PWD")_datos_postgres_replica" >/dev/null
docker compose up -d postgres-replica >/dev/null 2>&1
for _ in $(seq 1 60); do
  estado=$(docker compose exec -T postgres psql -U "${POSTGRES_USER:-jarvis}" -d postgres -tAc "select state from pg_stat_replication" 2>/dev/null || true)
  [ "$estado" = "streaming" ] && break; sleep 2
done
echo "✅ Sistema de vuelta en el primario original; réplica: ${estado:-sin conectar}"
