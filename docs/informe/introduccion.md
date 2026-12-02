# Introducción

El presente informe documenta el proyecto final del curso **Servicios Cloud**: el diseño, la
contenedorización y el despliegue en **Google Cloud Platform (GCP)** de una arquitectura altamente
disponible, resiliente y escalable, construida a partir de un sistema propio llamado **Jarvis UTP**.

Jarvis UTP es un asistente académico para estudiantes. Responde preguntas sobre los cursos a partir de
los sílabos en PDF, guarda el historial de conversación de cada estudiante y gestiona recordatorios de
entregas. El sistema parte de una versión monolítica (v0) que se analiza para identificar sus
limitaciones, y evoluciona hacia una arquitectura de microservicios en contenedores, orquestada con
Kubernetes y apoyada en servicios gestionados de GCP.

## Objetivo general

Diseñar, contenedorizar y desplegar en Google Cloud una arquitectura de microservicios altamente
disponible, resiliente y escalable para el asistente académico Jarvis UTP.

## Objetivos específicos

- Diagnosticar la arquitectura monolítica inicial y estimar los requerimientos de cómputo, almacenamiento y red.
- Justificar la estrategia de virtualización (modelo híbrido GKE + PaaS) y de almacenamiento.
- Dividir el sistema en microservicios sin estado, con configuración por variables de entorno y verificación de salud.
- Contenedorizar cada servicio con imágenes optimizadas y orquestarlos localmente con Docker Compose.
- Desplegar la solución en Kubernetes (Minikube y GKE) con redes segmentadas y servicios gestionados.
- Implementar monitoreo, escalado automático y patrones de resiliencia, y definir un plan de recuperación ante desastres.

## Alcance y organización del informe

| Capítulo | Fase de la guía | Contenido |
|---|---|---|
| 2 | Fase 1 | Análisis del sistema base, requerimientos cloud, estrategia de virtualización y almacenamiento |
| 3 | Fase 2 | Microservicios, contenedorización (Dockerfiles) y orquestación con Docker Compose |
| 4 | Fase 2 | Topología de red y seguridad, monitoreo y métricas, escalabilidad y elasticidad |
| 5 | Fase 3 | Patrones de diseño, tolerancia a fallos, DRP, diagramas y guion de la demostración |
| 6 | — | Conclusiones y recomendaciones |

De acuerdo con la guía del proyecto, la solución se despliega y demuestra en un **entorno cloud simulado**:
Docker Compose en un solo anfitrión, con redes que imitan subredes, réplicas balanceadas, monitoreo,
autoescalado y réplica de base de datos. Para cada componente se indica su equivalente en Google Cloud, y el
capítulo 5 incluye la arquitectura de referencia en GCP.

El código fuente, los Dockerfiles, la configuración de orquestación y monitoreo y los scripts de prueba y de
recuperación se encuentran en el repositorio del proyecto (`jarvis-utp/`).
