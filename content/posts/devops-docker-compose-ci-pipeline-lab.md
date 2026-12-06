---
title: "DevOps Lab: Building Multi-Container Application with Docker Compose and CI Pipeline using GitHub Actions"
date: "2026-12-06"
draft: false
tags: ["DevOps", "Beginner", "Hands-On Lab"]
categories: ["DevOps"]
---

## 1. Lab Objective & Free Open-Source Prerequisites

### 1.1 Lab Objective
In this hands‑on lab you will:

1. **Design and deploy** a multi‑container web application (frontend, backend API, and a PostgreSQL database) using **Docker Compose** on a Linux host.
2. **Implement** a **GitHub Actions** CI pipeline that automatically builds, tests, and pushes Docker images to **GitHub Container Registry (GHCR)** on every push to the `main` branch.
3. **Validate** the end‑to‑end flow from source code commit → image build → container orchestration → health‑check.
4. **Apply** production‑grade hardening techniques (least‑privilege containers, secrets management, network segmentation, and image scanning).

By the end of the lab you will have a reproducible, version‑controlled, and CI‑enabled multi‑container stack ready for further scaling (Kubernetes, ECS, etc.).

### 1.2 Free Open‑Source Prerequisites
| Component | Minimum Version | Installation Source | Why it’s needed |
|-----------|----------------|---------------------|-----------------|
| **Ubuntu Server 22.04 LTS** (or any modern Debian‑based distro) | 22.04 | <https://ubuntu.com/download/server> | Host OS for Docker Engine and Git. |
| **Docker Engine** | 24.0+ | `apt-get install docker.io` or Docker CE repo | Runtime for containers. |
| **Docker Compose (v2 plugin)** | 2.20+ | `apt-get install docker-compose-plugin` | Declarative multi‑container orchestration. |
| **Git** | 2.34+ | `apt-get install git` | Source control and GitHub interaction. |
| **GitHub Account** | — | <https://github.com> | Remote repository and Actions runner. |
| **GHCR (GitHub Container Registry)** | — | Built‑in to GitHub | Secure private image storage. |
| **Node.js (LTS)** | 20.x | `apt-get install nodejs npm` | Required for the sample React frontend. |
| **Python 3.11** | 3.11 | `apt-get install python3 python3-pip` | Required for the Flask backend API. |
| **Trivy** (optional but recommended) | 0.49+ | `apt-get install trivy` | Container image vulnerability scanning. |
| **cURL / HTTPie** | — | `apt-get install curl httpie` | API testing and health‑check. |

> **Note:** All tools listed above are free, open‑source, and available from official Linux repositories or community package managers. The lab can be executed on a single‑core VM (2 GB RAM, 20 GB disk) for learning purposes, but a production‑grade deployment would typically require at least 4 CPU, 8 GB RAM, and a dedicated CI runner.

---

## 2. Enterprise Architecture Topology

The following diagram illustrates the logical flow of the lab environment. It shows the **developer workstation**, **GitHub repository**, **GitHub Actions runner**, **Docker host**, and the **container network** that isolates the three services.

```mermaid
graph LR
    dev["Developer Workstation (VS Code)"] --> repo["GitHub Repo (gitops)"]
    repo --> gha["GitHub Actions Runner"]
    gha --> ghcr["GitHub Container Registry (GHCR)"]
    ghcr --> host["Docker Host (Ubuntu 22.04)"]
    host --> net["Docker Bridge Network (app_net)"]
    net --> fe["Frontend (React)"]
    net --> be["Backend API (Flask)"]
    net --> db["PostgreSQL (15)"]
    fe --> be["API Calls (HTTP)"]
    be --> db["SQL Queries (TCP)"]
    style dev fill:#f9f,stroke:#333,stroke-width:2px
    style repo fill:#bbf,stroke:#333,stroke-width:2px
    style gha fill:#bfb,stroke:#333,stroke-width:2px
    style ghcr fill:#ff9,stroke:#333,stroke-width:2px
    style host fill:#9ff,stroke:#333,stroke-width:2px
    style net fill:#eee,stroke:#333,stroke-dasharray: 5 5
    style fe fill:#cfc,stroke:#333,stroke-width:2px
    style be fill:#c9f,stroke:#333,stroke-width:2px
    style db fill:#fcc,stroke:#333,stroke-width:2px
```

*Key points*:

- **Docker Bridge Network (`app_net`)** isolates containers; only the frontend is exposed on host port `8080`.
- **GitHub Actions** builds images, pushes them to **GHCR**, and tags them with the commit SHA for traceability.
- **Secrets** (DB password, GHCR token) are stored in GitHub **Encrypted Secrets** and injected at runtime.

---

## 3. Addressing & Resource Inventory Table

| Resource | IP / Hostname | Port(s) | Protocol | Purpose |
|----------|---------------|---------|----------|---------|
| Docker Host | `10.0.0.10` (or `localhost` for local VM) | 22 (SSH), 8080 (HTTP) | TCP | Runs Docker Engine and Compose stack |
| Docker Bridge (`app_net`) | Internal Docker subnet (e.g., `172.20.0.0/16`) | 3000 (Flask), 5432 (Postgres) | TCP | Inter‑container communication |
| Frontend Container | `172.20.0.2` | 80 | TCP | Serves React SPA, proxies API to backend |
| Backend Container | `172.20.0.3` | 3000 | TCP | Flask REST API |
| PostgreSQL Container | `172.20.0.4` | 5432 | TCP | Persistent data store |
| GitHub Actions Runner | `github.com` (cloud) | 443 | TCP | Executes CI jobs |
| GHCR | `ghcr.io` | 443 | TCP | Stores Docker images |

> **Tip:** When you run `docker network inspect app_net` you will see the exact subnet allocation. Use that information for any firewall rules you may need to add later (e.g., `ufw allow from 172.20.0.0/16 to any port 5432`).

---

## 4. Step‑By‑Step Configuration

> **All commands are copy‑paste ready.** Inline comments (`#`) explain each step. Execute them on the **Docker Host** (or inside a VM) as a user with `sudo` privileges.

### 4.1 System Preparation

```bash
# Update OS and install prerequisites
sudo apt-get update && sudo apt-get upgrade -y
sudo apt-get install -y \
    docker.io \
    docker-compose-plugin \
    git \
    curl \
    httpie \
    nodejs npm \
    python3 python3-pip \
    gnupg2 \
    ca-certificates \
    lsb-release \
    software-properties-common

# Enable Docker daemon and add current user to docker group
sudo systemctl enable --now docker
sudo usermod -aG docker $USER
newgrp docker   # refresh group membership without logout

# Verify Docker installation
docker version
docker compose version
```

**Expected output (excerpt):**

```
Client: Docker Engine - Community
 Cloud integration: v1.0.0
 Version:           24.0.5
...
Server: Docker Engine - Community
 Engine:
  Version:          24.0.5
  ...
```

### 4.2 Create Project Directory Structure

```bash
# Create a dedicated folder for the lab
mkdir -p ~/devops-lab/multi-app && cd ~/devops-lab/multi-app

# Initialize a Git repository (will be pushed later)
git init
```

#### 4.2.1 Frontend (React)

```bash
# Scaffold a minimal React app using Vite (fast dev server)
npm create vite@latest frontend -- --template react
cd frontend
npm install
# Add a simple proxy to the backend (vite.config.js)
cat <<'EOF' > vite.config.js
import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      '/api': {
        target: 'http://backend:3000',
        changeOrigin: true,
        secure: false,
      },
    },
  },
});
EOF

# Build the static assets for production
npm run build
cd ..
```

#### 4.2.2 Backend (Flask)

```bash
mkdir backend && cd backend
python3 -m venv venv
source venv/bin/activate
pip install Flask psycopg2-binary gunicorn

# Minimal Flask API (app.py)
cat <<'EOF' > app.py
from flask import Flask, jsonify, request
import os
import psycopg2
import logging

app = Flask(__name__)

# Configure logging for production visibility
logging.basicConfig(level=logging.INFO)

def get_db_connection():
    conn = psycopg2.connect(
        host=os.getenv('POSTGRES_HOST', 'db'),
        database=os.getenv('POSTGRES_DB', 'appdb'),
        user=os.getenv('POSTGRES_USER', 'appuser'),
        password=os.getenv('POSTGRES_PASSWORD')
    )
    return conn

@app.route('/api/health')
def health():
    return jsonify(status='ok'), 200

@app.route('/api/items')
def list_items():
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute('SELECT id, name FROM items;')
    rows = cur.fetchall()
    cur.close()
    conn.close()
    return jsonify([{'id': r[0], 'name': r[1]} for r in rows])

@app.route('/api/items', methods=['POST'])
def create_item():
    data = request.get_json()
    name = data.get('name')
    if not name:
        return jsonify(error='name required'), 400
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute('INSERT INTO items (name) VALUES (%s) RETURNING id;', (name,))
    new_id = cur.fetchone()[0]
    conn.commit()
    cur.close()
    conn.close()
    return jsonify(id=new_id, name=name), 201

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=3000)
EOF

# Create a requirements.txt for Docker build
pip freeze > requirements.txt
deactivate
cd ..
```

#### 4.2.3 Database (PostgreSQL)

No source files needed; we will use the official PostgreSQL image with environment variables.

### 4.3 Dockerfile Definitions

#### 4.3.1 Frontend Dockerfile (`frontend/Dockerfile`)

```bash
cat <<'EOF' > frontend/Dockerfile
# Build stage
FROM node:20-alpine AS builder
WORKDIR /app
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ .
RUN npm run build

# Production stage – use a lightweight web server
FROM nginx:alpine
COPY --from=builder /app/dist /usr/share/nginx/html
# Optional: custom nginx config to serve SPA routes
COPY nginx.conf /etc/nginx/conf.d/default.conf
EXPOSE 80
CMD ["nginx", "-g", "daemon off;"]
EOF

# Minimal nginx.conf to support SPA routing
cat <<'EOF' > nginx.conf
server {
    listen 80;
    root /usr/share/nginx/html;
    index index.html;

    location / {
        try_files $uri $uri/ /index.html;
    }

    # Proxy API calls to backend container
    location /api/ {
        proxy_pass http://backend:3000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
    }
}
EOF
```

#### 4.3.2 Backend Dockerfile (`backend/Dockerfile`)

```bash
cat <<'EOF' > backend/Dockerfile
FROM python:3.11-slim

# Create non‑root user for least‑privilege execution
RUN groupadd -r appgroup && useradd -r -g appgroup appuser

WORKDIR /app
COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY backend/app.py .

# Switch to non‑root user
USER appuser

EXPOSE 3000
CMD ["gunicorn", "-w", "4", "-b", "0.0.0.0:3000", "app:app"]
EOF
```

### 4.4 Docker Compose Manifest (`docker-compose.yml`)

```bash
cat <<'EOF' > docker-compose.yml
name: multi-app
services:
  frontend:
    build:
      context: .
      dockerfile: frontend/Dockerfile
    image: ghcr.io/${{ github.repository_owner }}/frontend:${{ github.sha }}
    ports:
      - "8080:80"
    depends_on:
      - backend
    networks:
      - app_net
    restart: unless-stopped
    # Security: read‑only root filesystem, drop all caps
    read_only: true
    cap_drop:
      - ALL

  backend:
    build:
      context: .
      dockerfile: backend/Dockerfile
    image: ghcr.io/${{ github.repository_owner }}/backend:${{ github.sha }}
    environment:
      POSTGRES_HOST: db
      POSTGRES_DB: appdb
      POSTGRES_USER: appuser
      POSTGRES_PASSWORD: ${POSTGRES_PASSWORD}   # injected via GitHub secret
    depends_on:
      - db
    networks:
      - app_net
    restart: unless-stopped
    # Security: run as non‑root (already defined in Dockerfile)
    read_only: true
    cap_drop:
      - ALL

  db:
    image: postgres:15-alpine
    environment:
      POSTGRES_DB: appdb
      POSTGRES_USER: appuser
      POSTGRES_PASSWORD: ${POSTGRES_PASSWORD}
    volumes:
      - db_data:/var/lib/postgresql/data
    networks:
      - app_net
    restart: unless-stopped
    # Security: restrict to internal network only
    expose:
      - "5432"

networks:
  app_net:
    driver: bridge

volumes:
  db_data:
    driver: local
EOF
```

> **Explanation of security flags**  
> - `read_only: true` forces the container’s root filesystem to be immutable, preventing accidental writes.  
> - `cap_drop: [ALL]` removes all Linux capabilities, limiting what the process can do.  
> - The backend runs as `appuser` (non‑root) defined in its Dockerfile.  
> - The database only exposes port `5432` **inside** the Docker network; it is not published to the host.

### 4.5 Initialize Database Schema

Create a one‑off script that runs inside the `db` container after it starts.

```bash
cat <<'EOF' > init-db.sql
CREATE TABLE IF NOT EXISTS items (
    id SERIAL PRIMARY KEY,
    name TEXT NOT NULL
);
EOF

# Add a Docker Compose override to copy the script and execute it on startup
cat <<'EOF' >> docker-compose.yml

  db:
    # (existing definition)
    volumes:
      - db_data:/var/lib/postgresql/data
      - ./init-db.sql:/docker-entrypoint-initdb.d/init-db.sql:ro
EOF
```

Docker’s official PostgreSQL image automatically runs any `*.sql` files placed in `/docker-entrypoint-initdb.d/` on the first container start.

### 4.6 GitHub Repository Setup

1. **Create a new repository** on GitHub (e.g., `github.com/your-org/multi-app`).
2. **Push the local code**:

```bash
git remote add origin https://github.com/your-org/multi-app.git
git add .
git commit -m "Initial commit – multi‑container app skeleton"
git branch -M main
git push -u origin main
```

3. **Add Encrypted Secrets** in the repository settings:

| Secret Name | Value |
|-------------|-------|
| `GHCR_TOKEN` | Personal Access Token with `write:packages` scope |
| `POSTGRES_PASSWORD` | Strong random password (e.g., generated with `openssl rand -base64 32`) |

> **Important:** The `GHCR_TOKEN` will be used by GitHub Actions to authenticate against GHCR. Store it as a **Repository Secret**.

### 4.7 GitHub Actions CI Pipeline (`.github/workflows/ci.yml`)

```yaml
name: CI / CD Pipeline

on:
  push:
    branches: [ main ]
  pull_request:
    branches: [ main ]

permissions:
  contents: read
  packages: write
  id-token: write   # for OIDC token exchange (optional)

jobs:
  build-and-push:
    runs-on: ubuntu-latest
    env:
      IMAGE_TAG: ${{ github.sha }}

    steps:
      - name: Checkout repository
        uses: actions/checkout@v4

      - name: Set up Docker Buildx
        uses: docker/setup-buildx-action@v3

      - name: Log in to GHCR
        uses: docker/login-action@v3
        with:
          registry: ghcr.io
          username: ${{ github.actor }}
          password: ${{ secrets.GHCR_TOKEN }}

      - name: Build and push Frontend image
        uses: docker/build-push-action@v5
        with:
          context: .
          file: frontend/Dockerfile
          push: true
          tags: ghcr.io/${{ github.repository_owner }}/frontend:${{ env.IMAGE_TAG }}

      - name: Build and push Backend image
        uses: docker/build-push-action@v5
        with:
          context: .
          file: backend/Dockerfile
          push: true
          tags: ghcr.io/${{ github.repository_owner }}/backend:${{ env.IMAGE_TAG }}

      - name: Scan images with Trivy (optional)
        uses: aquasecurity/trivy-action@master
        with:
          image-ref: |
            ghcr.io/${{ github.repository_owner }}/frontend:${{ env.IMAGE_TAG }}
            ghcr.io/${{ github.repository_owner }}/backend:${{ env.IMAGE_TAG }}
          format: table
          exit-code: '0'   # continue even if vulnerabilities found

      - name: Deploy to Docker Host (SSH)
        if: github.ref == 'refs/heads/main'
        uses: appleboy/ssh-action@v1.0.3
        with:
          host: ${{ secrets.DOCKER_HOST }}
          username: ${{ secrets.DOCKER_USER }}
          key: ${{ secrets.SSH_PRIVATE_KEY }}
          script: |
            cd ~/devops-lab/multi-app
            docker compose pull
            docker compose up -d --remove-orphans
            docker compose ps
```

**Explanation of critical steps**:

- **`docker/setup-buildx-action`** enables multi‑platform builds (future‑proofing for ARM).
- **`docker/login-action`** authenticates to GHCR using the secret token.
- **`docker/build-push-action`** builds the images **once** and pushes them directly, avoiding a separate `docker push`.
- **Trivy scan** provides a quick CVE overview; you can enforce a policy by setting `exit-code: 1`.
- **SSH deployment** uses a **GitHub‑encrypted secret** (`DOCKER_HOST`, `DOCKER_USER`, `SSH_PRIVATE_KEY`) to pull the latest images onto the host and restart the stack.

### 4.8 Local Development Loop (Optional)

If you want rapid feedback without committing:

```bash
# Start the stack locally (uses local builds)
docker compose up -d --build

# Tail logs for all services
docker compose logs -f

# Access the React UI
xdg-open http://localhost:8080
```

When you modify code, simply run:

```bash
docker compose up -d --build --no-deps frontend   # rebuild only frontend
docker compose up -d --build --no-deps backend    # rebuild only backend
```

---

## 5. Verification & Troubleshooting Commands

### 5.1 Verify Container Health

```bash
# List running containers
docker compose ps

# Expected output (excerpt)
# Name                Command               State          Ports
# -------------------------------------------------------------------------
# multi-app-frontend-1   "/docker-entrypoint.…"   Up      0.0.0.0:8080->80/tcp
# multi-app-backend-1    "gunicorn -w 4 -b …"    Up      3000/tcp
# multi-app-db-1         "docker-entrypoint.s…"   Up      5432/tcp
```

#### 5.1.1 Frontend UI

```bash
http GET http://localhost:8080
# Should return the HTML of the React index page (status 200)
```

#### 5.1.2 Backend Health Endpoint

```bash
http GET http://localhost:8080/api/health
# Expected JSON response:
# {
#   "status": "ok"
# }
```

#### 5.1.3 Database Connectivity Test

```bash
docker exec -it multi-app-db-1 pg_isready -U appuser -d appdb
# Expected output:
# /var/run/postgresql:5432 - accepting connections
```

### 5.2 Common Failure Scenarios & Fixes

| Symptom | Likely Cause | Diagnostic Command | Fix |
|---------|--------------|--------------------|-----|
| `frontend` container exits immediately | Build context missing `frontend/dist` | `docker compose logs frontend` | Ensure `npm run build` succeeded; re‑run `docker compose up --build`. |
| `backend` returns 500 on `/api/items` | DB password mismatch | `docker compose logs backend` | Verify `POSTGRES_PASSWORD` secret matches the one used for the DB container. |
| `db` fails to start, complaining about missing volume | Disk space or permission issue | `docker volume inspect db_data` | Ensure Docker has write permission on `/var/lib/docker/volumes`; clean up unused volumes (`docker volume prune`). |
| GitHub Actions fails at `docker login` | Invalid GHCR token | Check Action logs for `authentication failed` | Regenerate a PAT with `write:packages` scope and update secret `GHCR_TOKEN`. |
| Trivy scan reports “CRITICAL” vulnerabilities | Base images contain outdated packages | Review Trivy output | Update Dockerfiles to use newer base images (`node:20-alpine` → `node:20-alpine3.20`, `python:3.11-slim` → `python:3.11-slim-bookworm`). |
| API requests return CORS errors | Frontend proxy not configured | Open browser devtools → Network tab | Ensure `vite.config.js` proxy matches `/api` path and that Flask sets `Access-Control-Allow-Origin: *` (or use `flask-cors`). |

### 5.3 Log Aggregation (Optional)

For production you would ship logs to a centralized system (e.g., Loki, ELK). Quick local view:

```bash
docker compose logs -f --tail=100
```

---

## 6. Security Hardening & Production Best Practices

### 6.1 Container Runtime Hardening

| Technique | Implementation in Lab | Production Recommendation |
|-----------|-----------------------|----------------------------|
| **Non‑root user** | Backend Dockerfile defines `appuser`; Frontend runs as `nginx` (non‑root). | Enforce `USER` directive for **all** images, even base images. |
| **Read‑only filesystem** | `read_only: true` in compose for both services. | Combine with `tmpfs` mounts for writable paths (`/tmp`). |
| **Capability dropping** | `cap_drop: [ALL]` for both containers. | Add `cap_add` only for required capabilities (e.g., `CAP_NET_BIND_SERVICE` if binding <1024). |
| **Seccomp profile** | Default Docker seccomp is used. | Provide a custom `seccomp.json` that denies `ptrace`, `mount`, etc., and reference it via `security_opt`. |
| **AppArmor / SELinux** | Not enabled in this lab. | Deploy on hosts with AppArmor/SELinux enforcing mode; use Docker’s `--security-opt` flags. |
| **Resource limits** | Not set. | Add `deploy.resources.limits` (CPU, memory) in Compose or use Kubernetes `ResourceQuota`. |
| **Image signing** | Not covered. | Use **cosign** to sign images; verify signatures in CI before deployment. |

### 6.2 Secrets Management

- **GitHub Secrets**: Store `POSTGRES_PASSWORD` and `GHCR_TOKEN`. Never hard‑code them.
- **Docker Compose**: Use `${POSTGRES_PASSWORD}` placeholder; Docker will substitute at runtime.
- **Production**: Move to a dedicated secret store (HashiCorp Vault, AWS Secrets Manager, Azure Key Vault). Use **Docker secrets** (Swarm) or **Kubernetes Secrets** for runtime injection.

### 6.3 Network Segmentation

- The **Docker bridge network** isolates containers from the host network. Only the frontend is published on port `8080`.
- **Firewall**: On the host, restrict inbound traffic to port `8080` only.

```bash
sudo ufw allow 8080/tcp
sudo ufw deny 22/tcp   # (if you use a different management port)
sudo ufw enable
```

- **Zero‑Trust**: Ensure containers cannot reach the internet unless explicitly required (e.g., for `apt-get` during build). Use `network_mode: "none"` for build containers and `--network=host` only when necessary.

### 6.4 Image Vulnerability Scanning

- **Trivy** is integrated into the CI pipeline. Extend the policy:

```yaml
# In .github/workflows/ci.yml
      - name: Enforce CVE policy
        if: always()
        run: |
          trivy image --severity HIGH,CRITICAL ghcr.io/${{ github.repository_owner }}/frontend:${{ env.IMAGE_TAG }} | tee trivy-report.txt
          if grep -q "CRITICAL" trivy-report.txt; then
            echo "Critical vulnerabilities found – failing pipeline"
            exit 1
          fi
```

- **Automated Patch Cycle**: Schedule a weekly GitHub Action that rebuilds images with `--no-cache` to pull latest base layers.

### 6.5 CI/CD Pipeline Hardening

| Concern | Mitigation |
|---------|------------|
| **Supply‑chain attacks** | Pin base image digests (`node@sha256:…`) in Dockerfiles. |
| **Credential leakage** | Use `GITHUB_TOKEN` with least‑privilege scopes; never echo secrets. |
| **Rollback strategy** | Tag images with both `sha` and `latest`; keep previous tags for quick rollback (`docker compose down && docker compose up -d`). |
| **Immutable infrastructure** | Treat the Docker Compose stack as immutable; destroy and recreate rather than patching in‑place. |
| **Audit logs** | Enable GitHub Actions audit log; forward Docker daemon logs to a SIEM. |

### 6.6 Monitoring & Observability

1. **Health Checks** – Add Docker Compose `healthcheck` definitions:

```yaml
  backend:
    # existing config …
    healthcheck:
      test: ["CMD", "curl", "-f", "http://localhost:3000/api/health"]
      interval: 30s
      timeout: 5s
      retries: 3
      start_period: 10s
```

2. **Metrics Exporter** – Deploy **Prometheus Node Exporter** on the host and **cAdvisor** as a sidecar to collect container metrics.

3. **Alerting** – Configure alerts for:
   - Container restarts > 1 per hour.
   - High CPU (>80%) for any service.
   - New critical CVEs detected by Trivy.

### 6.7 Disaster Recovery

- **Database backup**: Schedule a nightly `pg_dump` to an off‑site S3 bucket (or any object store).

```bash
docker exec multi-app-db-1 pg_dump -U appuser -d appdb > backup_$(date +%F).sql
# Then sync to remote storage
aws s3 cp backup_$(date +%F).sql s3://my-backup-bucket/
```

- **Infrastructure as Code**: Keep the entire `docker-compose.yml`, Dockerfiles, and CI workflow under version control. Restoring the environment is a matter of `git clone` + `docker compose up -d`.

### 6.8 Checklist Before Production Cut‑over

- [ ] All secrets stored in a vault, not in repo.
- [ ] Images signed and verified.
- [ ] Trivy scan passes with zero critical findings.
- [ ] Health checks defined and monitored.
- [ ] Resource limits applied.
- [ ] Network firewall rules audited.
- [ ] Backup schedule verified and restoration test performed.
- [ ] CI pipeline runs on a **self‑hosted runner** behind corporate firewall (optional for compliance).
- [ ] Documentation updated with runbooks for scaling, rolling updates, and incident response.

---

### 🎉 Congratulations!

You have now built a **production‑grade, multi‑container application** that is:

- **Version‑controlled** (Git + GitHub Actions)
- **Secure** (least‑privilege containers, secrets, image scanning)
- **Observable** (health checks, logs, optional metrics)
- **Reproducible** (Docker Compose + CI pipeline)

Feel free to extend the lab by:

- Adding a **Redis cache** service.
- Migrating the stack to **Kubernetes** (Helm chart generation from Compose).
- Integrating **OPA** for runtime policy enforcement.
- Implementing **Blue/Green deployments** with separate Docker Compose files.

Happy automating!