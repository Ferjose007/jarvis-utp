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
dentro() {  # dentro <servicio> <url>  -> imprime el código HTTP
  docker compose exec -T "$1" python -c "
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

falla_ia() {  # falla_ia true|false  -> activa/desactiva la caída simulada (token desde el entorno del contenedor)
  docker compose exec -T servicio-ia python -c "
import json, os, urllib.request
req = urllib.request.Request('http://127.0.0.1:8001/admin/falla', method='POST',
    data=json.dumps({'activar': $1}).encode(),
    headers={'Content-Type': 'application/json', 'X-Admin-Token': os.environ['ADMIN_TOKEN']})
print(urllib.request.urlopen(req, timeout=5).read().decode())"
}

# ---------------------------------------------------------------------
titulo "1. Health checks (/health, /ready, /metrics)"
[ "$(curl -s -o /dev/null -w '%{http_code}' "$BASE/nginx-health")" = "200" ] \
  && ok "web /nginx-health" || fallo "web /nginx-health"
for par in api-gateway:8000 servicio-ia:8001 servicio-memoria:8002; do
  svc=${par%%:*}; puerto=${par##*:}
  for ruta in health ready metrics; do
    codigo=$(dentro "$svc" "http://127.0.0.1:$puerto/$ruta" | tr -d '\r')
    [ "$codigo" = "200" ] && ok "$svc /$ruta" || fallo "$svc /$ruta (HTTP $codigo)"
  done
done
codigo=$(dentro worker-recordatorios "http://127.0.0.1:8003/metrics" | tr -d '\r')
[ "$codigo" = "200" ] && ok "worker-recordatorios /metrics" || fallo "worker-recordatorios /metrics"
docker compose exec -T worker-recordatorios python -c \
  "import os,sys,time; sys.exit(0 if time.time()-os.path.getmtime('/tmp/vivo')<60 else 1)" \
  && ok "worker-recordatorios latido /tmp/vivo" || fallo "worker-recordatorios latido /tmp/vivo"
for svc in postgres redis; do
  estado=$(docker inspect -f '{{.State.Health.Status}}' "$(docker compose ps -q $svc)")
  [ "$estado" = "healthy" ] && ok "$svc healthy" || fallo "$svc ($estado)"
done

# ---------------------------------------------------------------------
titulo "2. Subida de sílabos"
[ -f scripts/datos_ejemplo/silabo_servicios_cloud.pdf ] || python scripts/datos_ejemplo/generar_silabo.py
for par in "silabo_servicios_cloud.pdf|Servicios Cloud" "silabo_base_de_datos.pdf|Base de Datos"; do
  archivo=${par%%|*}; curso=${par##*|}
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
falla_ia True > /dev/null && ok "falla simulada ACTIVADA" || fallo "no se pudo activar la falla"
todas_basico=1
for i in 1 2 3 4; do
  f=$(campo "$(preguntar "Pregunta de falla $i sobre Kubernetes $SELLO" "Servicios Cloud")" fuente)
  echo "   pregunta $i -> fuente=$f"
  [ "$f" = "modo_basico" ] || todas_basico=0
done
[ $todas_basico = 1 ] && ok "las 4 preguntas respondidas en modo_basico (sin error 500)" || fallo "alguna pregunta no fue modo_basico"
cb=$(campo "$(curl -s "$BASE/api/estado")" circuit_breaker)
[ "$cb" = "abierto" ] && ok "/api/estado -> circuito abierto" || fallo "/api/estado -> circuito $cb"
falla_ia False > /dev/null && ok "falla simulada DESACTIVADA" || fallo "no se pudo desactivar la falla"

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
titulo "Extra. Aislamiento de red"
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
