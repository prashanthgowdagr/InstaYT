# InstaYT — Local Deployment Guide

InstaYT is a local developer tool. There is no cloud infrastructure to
provision. All deployment is handled by Docker Compose on the developer's
own machine.

## Prerequisites

| Requirement | Version | Notes |
|-------------|---------|-------|
| Docker Desktop | >= 4.x | Must be running |
| Docker Compose | >= 2.x (V2) | Bundled with Docker Desktop |
| `.env` file | — | Copied from `.env.example`, real values filled in |

## First-time setup

```sh
# 1. Clone the repository
git clone <repo-url> instayt
cd instayt

# 2. Create your local environment file
cp .env.example .env
#    Then open .env and fill in:
#      DATABASE_URL       — leave as sqlite:////data/instayt.db (overridden by compose)
#      ENCRYPTION_KEY_SALT — any random string, e.g.: openssl rand -hex 32
#      FRONTEND_URL       — http://localhost:5173
#      GOOGLE_CLIENT_ID   — from Google Cloud Console OAuth 2.0 credentials
#      GOOGLE_CLIENT_SECRET — from Google Cloud Console OAuth 2.0 credentials
#      OAUTH_TOKEN_FILE   — absolute path on your machine for the OAuth token cache

# 3. Build images and start services
docker compose up --build
```

The backend API is available at http://localhost:8000 once the health check
passes. The frontend UI is available at http://localhost:5173.

## Day-to-day usage

```sh
# Start (detached)
docker compose up -d

# Stop
docker compose down

# Rebuild after a code change
docker compose up --build

# View logs
docker compose logs -f

# View backend logs only
docker compose logs -f backend
```

## Data persistence

The SQLite database is stored in a named Docker volume `sqlite_data` (mapped to
`/data/instayt.db` inside the backend container). The volume survives
`docker compose down` and is only removed with:

```sh
docker compose down -v   # WARNING: deletes all stored data
```

## Stopping and cleaning up

```sh
# Stop containers, keep the database volume
docker compose down

# Stop containers AND delete the database volume (full reset)
docker compose down -v
```

## Why no Terraform or cloud IaC

InstaYT is intentionally a local-only tool. It stores credentials and OAuth
tokens on the developer's machine and uses the local filesystem for the SQLite
database. No cloud IaC is needed or appropriate.

If you later want to deploy InstaYT to a server, the Docker Compose file is a
good starting point. You would need to:
- Replace the SQLite volume with a networked database (PostgreSQL recommended)
- Store secrets in a secrets manager instead of a `.env` file
- Add a reverse proxy (nginx / Caddy) in front of both services
- Generate a production Vite build instead of running the dev server
