# Chuleta de sustentación · MD-01 (contenedores y Docker Compose)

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
accesibles desde el host ni desde internet. Solo `web` publica un puerto, y el gateway es el único puente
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
