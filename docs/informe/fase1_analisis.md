# Fase 1 · Análisis del sistema base y de los requerimientos cloud

*Borrador para el informe final — Criterio 1.*

## 1. Descripción del sistema base

### 1.1 Objetivo y necesidad

Los estudiantes de la UTP llevan entre cinco y siete cursos por ciclo. La información clave de cada
curso (unidades, fechas de evaluación, pesos de las notas, bibliografía) está dispersa en sílabos en
PDF que pocas veces se consultan, y es frecuente olvidar fechas de entrega. **Jarvis UTP** es un
asistente académico que responde preguntas en lenguaje natural a partir de esos sílabos, conserva el
historial de conversación de cada estudiante y le recuerda las entregas próximas.

### 1.2 Componentes funcionales

| Componente | Función |
|---|---|
| Chat | Recibe la pregunta y devuelve una respuesta basada en los sílabos |
| Búsqueda en sílabos | Localiza los fragmentos de texto más relevantes para la pregunta |
| Motor de IA | Redacta la respuesta (modelo Gemini o un modo simulado sin conexión) |
| Historial | Guarda las preguntas y respuestas de cada estudiante |
| Gestión de documentos | Recibe los PDF, extrae el texto y lo divide en fragmentos |
| Recordatorios | Registra entregas y avisa de las que vencen en menos de 24 h |
| Interfaz web | Página del chat, subida de sílabos y lista de recordatorios |

### 1.3 Arquitectura inicial: monolito (v0)

La primera versión (`00-monolito/app.py`) es una aplicación **monolítica**: un único proceso FastAPI
contiene la interfaz, la lógica del chat, la "IA" simulada, la búsqueda por palabras, el historial y los
recordatorios. Los datos se guardan en un archivo **SQLite** (`jarvis.db`) y los PDF en la carpeta
local `uploads/`, ambos en el disco de la misma máquina.

[EVIDENCIA: captura del monolito ejecutándose con `uvicorn app:app --reload` y su página en el navegador]

El diagnóstico de esta arquitectura identifica seis limitaciones (detalladas en `00-monolito/README.md`):

| # | Limitación | Consecuencia | Respuesta en la arquitectura cloud |
|---|---|---|---|
| 1 | Punto único de fallo | Si cae el proceso, cae todo | Microservicios con varias réplicas en GKE |
| 2 | No escala por partes | Una IA lenta bloquea historial y recordatorios | Servicio de IA independiente, escalado con HPA |
| 3 | SQLite local | No admite varias instancias escribiendo; vive en un solo disco | PostgreSQL gestionado (Cloud SQL) |
| 4 | Archivos en disco local | Se pierden con la máquina; otras instancias no los ven | Cloud Storage |
| 5 | Recordatorios síncronos | El usuario espera unos 2 s por cada uno | Cola en Redis + worker en segundo plano |
| 6 | Sin observabilidad | Ningún orquestador sabe si está sano | `/health`, `/ready`, `/metrics` y logs JSON |

En la medición realizada, crear un recordatorio en el monolito tardó **2,2 s**, mientras que en la
arquitectura de microservicios el gateway responde `202 Accepted` en milisegundos.

### 1.4 Arquitectura objetivo

El sistema se divide en cinco servicios contenedorizados (web, api-gateway, servicio-ia,
servicio-memoria y worker-recordatorios) más PostgreSQL y Redis. La descripción completa está en el
`README.md` del repositorio.

[EVIDENCIA: diagrama de arquitectura (se elabora en MD-05)]

## 2. Análisis de requerimientos cloud

### 2.1 Supuestos

| Supuesto | Valor |
|---|---|
| Estudiantes registrados | 500 |
| Activos en la hora pico | 20 % → **100 usuarios concurrentes** |
| Preguntas por usuario activo y hora | 5 |
| Factor de pico antes de exámenes | 3× |
| Tamaño de cada sílabo | ~2 MB |
| Número de sílabos | 100 |
| Horas de uso intenso al día (supuesto adicional) | 4 |

### 2.2 Cálculos

**Peticiones de chat**

- Normal: 100 usuarios × 5 preguntas/h = 500 preguntas/h = 500 / 3600 ≈ **0,14 preguntas/s**.
- Pico de exámenes: 0,14 × 3 ≈ **0,42 preguntas/s** (1 500 preguntas/h, 300 usuarios activos).
- Cada pregunta genera en el interior unas 5 llamadas (historial, búsqueda, IA y dos inserciones):
  en pico, unas **2,1 peticiones/s internas**, casi todas hacia `servicio-memoria`.

**Consulta de estado de la interfaz** (supuesto de diseño: cada pestaña abierta consulta `/api/estado` cada 5 s)

- Normal: 100 pestañas × (1 / 5 s) = **20 peticiones/s**; pico: 300 × 0,2 = **60 peticiones/s**.
- Es el tráfico más numeroso, pero cada petición es muy ligera (no consulta la base de datos).

**CPU del servicio de IA en modo mock** (150 ms de CPU por respuesta)

- Pico: 0,42 respuestas/s × 0,15 s ≈ **0,06 vCPU** de media. Con Gemini, el tiempo es de espera de red
  (1–3 s por respuesta) y no de CPU. Las ráfagas (varias preguntas en el mismo segundo) son las que
  justifican el HPA y se ensayan en MD-04 con pruebas de carga.

**Almacenamiento**

- PDF: 100 sílabos × 2 MB = **200 MB** en Cloud Storage.
- Fragmentos: un sílabo de 2 MB contiene ~30 páginas × 3 000 caracteres ≈ 90 000 caracteres →
  90 000 / 700 (paso de fragmentación) ≈ 130 fragmentos × ~2 KB (texto + `tsvector` + índice) ≈ 260 KB.
  Para 100 sílabos: **≈ 26 MB**.
- Mensajes: 100 usuarios × 5 preguntas × 4 h × 30 días = 60 000 preguntas/mes → 120 000 filas
  (pregunta + respuesta) × ~1 KB ≈ **120 MB/mes** (≈ 1,4 GB/año).
- Recordatorios: despreciable (< 1 MB/año).
- Total el primer año: **< 2 GB** en PostgreSQL y 200 MB en Cloud Storage.

**Tráfico de red (salida hacia los usuarios)**

- Chat: 60 000 preguntas/mes × ~3 KB (petición + respuesta) ≈ 180 MB/mes.
- Estado: 100 usuarios × 4 h × 720 consultas/h × 30 días × ~0,3 KB ≈ **2,6 GB/mes**.
- Interfaz estática: 500 estudiantes × 20 visitas/mes × ~30 KB ≈ 300 MB/mes.
- Subidas de sílabos (entrada): 200 MB por ciclo.
- Total estimado: **≈ 3 GB/mes**, muy por debajo de cualquier umbral de costo relevante.

### 2.3 Requerimientos por servicio

Los valores de CPU y memoria son los límites ya configurados en `docker-compose.yml`, y servirán de
base para los `resources` de Kubernetes en MD-02. Con esta carga, el dimensionamiento lo dicta la
**disponibilidad** (al menos 2 réplicas por servicio) más que el volumen de tráfico.

| Servicio | vCPU (límite) | RAM (límite) | Almacenamiento | Tráfico estimado en pico | Réplicas en GKE |
|---|---|---|---|---|---|
| web (Nginx) | 0,25 | 64 MB | — | ~60 req/s (estáticos + proxy) | 2 |
| api-gateway | 0,5 | 256 MB | — | ~60 req/s (estado) + 0,42 chats/s | 2–4 (HPA) |
| servicio-ia | 1,0 | 256 MB | — | 0,42 req/s, ráfagas de CPU | 2–6 (HPA) |
| servicio-memoria | 0,5 | 384 MB | 200 MB de PDF (Cloud Storage) | ~2,1 req/s | 2–3 |
| worker-recordatorios | 0,25 | 128 MB | — | < 1 mensaje/s | 1–2 |
| PostgreSQL (Cloud SQL) | 1 vCPU | 512 MB–3,75 GB | < 2 GB el primer año (disco de 10 GB) | ~2 consultas/s | Instancia HA (2 zonas) |
| Redis (Memorystore) | gestionado | 128 MB (mín. 1 GB en Memorystore Basic) | Caché + cola, < 50 MB | ~1 op/s | Basic o Standard |

[EVIDENCIA: captura de `docker stats` con el consumo real de cada contenedor en reposo y con carga]

## 3. Estrategia de virtualización y despliegue

Se elige un modelo **híbrido**:

- **Contenedores en GKE (Google Kubernetes Engine)**, un modelo *CaaS* cercano a IaaS: el equipo
  controla la orquestación, la red (VPC, subredes, políticas), el número de réplicas, las sondas de salud
  y el escalado automático (HPA). Es exactamente lo que el curso pide demostrar.
- **Servicios PaaS gestionados** para lo que no aporta valor operar a mano: **Cloud SQL** (PostgreSQL),
  **Memorystore** (Redis), **Cloud Storage** (archivos) y la **API de Gemini**. Google se encarga de
  copias de seguridad, parches, réplicas y alta disponibilidad.

| Criterio | IaaS (Compute Engine) | PaaS (Cloud Run / App Engine) | **Híbrido: GKE + PaaS (elegido)** |
|---|---|---|---|
| Control | Total (SO, red, software), pero todo manual | Bajo: la plataforma decide red y escalado | Alto en orquestación y red; la BD la gestiona Google |
| Escalado | Grupos de instancias; lento (minutos por VM) | Automático e inmediato, hasta cero | HPA por pod (segundos) + autoescalado de nodos |
| Costo | Se paga la VM aunque esté ociosa | Muy bajo con poco tráfico (pago por uso) | Moderado: clúster pequeño + servicios gestionados; controlable con nodos pequeños y apagado fuera de la demo |
| Operación | Alta: parches, instalación de Docker, BD propia | Mínima | Media: manifiestos de Kubernetes; BD y caché sin administración |
| Adecuación al curso | Muestra virtualización, pero no orquestación | Oculta los conceptos que se evalúan (red, réplicas, sondas, HPA) | **Muestra contenedores, Kubernetes, VPC, HPA y resiliencia**, con almacenamiento gestionado y durable |

Conclusión: el modelo híbrido equilibra control y esfuerzo de operación. Los servicios propios, sin
estado, corren en GKE; los datos, que necesitan durabilidad y alta disponibilidad, se delegan a PaaS.

## 4. Estrategia de almacenamiento

| Datos | Servicio elegido | Justificación |
|---|---|---|
| Historial, documentos, fragmentos, recordatorios | **Cloud SQL (PostgreSQL 16)** | Datos relacionales: un documento tiene muchos fragmentos (clave foránea), los recordatorios se consultan por rango de fechas (`fecha_entrega <= ahora + 24 h`), y PostgreSQL trae **búsqueda de texto completo en español** (`tsvector`, `ts_rank`, índice GIN) sin añadir otro motor. Ofrece alta disponibilidad regional y copias de seguridad automáticas. |
| PDF de los sílabos | **Cloud Storage** | Objetos binarios: durabilidad de once nueves, réplicas gestionadas por Google, bajo costo por GB y acceso desde cualquier pod. Los pods quedan sin estado. |
| Caché de respuestas y cola de recordatorios | **Memorystore (Redis)** | Lectura/escritura en memoria en menos de 1 ms, expiración automática (TTL) para la caché y listas (`LPUSH`/`BRPOP`) como cola sencilla. Evita repetir llamadas costosas a la IA. |

### Alternativas descartadas

| Alternativa | Por qué no | ¿Cuándo tendría sentido? |
|---|---|---|
| **Cloud Spanner** | Diseñado para escala global y miles de nodos; su instancia mínima cuesta mucho más que Cloud SQL para un volumen de < 2 GB y ~2 consultas/s. Sobredimensionado. | Si la plataforma se ofreciera a muchas universidades en varias regiones con escritura global. |
| **Firestore / Datastore** | Base NoSQL documental: no tiene *joins* (documento → fragmentos), sus consultas por rango son limitadas y no tiene búsqueda de texto completo (habría que añadir otro servicio). | **Alternativa futura para el historial de mensajes** si creciera masivamente: son datos por usuario, sin relaciones, y Firestore escala sin administración. |
| Disco persistente en el pod | Ata los datos a una zona y a un pod; rompe el principio de servicio sin estado. | Solo para desarrollo local (volúmenes de Docker Compose). |

[EVIDENCIA: captura de las tablas en PostgreSQL (`\dt`) y del índice GIN `ix_fragmentos_busqueda`]
