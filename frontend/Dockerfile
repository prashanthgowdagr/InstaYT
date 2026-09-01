# InstaYT frontend Dockerfile
#
# Build context: frontend/ (set in docker-compose.yml)
# Two-stage build: Node builder + nginx server.

# ── Stage 1: build the Vite SPA ───────────────────────────────────────────────
FROM node:20-alpine AS builder

WORKDIR /app

# Install dependencies first (layer-cached when package.json hasn't changed).
COPY package.json package-lock.json* ./
RUN npm ci --silent

# Copy source and build.
COPY . .
RUN npm run build

# ── Stage 2: serve with nginx ─────────────────────────────────────────────────
FROM nginx:alpine

# Copy compiled SPA assets.
COPY --from=builder /app/dist /usr/share/nginx/html

# nginx config — route all requests to index.html for SPA client-side routing.
RUN printf 'server {\n\
  listen 5173;\n\
  server_name localhost;\n\
  root /usr/share/nginx/html;\n\
  index index.html;\n\
  location / {\n\
    try_files $uri $uri/ /index.html;\n\
  }\n\
}\n' > /etc/nginx/conf.d/default.conf

EXPOSE 5173
CMD ["nginx", "-g", "daemon off;"]
