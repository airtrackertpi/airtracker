# Etapa de desarrollo: servidor de Vite con recarga en caliente.
FROM node:22-alpine AS dev
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
EXPOSE 5173
CMD ["npm", "run", "dev", "--", "--host", "0.0.0.0", "--port", "5173"]

# Etapa de compilación para producción: genera /app/dist (ver nginx/production.conf).
FROM dev AS build
RUN npm run build
