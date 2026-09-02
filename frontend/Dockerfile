# InstaYT frontend Dockerfile — Vite dev server
#
# Build context: frontend/ (set in docker-compose.yml)
# This image runs the Vite development server, which is appropriate for a
# local developer tool.  The source is baked into the image at build time;
# the dev server starts on container launch.
#
# Hot-reload: if you want live file watching, mount the src directory:
#   volumes:
#     - ./frontend/src:/app/src

FROM node:20-alpine

WORKDIR /app

# Install dependencies first (layer-cached when package.json hasn't changed).
COPY package.json package-lock.json* ./
RUN npm ci --silent

# Copy source.
COPY . .

EXPOSE 5173

# Vite is already configured with host: "0.0.0.0" in vite.config.ts,
# so the dev server binds to all interfaces inside the container.
CMD ["npm", "run", "dev"]
