# Imagen "web": frontend compilado servido por Nginx, que además enruta /api al
# backend. Se construye desde la raíz del repositorio:
#   docker build -f deploy/web.Dockerfile -t airtracker-web .

FROM node:22-alpine AS build
WORKDIR /app
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
# Mapa base opcional (ver .env.example); se fija al compilar.
ARG VITE_TILE_URL=
ARG VITE_TILE_ATTRIBUTION=
ENV VITE_TILE_URL=$VITE_TILE_URL \
    VITE_TILE_ATTRIBUTION=$VITE_TILE_ATTRIBUTION
RUN npm run build

FROM nginx:1.28-alpine
COPY nginx/app.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html
