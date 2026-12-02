# Chuleta de sustentación · Jarvis UTP

Respuestas cortas para las preguntas más probables del docente.

**1. ¿Por qué partieron el monolito en microservicios?**
Porque el monolito era un punto único de fallo y no escalaba por partes: si la IA iba lenta, bloqueaba
también el historial y los recordatorios. Además usaba SQLite y archivos en disco local, que impiden tener
varias instancias. Separados, cada servicio escala, falla y se despliega por su cuenta.

**2. ¿Por qué un *multi-stage build*?**
La primera etapa (`builder`) instala las dependencias; la final copia solo el resultado (`/install`) y el
código. Las herramientas de build y la caché de pip no llegan a la imagen final: queda más pequeña
(46–73 MB comprimidos), se descarga más rápido en GKE y tiene menos superficie de ataque.

**3. ¿Por qué copian `requirements.txt` antes que el código?**
Por la caché de capas: si solo cambia el código, Docker reutiliza la capa del `pip install` y la
reconstrucción tarda segundos en vez de minutos.

**4. ¿Por qué un usuario no root?**
Si alguien explota una vulnerabilidad de la aplicación, obtiene un usuario sin privilegios (UID 10001)
y no root dentro del contenedor. Además, Kubernetes puede exigirlo con `runAsNonRoot`.

**5. ¿Qué hace el circuit breaker?**
Cuenta los fallos seguidos al llamar a la IA. Con 3 fallos **abre** el circuito y durante 30 s ni la llama:
responde al instante en "modo básico" con los fragmentos de sílabo encontrados. Después pasa a
**semi-abierto** y deja pasar una llamada de prueba: si funciona se **cierra**; si falla, se vuelve a abrir.
Así el usuario nunca ve un error 500 y no se sobrecarga un servicio que ya está caído.

**6. ¿Por qué la red privada es `internal: true`?**
Docker no le da conexión con el exterior: PostgreSQL, Redis, servicio-ia y servicio-memoria no son
accesibles desde el host ni desde internet. Solo `web` publica el puerto de la aplicación (además de Grafana y Prometheus para administración), y el gateway es el único puente
entre la red pública y la privada. Es el equivalente a una subred privada de la VPC con reglas de firewall.

**7. ¿Y por qué servicio-ia tiene otra red más?**
Porque necesita **salir** a internet para llamar a Gemini. La red `red_salida` le da salida sin abrir la
red privada. En GCP esto es **Cloud NAT**: los pods salen a internet, pero nadie puede entrar hacia ellos.

**8. ¿Por qué Redis y no solo la base de datos?**
Redis guarda en memoria: leer la caché tarda menos de 1 ms, frente a unos 200 ms de generar la respuesta.
Tiene expiración automática (TTL de 1 hora) y listas que sirven de cola (`LPUSH` del gateway + `BRPOP`
del worker). Hacer lo mismo en PostgreSQL añadiría carga y sondeos continuos a la base de datos.

**9. ¿Qué pasa si cae Redis?**
El chat sigue funcionando sin caché (degradación elegante: cada pregunta va a la IA). Crear recordatorios
responde 503 con un mensaje claro, porque no hay dónde encolarlos. Como Redis tiene `--appendonly yes`,
al volver recupera los mensajes que quedaban en la cola. En GCP usaríamos Memorystore.

**10. ¿Qué pasa si cae servicio-memoria? ¿Se pierden los recordatorios?**
No. El gateway los deja en la cola y responde `202 Accepted`. El worker intenta guardarlos; si memoria no
responde, **devuelve el mensaje a la cola** y reintenta con *backoff* exponencial (1, 2, 4… hasta 30 s).
Además, cada recordatorio lleva un `id_solicitud` único y memoria no lo duplica si se reintenta.
La prueba de humo lo demuestra deteniendo `servicio-memoria`.

**Extra · ¿Diferencia entre `/health` y `/ready`?**
`/health` (*liveness*) dice si el proceso está vivo; si falla, Kubernetes reinicia el contenedor.
`/ready` (*readiness*) dice si puede atender, porque sus dependencias responden (por ejemplo, la base de datos);
si falla, Kubernetes deja de enviarle tráfico sin reiniciarlo.

**Extra · ¿Para qué sirve `restart: unless-stopped` y los límites de recursos?**
El primero reinicia automáticamente un contenedor que se cae (primer nivel de tolerancia a fallos). Los
límites de CPU y memoria impiden que un servicio acapare la máquina; en Kubernetes se convierten en
`resources.limits` y son la base del HPA.

**Extra · ¿Por qué el modo mock consume CPU a propósito?**
Para simular el costo de generar una respuesta (150 ms de CPU calculando hashes). Así, en MD-04 el HPA
tiene una métrica real de CPU con la que escalar, sin depender de internet ni pagar por la API.

---

# Segunda parte · Infraestructura, monitoreo, escalado y DRP

**11. ¿Cómo monitorean el sistema?**
Prometheus guarda métricas como **series temporales**: cada 5 s lee el `/metrics` de cada réplica. Las
descubre solo, por DNS, aunque el autoescalador agregue réplicas. cAdvisor aporta la CPU, la memoria y el
disco de cada contenedor; los exporters, el estado de PostgreSQL y de Redis; y Loki guarda los logs JSON.
Grafana lo muestra todo en un tablero que se refresca cada 5 s. En GCP sería Cloud Monitoring con Cloud Logging.

**12. ¿Qué alertas tienen?**
Réplica caída, circuit breaker abierto, CPU alta en la IA, latencia alta del chat, cola acumulada y réplica
de la base de datos desconectada o atrasada. Cada regla tiene un `for:`, el tiempo que la condición debe
mantenerse antes de avisar, para evitar falsas alarmas.

**13. ¿Cómo funciona el autoescalado?**
`autoescalador.py` imita al HPA de Kubernetes. Cada 15 s pide a Prometheus la CPU media de la IA y calcula
`réplicas = ⌈ réplicas_actuales × CPU_actual / 50 % ⌉`, entre 2 y 5. Sube de inmediato, pero solo baja si la
recomendación se mantiene durante 60 s; esa espera se llama estabilización y evita el *flapping*. En la
prueba, con 25 usuarios pasó de 2 a 5 réplicas y volvió a 2.

**14. ¿Escalado horizontal o vertical?**
- **Horizontal** (más copias): gateway, IA y memoria, porque no guardan estado.
- **Vertical** (más recursos por copia): se hace subiendo `deploy.resources.limits`; en Kubernetes, `resources` o el VPA.

Preferimos el horizontal porque también da alta disponibilidad.

**15. ¿Cómo se reparte la carga entre réplicas?**
Nginx resuelve `api-gateway` cada 5 s en el DNS de Docker y reparte las peticiones en round-robin; si una
réplica falla, reintenta en otra. El gateway, a su vez, abre una conexión nueva hacia la IA en cada llamada,
y el DNS devuelve las réplicas en distinto orden. En la prueba de carga, el reparto entre los 3 gateways fue
2 018 / 1 989 / 1 997 peticiones.

**16. ¿Qué pasa si se cae la base de datos?**
Hay una réplica que recibe cada cambio en tiempo real (*streaming replication*).
`scripts/drp/promover_replica.sh` la convierte en primario y apunta servicio-memoria hacia ella. Lo medimos:
**RTO de 20 s y RPO de 0**, sin perder datos. Luego `volver_al_primario.sh` deja todo como estaba. En GCP,
Cloud SQL con alta disponibilidad hace esta conmutación automáticamente.

**17. ¿Qué es RTO y RPO?**
- **RTO:** cuánto tiempo tarda el sistema en volver a funcionar (objetivo 5 min; medido, 20 s).
- **RPO:** cuántos datos se pueden perder. Es 0 con la réplica; en el peor caso son 6 h, el intervalo entre respaldos.

**18. ¿Cómo son los respaldos?**
El contenedor `respaldo` hace `pg_dump` de la base y un `.tar.gz` de los PDF cada 6 horas, en `./respaldos`
(fuera de Docker), y conserva 7 días. `restaurar.sh` recupera un respaldo ante borrados o corrupción.

**19. ¿Qué puntos únicos de fallo quedan?**
En el entorno simulado: la máquina anfitriona, el contenedor web (el único balanceador) y Redis (una
instancia). En GCP se resuelven con GKE regional en 3 zonas, el balanceador de Google y Memorystore Standard.

**20. ¿Por qué no lo desplegaron en GCP?**
La guía permite demostrarlo "en el entorno cloud o simulado". Elegimos el simulado para que la demo no
dependa de créditos, de internet ni de costos. Igual diseñamos la arquitectura equivalente en GCP (Figura 3)
y cada componente local tiene su par en la nube, así que la migración sería directa: las mismas imágenes,
solo cambian las variables de entorno.
