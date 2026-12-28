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
# Plain Alpine + Alpine's own nginx package (patched promptly by Alpine) rather
# than a vendor nginx image, running as an unprivileged user.
FROM alpine:3.24

RUN apk add --no-cache nginx \
    && apk upgrade --no-cache \
    && adduser -D -H -u 10001 -s /sbin/nologin app

COPY nginx.conf /etc/nginx/nginx.conf
COPY --from=build /app/dist /usr/share/nginx/html

USER 10001

# Non-root cannot bind ports below 1024, so nginx listens on 8080.
EXPOSE 8080

CMD ["nginx", "-g", "daemon off;"]
