"""
Autoescalador horizontal para Docker Compose: imita al HPA (Horizontal Pod Autoscaler) de Kubernetes.

Cada 15 s pregunta a Prometheus el uso medio de CPU de las réplicas de servicio-ia y decide
cuántas réplicas hacen falta con la MISMA fórmula que el HPA:

    réplicas_deseadas = ceil( réplicas_actuales × CPU_actual / CPU_objetivo )

limitada entre --min y --max. Para no "rebotar":
  - escala HACIA ARRIBA de inmediato (la carga ya llegó),
  - escala HACIA ABAJO solo si la recomendación se mantiene baja durante 60 s (estabilización).
Aplica el cambio con:  docker compose up -d --no-deps --no-recreate --scale servicio-ia=N servicio-ia
Las réplicas nuevas reciben tráfico solas (el gateway las descubre por DNS) y Prometheus
las empieza a medir (dns_sd_configs).

Uso:  python scripts/autoescalador.py              (Ctrl+C para detener)
      python scripts/autoescalador.py --objetivo 0.5 --min 2 --max 5
"""
import argparse
import json
import math
import os
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime

RAIZ = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
SERVICIO = "servicio-ia"
CONSULTA_CPU = ('sum by (name) (rate(container_cpu_usage_seconds_total{'
                'container_label_com_docker_compose_service="servicio-ia"}[30s]))')


# La consola de Windows usa cp1252 por defecto: forzamos UTF-8 para poder imprimir tildes y símbolos.
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

def prometheus(url: str, consulta: str) -> list:
    q = urllib.parse.urlencode({"query": consulta})
    with urllib.request.urlopen(f"{url}/api/v1/query?{q}", timeout=5) as r:
        return json.loads(r.read())["data"]["result"]


def replicas_actuales() -> int:
    salida = subprocess.run(["docker", "compose", "ps", "-q", SERVICIO], cwd=RAIZ,
                            capture_output=True, text=True, check=True).stdout
    return len([x for x in salida.split() if x])


def escalar(n: int) -> None:
    subprocess.run(["docker", "compose", "up", "-d", "--no-deps", "--no-recreate",
                    "--scale", f"{SERVICIO}={n}", SERVICIO],
                   cwd=RAIZ, check=True, capture_output=True)


def log(msg: str) -> None:
    print(f"[{datetime.now():%H:%M:%S}] {msg}", flush=True)


def main() -> None:
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--objetivo", type=float, default=0.5, help="CPU media objetivo por réplica (0.5 = 50 %% de un núcleo)")
    a.add_argument("--min", type=int, default=2)
    a.add_argument("--max", type=int, default=5)
    a.add_argument("--intervalo", type=int, default=15)
    a.add_argument("--estabilizacion", type=int, default=60, help="segundos antes de reducir réplicas")
    a.add_argument("--prometheus", default="http://localhost:9090")
    args = a.parse_args()

    log(f"Autoescalador de {SERVICIO}: objetivo {args.objetivo:.0%} CPU, entre {args.min} y {args.max} réplicas")
    bajo_desde = None
    while True:
        try:
            actuales = replicas_actuales()
            cpus = [float(r["value"][1]) for r in prometheus(args.prometheus, CONSULTA_CPU)]
            cpu_media = sum(cpus) / len(cpus) if cpus else 0.0
            deseadas = math.ceil(actuales * cpu_media / args.objetivo) if cpu_media > 0 else args.min
            deseadas = max(args.min, min(args.max, deseadas))
            estado = f"réplicas={actuales} · CPU media={cpu_media:.0%} · recomendadas={deseadas}"

            if deseadas > actuales:
                log(f"{estado} → ⬆ ESCALANDO a {deseadas}")
                escalar(deseadas)
                bajo_desde = None
            elif deseadas < actuales:
                bajo_desde = bajo_desde or time.time()
                espera = args.estabilizacion - (time.time() - bajo_desde)
                if espera <= 0:
                    log(f"{estado} → ⬇ REDUCIENDO a {deseadas}")
                    escalar(deseadas)
                    bajo_desde = None
                else:
                    log(f"{estado} → esperando {espera:.0f} s de estabilización antes de reducir")
            else:
                bajo_desde = None
                log(estado)
        except Exception as e:  # noqa: BLE001
            log(f"⚠ No se pudo evaluar: {e}")
        time.sleep(args.intervalo)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        log("Autoescalador detenido.")
