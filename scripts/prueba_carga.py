"""
Prueba de carga de Jarvis UTP (solo librería estándar de Python, nada que instalar).

Simula N estudiantes haciendo preguntas DISTINTAS sin parar durante S segundos, para que
no las responda la caché y la carga llegue a servicio-ia (que consume CPU por respuesta).
Al final muestra peticiones por segundo, latencias (p50 / p95), fuentes y errores.

Uso:  python scripts/prueba_carga.py --usuarios 20 --segundos 90
      (mientras tanto, mira Grafana: http://localhost:3000)
"""
import argparse
import json
import os
import random
import statistics
import sys
import threading
import time
import urllib.request

TEMAS = ["examen parcial", "proyecto final", "unidad 3", "kubernetes", "docker", "evaluaciones",
         "bibliografía", "práctica calificada", "normalización", "SQL", "laboratorio", "créditos",
         "sumilla", "semana 8", "porcentaje", "sustentación", "GKE", "Cloud SQL", "contenedores"]
PLANTILLAS = ["¿Cuándo es el {t}?", "¿Qué se ve en {t}?", "¿Cuánto vale {t}?", "Explícame {t}",
              "¿Qué dice el sílabo sobre {t}?"]


# La consola de Windows usa cp1252 por defecto: forzamos UTF-8 para poder imprimir tildes y símbolos.
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

def leer_puerto() -> str:
    try:
        with open(os.path.join(os.path.dirname(__file__), "..", ".env"), encoding="utf-8") as f:
            for linea in f:
                if linea.startswith("WEB_PUERTO="):
                    return linea.split("=", 1)[1].strip()
    except OSError:
        pass
    return "8080"


def estudiante(n: int, url: str, fin: float, resultados: list, candado: threading.Lock) -> None:
    contador = 0
    while time.time() < fin:
        contador += 1
        # Pregunta única (número al final) para evitar la caché y forzar trabajo real de la IA.
        pregunta = random.choice(PLANTILLAS).format(t=random.choice(TEMAS)) + f" (#{n}-{contador})"
        cuerpo = json.dumps({"usuario_id": f"carga{n}", "mensaje": pregunta}).encode("utf-8")
        peticion = urllib.request.Request(url, data=cuerpo, headers={"Content-Type": "application/json"})
        inicio = time.perf_counter()
        try:
            with urllib.request.urlopen(peticion, timeout=30) as r:
                datos = json.loads(r.read())
            fila = (time.perf_counter() - inicio, datos.get("fuente", "?"), datos.get("atendido_por", "?"), None)
        except Exception as e:  # noqa: BLE001
            fila = (time.perf_counter() - inicio, "error", "-", type(e).__name__)
        with candado:
            resultados.append(fila)


def percentil(valores: list, p: float) -> float:
    valores = sorted(valores)
    return valores[min(len(valores) - 1, int(len(valores) * p))] if valores else 0.0


def main() -> None:
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--usuarios", type=int, default=20, help="estudiantes simultáneos (por defecto 20)")
    a.add_argument("--segundos", type=int, default=90, help="duración de la prueba (por defecto 90)")
    a.add_argument("--url", default=f"http://localhost:{leer_puerto()}/api/chat")
    args = a.parse_args()

    print(f"Lanzando {args.usuarios} estudiantes durante {args.segundos} s contra {args.url} ...")
    resultados, candado = [], threading.Lock()
    fin = time.time() + args.segundos
    hilos = [threading.Thread(target=estudiante, args=(i, args.url, fin, resultados, candado), daemon=True)
             for i in range(args.usuarios)]
    inicio = time.time()
    for h in hilos:
        h.start()
    while any(h.is_alive() for h in hilos):
        time.sleep(10)
        with candado:
            ultimos = [r for r in resultados[-200:] if r[1] != "error"]
        p50 = statistics.median([r[0] for r in ultimos]) * 1000 if ultimos else 0
        print(f"  {int(time.time() - inicio):>4} s · {len(resultados):>5} respuestas · mediana reciente {p50:.0f} ms")
    duracion = time.time() - inicio

    tiempos = [r[0] for r in resultados if r[1] != "error"]
    fuentes, replicas, errores = {}, {}, {}
    for t, fuente, replica, error in resultados:
        fuentes[fuente] = fuentes.get(fuente, 0) + 1
        replicas[replica] = replicas.get(replica, 0) + 1
        if error:
            errores[error] = errores.get(error, 0) + 1
    print("\n══════════ Resultado de la prueba de carga ══════════")
    print(f"Peticiones totales : {len(resultados)}  ({len(resultados) / duracion:.1f} por segundo)")
    print(f"Latencia mediana   : {statistics.median(tiempos) * 1000:.0f} ms" if tiempos else "Latencia: sin datos")
    print(f"Latencia p95       : {percentil(tiempos, 0.95) * 1000:.0f} ms")
    print(f"Fuentes            : {fuentes}")
    print(f"Por réplica gateway: {replicas}")
    print(f"Errores            : {errores or 'ninguno'}")


if __name__ == "__main__":
    main()
