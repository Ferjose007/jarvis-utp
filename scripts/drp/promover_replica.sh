#!/usr/bin/env bash
# =====================================================================
# DRP · CONMUTACIÓN (failover): el primario de PostgreSQL se perdió.
#   1. Promueve la réplica a primario (deja de ser solo lectura).
#   2. Apunta servicio-memoria a la réplica (DB_HOST=postgres-replica, guardado en .env).
#   3. Mide cuánto tardó el sistema en volver a atender (RTO real).
# Uso: bash scripts/drp/promover_replica.sh [--simular-caida]
#   --simular-caida  detiene antes el primario, para practicar el procedimiento en la demo.
# Para volver a la normalidad: bash scripts/drp/volver_al_primario.sh
# En GCP, Cloud SQL con alta disponibilidad hace estos pasos solo (failover automático).
# =====================================================================
set -euo pipefail
cd "$(dirname "$0")/../.."
INICIO=$(date +%s)

if [ "${1:-}" = "--simular-caida" ]; then
  echo "💥 Simulando la pérdida del primario (docker compose stop postgres)..."
  docker compose stop postgres >/dev/null
fi

echo "1/3 Promoviendo la réplica a primario..."
docker compose exec -T postgres-replica psql -U "${POSTGRES_USER:-jarvis}" -d postgres -tAc "SELECT pg_promote(true, 30)"
docker compose exec -T postgres-replica psql -U "${POSTGRES_USER:-jarvis}" -d postgres -tAc "SELECT pg_is_in_recovery()" | grep -q f \
  && echo "    la réplica ya acepta escrituras"

echo "2/3 Apuntando servicio-memoria a postgres-replica..."
if grep -q '^DB_HOST=' .env; then sed -i 's/^DB_HOST=.*/DB_HOST=postgres-replica/' .env; else echo "DB_HOST=postgres-replica" >> .env; fi
docker compose up -d --no-deps servicio-memoria >/dev/null 2>&1

echo "3/3 Esperando a que servicio-memoria esté listo..."
for _ in $(seq 1 60); do
  sanos=$(docker compose ps servicio-memoria --format '{{.Health}}' | grep -c '^healthy$' || true)
  [ "$sanos" -ge 1 ] && break; sleep 2
done
echo "✅ Conmutación completa. RTO medido: $(( $(date +%s) - INICIO )) s"
echo "   Ahora el primario es postgres-replica. Para volver: bash scripts/drp/volver_al_primario.sh"
