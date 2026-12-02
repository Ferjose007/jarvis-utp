#!/usr/bin/env bash
# =====================================================================
# Prueba de humo de Jarvis UTP (con Docker Compose levantado).
# Uso (desde la raíz del repo):   bash scripts/prueba_humo.sh
# En Windows: ejecútalo con Git Bash.
# Requisitos: docker, curl y los PDF de scripts/datos_ejemplo (se generan si faltan).
# =====================================================================
set -u
cd "$(dirname "$0")/.."

# Puerto de la web: el de .env (WEB_PUERTO) o 8080 por defecto.
PUERTO=$(grep -E '^WEB_PUERTO=' .env 2>/dev/null | cut -d= -f2 | tr -d '\r')
BASE="http://localhost:${PUERTO:-8080}"
USUARIO="humo$(date +%s)"   # usuario y textos únicos: la prueba se puede repetir sin "ensuciar" resultados
SELLO=$(date +%s)
OK=0; FALLOS=0

ok()    { echo "✅ $1"; OK=$((OK+1)); }
fallo() { echo "❌ $1"; FALLOS=$((FALLOS+1)); }
titulo(){ echo; echo "── $1 ──"; }
# Extrae el valor de un campo de texto de un JSON plano: campo '{"fuente":"ia"}' fuente -> ia
campo() { echo "$1" | grep -o "\"$2\":\"[^\"]*\"" | head -1 | cut -d'"' -f4; }

# Llama a un endpoint HTTP DENTRO de un contenedor (para servicios no expuestos al host).
dentro() {  # dentro <id_contenedor> <url>  -> imprime el código HTTP
  docker exec "$1" python -c "
import sys, urllib.request, urllib.error
try:
    print(urllib.request.urlopen('$2', timeout=5).status)
except urllib.error.HTTPError as e:
    print(e.code)
except Exception:
    print(0)"
}

# Enviamos el JSON por la entrada estándar (--data-binary @-): en Windows, curl.exe recodifica
# los argumentos de la línea de comandos y rompería las tildes y la "¿".
post_json() {  # post_json <ruta> <json> [opciones extra de curl]
  local ruta=$1 json=$2; shift 2
  printf '%s' "$json" | curl -s "$@" -X POST "$BASE$ruta" -H "Content-Type: application/json" --data-binary @-
}

preguntar() {  # preguntar "<mensaje>" "<curso>"  -> JSON de respuesta
  post_json /api/chat "{\"usuario_id\":\"$USUARIO\",\"mensaje\":\"$1\",\"curso\":\"$2\"}"
}


# ---------------------------------------------------------------------
titulo "1. Health checks (/health, /ready, /metrics)"
[ "$(curl -s -o /dev/null -w '%{http_code}' "$BASE/nginx-health")" = "200" ] \
  && ok "web /nginx-health" || fallo "web /nginx-health"
for par in api-gateway:8000 servicio-ia:8001 servicio-memoria:8002; do
  svc=${par%%:*}; puerto=${par##*:}
  ids=$(docker compose ps -q "$svc"); n=$(echo "$ids" | wc -w); malas=0
  for id in $ids; do           # se prueba CADA réplica, no solo una
    for ruta in health ready metrics; do
      codigo=$(dentro "$id" "http://127.0.0.1:$puerto/$ruta" | tr -d '\r')
      [ "$codigo" = "200" ] || malas=$((malas+1))
    done
  done
  [ $malas = 0 ] && ok "$svc: /health, /ready y /metrics OK en sus $n réplicas" || fallo "$svc: $malas respuestas no 200"
done
codigo=$(dentro "$(docker compose ps -q worker-recordatorios | head -1)" "http://127.0.0.1:8003/metrics" | tr -d '\r')
[ "$codigo" = "200" ] && ok "worker-recordatorios /metrics" || fallo "worker-recordatorios /metrics"
docker compose exec -T worker-recordatorios python -c \
  "import os,sys,time; sys.exit(0 if time.time()-os.path.getmtime('/tmp/vivo')<60 else 1)" \
  && ok "worker-recordatorios latido /tmp/vivo" || fallo "worker-recordatorios latido /tmp/vivo"
for svc in postgres postgres-replica redis; do
  estado=$(docker inspect -f '{{.State.Health.Status}}' "$(docker compose ps -q $svc)")
  [ "$estado" = "healthy" ] && ok "$svc healthy" || fallo "$svc ($estado)"
done

# ---------------------------------------------------------------------
titulo "2. Subida de sílabos"
[ -f scripts/datos_ejemplo/silabo_servicios_cloud.pdf ] || python scripts/datos_ejemplo/generar_silabo.py
for par in "silabo_servicios_cloud.pdf|Servicios Cloud" "silabo_base_de_datos.pdf|Base de Datos"; do
  archivo=${par%%|*}; curso=${par##*|}
  if curl -s "$BASE/api/documentos" | grep -q "\"nombre\":\"$archivo\""; then
    ok "$archivo ya estaba cargado (no se duplica)"; continue
  fi
  r=$(curl -s -X POST "$BASE/api/documentos" -F "archivo=@scripts/datos_ejemplo/$archivo;type=application/pdf" -F "curso=$curso")
  echo "$r" | grep -q '"fragmentos"' && ok "subido $archivo ($curso)" || fallo "subida $archivo: $r"
done

# ---------------------------------------------------------------------
titulo "3. Chat: IA y luego Caché"
# Si una ejecución anterior dejó el circuito abierto, esperamos a que pase a semi-abierto.
for _ in $(seq 1 40); do
  [ "$(campo "$(curl -s "$BASE/api/estado")" circuit_breaker)" != "abierto" ] && break; sleep 1
done
P="¿Cuándo es el examen parcial de Servicios Cloud? (prueba $SELLO)"
r1=$(preguntar "$P" "Servicios Cloud"); f1=$(campo "$r1" fuente)
[ "$f1" = "ia" ] && ok "primera pregunta -> fuente=ia" || fallo "primera pregunta -> fuente=$f1"
echo "   respuesta: $(campo "$r1" respuesta | cut -c1-110)…"
r2=$(preguntar "$P" "Servicios Cloud"); f2=$(campo "$r2" fuente)
[ "$f2" = "cache" ] && ok "pregunta repetida -> fuente=cache" || fallo "pregunta repetida -> fuente=$f2"
cabecera=$(curl -s -D - -o /dev/null "$BASE/api/estado" | grep -i '^x-atendido-por' | tr -d '\r')
[ -n "$cabecera" ] && ok "cabecera presente ($cabecera)" || fallo "falta cabecera X-Atendido-Por"

# ---------------------------------------------------------------------
titulo "4. Recordatorio por la cola"
codigo=$(post_json /api/recordatorios \
  "{\"usuario_id\":\"$USUARIO\",\"texto\":\"Entregar informe $SELLO\",\"fecha_entrega\":\"2026-12-10\"}" -o /dev/null -w '%{http_code}')
[ "$codigo" = "202" ] && ok "POST /api/recordatorios -> 202 Accepted" || fallo "POST recordatorio -> $codigo"
sleep 3
curl -s "$BASE/api/recordatorios/$USUARIO" | grep -q "Entregar informe $SELLO" \
  && ok "el recordatorio aparece en la lista tras 3 s" || fallo "el recordatorio no aparece"

# ---------------------------------------------------------------------
titulo "5. Circuit breaker (falla simulada de la IA)"
bash scripts/falla_ia.sh on > /dev/null && ok "falla simulada ACTIVADA en todas las réplicas de la IA" || fallo "no se pudo activar la falla"
# Cada réplica del gateway tiene su propio circuit breaker: enviamos 15 preguntas para que
# todas (3 réplicas) acumulen al menos 3 fallos y abran su circuito.
todas_basico=1; cuenta=""
for i in $(seq 1 15); do
  f=$(campo "$(preguntar "Pregunta de falla $i sobre Kubernetes $SELLO" "Servicios Cloud")" fuente)
  cuenta="$cuenta $f"; [ "$f" = "modo_basico" ] || todas_basico=0
done
echo "   fuentes:$(echo $cuenta | tr ' ' '\n' | sort | uniq -c | tr '\n' ' ')"
[ $todas_basico = 1 ] && ok "las 15 preguntas respondidas en modo_basico (sin error 500)" || fallo "alguna pregunta no fue modo_basico"
abiertos=0
for i in $(seq 1 6); do [ "$(campo "$(curl -s "$BASE/api/estado")" circuit_breaker)" = "abierto" ] && abiertos=$((abiertos+1)); done
[ $abiertos = 6 ] && ok "/api/estado -> circuito abierto en las réplicas consultadas (6/6)" || fallo "/api/estado -> abierto solo $abiertos/6"
alerta=0
for _ in $(seq 1 10); do
  curl -s "localhost:9090/api/v1/alerts" | grep -q '"alertname":"CircuitBreakerAbierto"' && { alerta=1; break; }; sleep 2
done
[ $alerta = 1 ] && ok "Prometheus disparó la alerta CircuitBreakerAbierto" || fallo "no se disparó la alerta CircuitBreakerAbierto"
bash scripts/falla_ia.sh off > /dev/null && ok "falla simulada DESACTIVADA" || fallo "no se pudo desactivar la falla"

# ---------------------------------------------------------------------
titulo "6. Resiliencia de la cola (servicio-memoria caído)"
docker compose stop servicio-memoria > /dev/null 2>&1 && ok "servicio-memoria detenido"
codigo=$(post_json /api/recordatorios \
  "{\"usuario_id\":\"$USUARIO\",\"texto\":\"Recordatorio resiliente $SELLO\",\"fecha_entrega\":\"2026-12-03\"}" -o /dev/null -w '%{http_code}')
[ "$codigo" = "202" ] && ok "con memoria caída, POST /api/recordatorios -> 202" || fallo "con memoria caída -> $codigo"
sleep 4
docker compose start servicio-memoria > /dev/null 2>&1 && ok "servicio-memoria levantado de nuevo"
encontrado=0
for _ in $(seq 1 30); do   # el worker reintenta con backoff (máx. 30 s)
  if curl -s "$BASE/api/recordatorios/$USUARIO" | grep -q "Recordatorio resiliente $SELLO"; then encontrado=1; break; fi
  sleep 2
done
[ $encontrado = 1 ] && ok "el recordatorio NO se perdió (guardado tras volver memoria)" || fallo "el recordatorio se perdió"

# ---------------------------------------------------------------------
titulo "7. Alta disponibilidad: cae una réplica del gateway"
victima=$(docker compose ps -q api-gateway | head -1)
docker stop "$victima" > /dev/null && ok "réplica del gateway detenida (${victima:0:12})"
bien=0
for i in $(seq 1 9); do [ "$(curl -s -o /dev/null -w '%{http_code}' "$BASE/api/estado")" = "200" ] && bien=$((bien+1)); done
[ $bien = 9 ] && ok "9/9 peticiones atendidas por las réplicas restantes" || fallo "solo $bien/9 peticiones OK con una réplica caída"
docker start "$victima" > /dev/null && ok "réplica del gateway arrancada de nuevo"

# ---------------------------------------------------------------------
titulo "8. Monitoreo"
abajo=$(curl -s localhost:9090/api/v1/targets | grep -o '"health":"down"' | wc -l)
arriba=$(curl -s localhost:9090/api/v1/targets | grep -o '"health":"up"' | wc -l)
[ "$abajo" -le 1 ] && [ "$arriba" -ge 10 ] && ok "Prometheus mide $arriba objetivos (caídos: $abajo; puede ser la réplica recién reiniciada)" || fallo "Prometheus: $arriba arriba, $abajo caídos"
curl -s localhost:3000/api/health | grep -q '"database": *"ok"' && ok "Grafana operativo (http://localhost:3000)" || fallo "Grafana no responde"
curl -s -G localhost:3000/api/datasources/proxy/uid/loki/loki/api/v1/label/servicio/values | grep -q api-gateway \
  && ok "Loki recibe los logs de los contenedores" || fallo "Loki no tiene logs"

# ---------------------------------------------------------------------
titulo "9. Replicación y respaldos (DRP)"
estado_rep=$(docker compose exec -T postgres psql -U "${POSTGRES_USER:-jarvis}" -d postgres -tAc "select state from pg_stat_replication" | tr -d '\r')
[ "$estado_rep" = "streaming" ] && ok "réplica de PostgreSQL en modo streaming" || fallo "réplica: '$estado_rep'"
en_replica=$(docker compose exec -T postgres-replica psql -U "${POSTGRES_USER:-jarvis}" -d "${POSTGRES_DB:-jarvis}" -tAc \
  "select count(*) from recordatorios where texto = 'Entregar informe $SELLO'" | tr -d '\r')
[ "$en_replica" = "1" ] && ok "el recordatorio de esta prueba ya está copiado en la réplica" || fallo "dato no replicado ($en_replica)"
ls respaldos/*.dump > /dev/null 2>&1 && ok "hay respaldos en ./respaldos ($(ls respaldos/*.dump | wc -l) archivos .dump)" || fallo "no hay respaldos"

# ---------------------------------------------------------------------
titulo "10. Aislamiento de red"
for puerto in 5432 6379 8001 8002 8003; do
  if curl -s -m 2 -o /dev/null "http://localhost:$puerto" 2>/dev/null; then fallo "puerto $puerto accesible desde el host"
  else ok "puerto $puerto NO accesible desde el host"; fi
done
red=$(docker network ls --format '{{.Name}}' | grep 'red_privada$' | head -1)
[ "$(docker network inspect -f '{{.Internal}}' "$red")" = "true" ] && ok "$red es internal=true" || fallo "$red no es interna"

# ---------------------------------------------------------------------
echo
echo "══════════════════════════════════════"
echo " Resumen: $OK ✅   $FALLOS ❌"
echo "══════════════════════════════════════"
[ $FALLOS -eq 0 ]
