#!/bin/sh
# =====================================================================
# Arranque de la RÉPLICA de PostgreSQL (hot standby).
# La primera vez (volumen vacío) copia todos los datos del primario con pg_basebackup;
# después queda recibiendo cada cambio en tiempo real (streaming replication).
# Es redundancia de datos: si el primario se pierde, la réplica se "promueve" a primario
# (ver scripts/drp/promover_replica.sh). En GCP esto lo hace Cloud SQL con alta disponibilidad.
# =====================================================================
set -e

if [ ! -s "$PGDATA/PG_VERSION" ]; then
  echo "Réplica vacía: esperando al primario ($PRIMARIO_HOST)..."
  until pg_isready -h "$PRIMARIO_HOST" -U "$POSTGRES_USER" >/dev/null 2>&1; do sleep 2; done

  # Crea (si no existe) el usuario dedicado a la replicación, con permiso REPLICATION y nada más.
  PGPASSWORD="$POSTGRES_PASSWORD" psql -h "$PRIMARIO_HOST" -U "$POSTGRES_USER" -d "$POSTGRES_DB" \
    -v ON_ERROR_STOP=1 -v clave="$REPLICA_PASSWORD" <<'SQL'
SELECT format('CREATE ROLE replicador WITH REPLICATION LOGIN PASSWORD %L', :'clave')
WHERE NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'replicador') \gexec
SQL

  echo "Copiando los datos del primario (pg_basebackup)..."
  # -R: escribe la configuración para seguir al primario · -X stream: incluye los cambios en curso
  PGPASSWORD="$REPLICA_PASSWORD" pg_basebackup -h "$PRIMARIO_HOST" -U replicador \
    -D "$PGDATA" -R -X stream
  chmod 700 "$PGDATA"
  echo "Copia inicial terminada: la réplica sigue al primario en tiempo real."
fi

exec postgres
