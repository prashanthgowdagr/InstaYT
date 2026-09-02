# InstaYT — Local Deployment Runbook

InstaYT is a personal local tool. It runs entirely on your machine via Docker
Compose. There is no cloud deployment.

---

## 1. Prerequisites

| Requirement | Version | Notes |
|-------------|---------|-------|
| Docker Desktop | >= 4.x | Must be running before any `docker compose` command |
| Git | any | For cloning and pulling updates |

---

## 2. Clone the Repository

```sh
git clone <repo-url> instayt
cd instayt
```

---

## 3. Configure the Environment

```sh
cp .env.example .env
```

Open `.env` and fill in the following variables:

| Variable | Example Value | Description |
|---|---|---|
| `DATABASE_URL` | `sqlite:////data/instayt.db` | SQLite connection string. The compose file overrides this to the named volume path — leave as-is. |
| `ENCRYPTION_KEY_SALT` | *(random string)* | Random salt used for the machine-derived encryption key. Generate with: `openssl rand -hex 32` |
| `FRONTEND_URL` | `http://localhost:5173` | Origin URL of the frontend, used for CORS and OAuth redirect. |
| `GOOGLE_CLIENT_ID` | *(from Google Cloud Console)* | OAuth 2.0 Client ID for YouTube API access. |
| `GOOGLE_CLIENT_SECRET` | *(from Google Cloud Console)* | OAuth 2.0 Client Secret for YouTube API access. |
| `OAUTH_TOKEN_FILE` | `/data/oauth_token.json` | Path inside the container where the OAuth token cache is stored. The `/data` path is inside the `sqlite_data` volume. |

> To obtain `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET`: go to
> [Google Cloud Console](https://console.cloud.google.com/) > APIs & Services >
> Credentials > Create Credentials > OAuth 2.0 Client ID (type: Desktop app or
> Web application with `http://localhost:8000` as an authorized redirect URI).

---

## 4. Build and Start

```sh
docker compose up --build
```

The first build downloads base images and installs all dependencies (including
FFmpeg). Subsequent starts without `--build` are faster.

To run detached (background):

```sh
docker compose up --build -d
```

---

## 5. Access the Application

| Service | URL |
|---|---|
| Frontend UI | http://localhost:5173 |
| Backend API docs (Swagger) | http://localhost:8000/docs |
| Backend health check | http://localhost:8000/health |

The frontend will not start until the backend health check passes (configured
via `depends_on: condition: service_healthy` in `docker-compose.yml`).

---

## 6. Stopping

```sh
# Stop containers, keep all data
docker compose down
```

---

## 7. Data Persistence

The SQLite database is stored in a Docker named volume called `sqlite_data`,
mounted at `/data/instayt.db` inside the backend container. This volume
survives `docker compose down`.

### Backup the database

```sh
# Copy the database file out of the volume to your current directory
docker run --rm \
  -v instayt_sqlite_data:/data \
  -v "$(pwd)":/backup \
  alpine \
  cp /data/instayt.db /backup/instayt-backup-$(date +%Y%m%d).db
```

> Note: the volume name is prefixed with the Compose project name (the
> directory name). If you cloned into a directory named `instayt`, the volume
> is `instayt_sqlite_data`. Adjust accordingly.

### Restore from backup

```sh
docker run --rm \
  -v instayt_sqlite_data:/data \
  -v "$(pwd)":/backup \
  alpine \
  cp /backup/instayt-backup-YYYYMMDD.db /data/instayt.db
```

---

## 8. Full Reset (Delete All Data)

```sh
docker compose down -v
```

The `-v` flag removes the `sqlite_data` named volume. All stored data
(database, OAuth token cache) is permanently deleted.

---

## 9. Upgrading

```sh
git pull
docker compose up --build -d
```

Alembic migrations run automatically at container startup (before uvicorn
starts), so schema changes are applied on the next boot.

---

## 10. Troubleshooting

### Frontend shows "connection refused" or blank screen
- Wait 15–20 seconds after starting — the frontend waits for the backend
  health check, which has a 15 s start period.
- Run `docker compose logs backend` to check for startup errors.

### Backend fails to start with `ERR_CDR_78_EX_CONFIG`
- A required environment variable is missing from `.env`.
- The error message names every missing variable.
- Ensure all variables in Section 3 are set in `.env`.

### Port already in use
- Another process is using port 8000 or 5173.
- Run `docker compose down` and check for other running containers with
  `docker ps`.

### Alembic migration error on startup
- Run `docker compose logs backend` to read the migration error.
- If the database is corrupt or incompatible, do a full reset (Section 8)
  after backing up if needed.
