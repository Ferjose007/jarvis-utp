#!/bin/sh
# =====================================================================
# RESPALDOS AUTOMÁTICOS (parte del plan de recuperación ante desastres, DRP).
# Cada RESPALDO_CADA_HORAS horas guarda:
#   - la base de datos completa (pg_dump en formato comprimido .dump)
#   - los PDF de los sílabos (archivo .tar.gz del volumen "archivos")
# en la carpeta ./respaldos del host. Borra los de más de RESPALDO_DIAS días.
# RPO (datos que podríamos perder) = como máximo el intervalo entre respaldos.
# En GCP: respaldos automáticos de Cloud SQL + versionado del bucket de Cloud Storage.
# =====================================================================
set -e
mkdir -p /respaldos
while true; do
  FECHA=$(date +%Y%m%d_%H%M%S)
  if PGPASSWORD="$POSTGRES_PASSWORD" pg_dump -h postgres -U "$POSTGRES_USER" -d "$POSTGRES_DB" \
       -Fc -f "/respaldos/jarvis_$FECHA.dump"; then
    tar -czf "/respaldos/archivos_$FECHA.tar.gz" -C /datos/archivos .
    echo "{\"servicio\":\"respaldo\",\"nivel\":\"INFO\",\"mensaje\":\"Respaldo creado\",\"archivo\":\"jarvis_$FECHA.dump\"}"
  else
    echo "{\"servicio\":\"respaldo\",\"nivel\":\"ERROR\",\"mensaje\":\"Falló el respaldo de PostgreSQL\"}"
  fi
  find /respaldos -type f -mtime +"${RESPALDO_DIAS:-7}" -delete
  sleep $(( ${RESPALDO_CADA_HORAS:-6} * 3600 ))
done
