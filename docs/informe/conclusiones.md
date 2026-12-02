# Conclusiones y recomendaciones

## Conclusiones

1. El diagnóstico del monolito inicial identificó seis limitaciones (punto único de fallo, escalado en bloque, SQLite local, archivos en disco, procesos síncronos y falta de observabilidad). Cada una se resolvió con una decisión concreta de la arquitectura de microservicios.
2. La contenedorización con imágenes *multi-stage*, sin privilegios y configuradas por variables de entorno produjo imágenes de 20 a 73 MB comprimidos, que se ejecutan sin cambios en Docker Compose y que están listas para Kubernetes.
3. La segmentación en redes pública, privada, de salida y de monitoreo deja la base de datos, la caché y los servicios internos inaccesibles desde fuera, replicando el diseño de subredes y firewall de una VPC.
4. El monitoreo con Prometheus, Grafana, Loki y cAdvisor ofrece métricas de CPU, memoria, almacenamiento, tráfico y logs en tiempo real, con alertas que se disparan ante fallos reales.
5. La elasticidad quedó demostrada: con 25 usuarios simultáneos (46 peticiones/s, sin errores), el autoescalador llevó el servicio de IA de 2 a 5 réplicas según la CPU y lo devolvió a 2 al terminar la carga.
6. Los patrones de resiliencia funcionan en la práctica:
   - **circuit breaker:** modo básico sin errores cuando la IA falla;
   - **cola con reintentos:** ningún recordatorio perdido con memoria caída;
   - **réplicas balanceadas:** se perdió una réplica del gateway sin interrupción;
   - **réplica de base de datos:** conmutación con RTO de 20 s y RPO de 0.

## Recomendaciones y trabajo futuro

- **Desplegar en GCP** siguiendo la arquitectura de referencia (Figura 3) para eliminar los puntos únicos de fallo que quedan en el entorno local: el anfitrión, el balanceador web y Redis.
- **Migrar la orquestación a Kubernetes** (GKE) y reemplazar el autoescalador simulado por el HPA nativo, con distribución de réplicas entre zonas.
- **Compartir el estado del circuit breaker** entre réplicas del gateway (por ejemplo, en Redis) para que todas reaccionen a la vez.
- **Copiar los respaldos fuera del equipo** de forma automática y **probar la restauración** periódicamente.
- **Activar el modo Gemini** con la clave guardada en Secret Manager y medir el costo por consulta.
