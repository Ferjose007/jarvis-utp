# =====================================================================
# Dockerfile del frontend web: Nginx sirviendo archivos estáticos.
# No hace falta multi-stage: no hay nada que compilar (HTML + CSS + JS puro).
# =====================================================================

# Imagen oficial de Nginx sobre Alpine Linux (muy pequeña, ~50 MB).
FROM nginx:1.27-alpine

# Reemplazamos la configuración por defecto por la nuestra (estáticos + proxy /api/).
COPY nginx.conf /etc/nginx/conf.d/default.conf

# Copiamos la interfaz del chat a la carpeta que Nginx sirve.
COPY public/ /usr/share/nginx/html/

# Puerto en el que escucha Nginx según nginx.conf.
EXPOSE 8080

# Docker comprueba que Nginx responde. wget ya viene incluido en Alpine (BusyBox).
HEALTHCHECK --interval=15s --timeout=3s --start-period=5s --retries=3 \
  CMD wget -q -O /dev/null http://127.0.0.1:8080/nginx-health || exit 1

# No definimos CMD: la imagen base ya arranca "nginx -g 'daemon off;'" en primer plano.
