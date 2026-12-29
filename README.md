# InstaYT

Paste an Instagram Reel URL → get a processed video with AI-generated YouTube metadata (title, description, hashtags, keywords, category) → upload directly to your YouTube channel.

Built with FastAPI + React 18 + SQLite, runs entirely on your own machine via Docker Compose.

---

## Table of Contents

1. [Prerequisites](#prerequisites)
2. [Quick Start — Windows (Docker Desktop)](#quick-start--windows-docker-desktop)
3. [Install & Run — WSL (Ubuntu on Windows)](#install--run--wsl-ubuntu-on-windows)
4. [Install & Run — Linux Server (Ubuntu 22.04+)](#install--run--linux-server-ubuntu-2204)
5. [Environment Variables](#environment-variables)
6. [Google OAuth Setup](#google-oauth-setup)
7. [Stopping & Data Management](#stopping--data-management)
8. [Upgrading](#upgrading)

---

## Prerequisites

| Requirement | Minimum version | Notes |
|---|---|---|
| Docker | 24+ | Docker Desktop (Windows/Mac) or Docker Engine (Linux/WSL) |
| Docker Compose | v2 (built into Docker) | `docker compose` (no dash) |
| Git | any | to clone the repo |
| Google Cloud project | — | for OAuth 2.0 credentials (free) |
| Gemini API key | — | [aistudio.google.com](https://aistudio.google.com) — free tier available |

---

## Quick Start — Windows (Docker Desktop)

### 1. Install Docker Desktop
Download from [docker.com/products/docker-desktop](https://www.docker.com/products/docker-desktop) and install.
Open Docker Desktop and wait for the engine to start (whale icon in system tray = green).

### 2. Clone the repo
Open PowerShell or Git Bash:
```powershell
git clone https://github.com/<your-username>/instayt.git
cd instayt
```

### 3. Configure environment
```powershell
copy .env.example .env
notepad .env
```
Fill in every variable (see [Environment Variables](#environment-variables)).

### 4. Start the app
```powershell
docker compose up
```
The first start pulls the published images from Docker Hub (a few minutes).

### 5. Open in browser
| Service | URL |
|---|---|
| Frontend | http://localhost:5173 |
| Backend API docs | http://localhost:8000/docs |

---

## Install & Run — WSL (Ubuntu on Windows)

> Use this if you prefer a Linux shell on Windows or if Docker Desktop is not available.

### 1. Install WSL 2 + Ubuntu
Open PowerShell **as Administrator**:
```powershell
wsl --install
```
Restart your machine. Ubuntu opens automatically on first launch — set a username and password.

### 2. Install Docker Engine inside WSL
```bash
# Inside Ubuntu WSL terminal
sudo apt-get update
sudo apt-get install -y ca-certificates curl gnupg

sudo install -m 0755 -d /etc/apt/keyrings
curl -fsSL https://download.docker.com/linux/ubuntu/gpg \
  | sudo gpg --dearmor -o /etc/apt/keyrings/docker.gpg

echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.gpg] \
  https://download.docker.com/linux/ubuntu $(lsb_release -cs) stable" \
  | sudo tee /etc/apt/sources.list.d/docker.list > /dev/null

sudo apt-get update
sudo apt-get install -y docker-ce docker-ce-cli containerd.io docker-compose-plugin

# Allow your user to run Docker without sudo
sudo usermod -aG docker $USER
newgrp docker

# Start the Docker daemon
sudo service docker start
```

Verify: `docker run hello-world` should print a success message.

### 3. Install Git
```bash
sudo apt-get install -y git
```

### 4. Clone the repo
```bash
git clone https://github.com/<your-username>/instayt.git
cd instayt
```

### 5. Configure environment
```bash
cp .env.example .env
nano .env        # or: vim .env
```
Fill in every variable (see [Environment Variables](#environment-variables)).

### 6. Start the app
```bash
docker compose up
```

### 7. Open in browser (from Windows)
The ports are forwarded automatically from WSL to Windows:

| Service | URL |
|---|---|
| Frontend | http://localhost:5173 |
| Backend API docs | http://localhost:8000/docs |

> **Tip:** To make Docker start automatically when WSL boots, add `sudo service docker start` to your `~/.bashrc` or use `wsl --startup`.

---

## Install & Run — Linux Server (Ubuntu 22.04+)

> For a headless VPS or home server. The app runs locally (no public exposure by default).

### 1. Install Docker Engine
```bash
sudo apt-get update
sudo apt-get install -y ca-certificates curl gnupg

sudo install -m 0755 -d /etc/apt/keyrings
curl -fsSL https://download.docker.com/linux/ubuntu/gpg \
  | sudo gpg --dearmor -o /etc/apt/keyrings/docker.gpg

echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.gpg] \
  https://download.docker.com/linux/ubuntu $(lsb_release -cs) stable" \
  | sudo tee /etc/apt/sources.list.d/docker.list > /dev/null

sudo apt-get update
sudo apt-get install -y docker-ce docker-ce-cli containerd.io docker-compose-plugin

sudo usermod -aG docker $USER
newgrp docker
```

Enable Docker to start on boot:
```bash
sudo systemctl enable docker
sudo systemctl start docker
```

### 2. Clone the repo
```bash
git clone https://github.com/<your-username>/instayt.git
cd instayt
```

### 3. Configure environment
```bash
cp .env.example .env
nano .env
```

### 4. Start the app
```bash
docker compose up -d    # -d runs in background (detached)
```

### 5. Check it's running
```bash
docker compose ps
curl http://localhost:8000/health
```

### 6. Access from your local machine (optional SSH tunnel)
If the server is remote and you want to access the UI from your laptop:
```bash
# Run this on your laptop (not the server)
ssh -L 5173:localhost:5173 -L 8000:localhost:8000 user@your-server-ip
```
Then open http://localhost:5173 in your laptop's browser.

---

## Environment Variables

Copy `.env.example` to `.env` and fill in these values:

| Variable | Description | Example |
|---|---|---|
| `DATABASE_URL` | SQLite connection string | `sqlite:////data/instayt.db` |
| `ENCRYPTION_KEY_SALT` | Random string used to derive the encryption key | `any-random-32-char-string` |
| `FRONTEND_URL` | URL the frontend is served from | `http://localhost:5173` |
| `GOOGLE_CLIENT_ID` | OAuth 2.0 client ID from Google Cloud Console | `123456789-abc.apps.googleusercontent.com` |
| `GOOGLE_CLIENT_SECRET` | OAuth 2.0 client secret | `GOCSPX-...` |
| `OAUTH_TOKEN_FILE` | Path inside the container where the OAuth token is stored | `/data/oauth_token.json` |
| `DOCKERHUB_USERNAME` | Docker Hub account the images are pulled from (Docker Compose only) | `your-dockerhub-username` |
| `GEMINI_MODEL` | *(optional)* Pin a specific Gemini model; by default the newest stable Flash model available to your key is used | `gemini-2.5-flash` |
| `IMAGE_TAG` | *(optional)* Image version to pull; defaults to `latest` | `sha-4e1b860` |

**Building from source instead of pulling:** run
`docker compose -f docker-compose.yml -f docker-compose.build.yml up --build`
(nothing is pulled; `DOCKERHUB_USERNAME` must still be set to any value, e.g. `local`).

> **Security note:** `.env` is gitignored and never committed. Real secrets live only in this file.

---

## Google OAuth Setup

InstaYT uses OAuth 2.0 to upload to YouTube on your behalf. One-time setup:

1. Go to [console.cloud.google.com](https://console.cloud.google.com)
2. Create a new project (e.g. `instayt`)
3. Enable the **YouTube Data API v3**: APIs & Services → Library → search "YouTube Data API v3" → Enable
4. Create OAuth credentials: APIs & Services → Credentials → Create Credentials → OAuth client ID
   - Application type: **Web application**
   - Authorised redirect URIs: `http://localhost:8000/api/auth/youtube/callback`
5. Copy the **Client ID** and **Client Secret** into your `.env`
6. On first use, click "Connect YouTube" in the app — a browser window opens for consent. The refresh token is encrypted and stored locally.

---

## Stopping & Data Management

| Action | Command |
|---|---|
| Stop containers (keep data) | `docker compose down` |
| View logs | `docker compose logs -f` |
| Restart | `docker compose up -d` |
| Full reset — **deletes all data** | `docker compose down -v` |

**Backup your SQLite database:**
```bash
docker run --rm -v instayt_sqlite_data:/data -v $(pwd):/backup \
  alpine tar czf /backup/instayt-backup-$(date +%Y%m%d).tar.gz /data
```

---

## Upgrading

```bash
git pull
docker compose pull
docker compose up -d
```

Alembic migrations run automatically on container start — no manual DB steps needed.
