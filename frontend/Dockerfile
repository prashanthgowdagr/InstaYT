# InstaYT frontend — multi-stage production image
#
# Build context: frontend/ (set in docker-compose.yml)
#
# Stage 1 compiles the React app with Node. Stage 2 serves only the static
# build output from a minimal, non-root nginx. No node_modules, npm or dev tools
# ship in the final image, which keeps its attack surface (and Trivy findings)
# small. For live-reload development use `npm run dev` on the host instead.

# ── Stage 1: build ────────────────────────────────────────────────────────────
FROM node:22-alpine AS build

WORKDIR /app

# Install dependencies first (layer-cached when package files haven't changed).
COPY package.json package-lock.json ./
RUN npm ci

COPY . .
RUN npm run build

# ── Stage 2: serve ────────────────────────────────────────────────────────────
FROM nginxinc/nginx-unprivileged:stable-alpine

# Pull in OS security fixes released after the base image was built.
USER root
RUN apk upgrade --no-cache
USER nginx

COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html

# nginx-unprivileged listens on 8080 (non-root cannot bind ports below 1024).
EXPOSE 8080
