---
title: "Cyber Security Lab: Building an Incident Response Playbook with TheHive and Cortex"
date: "2026-12-10"
draft: false
tags: ["Cyber Security", "Intermediate", "Hands-On Lab"]
categories: ["Cyber Security"]
---

## 1. Lab Objective & Free Open-Source Prerequisites

### 1.1 Lab Objective
The purpose of this hands‑on lab is to **design, deploy, and harden a production‑grade Incident Response (IR) platform** based on the open‑source projects **TheHive** (case management) and **Cortex** (observable analysis). By the end of the lab you will have:

1. A fully functional, container‑orchestrated TheHive‑Cortex stack reachable via a secure reverse‑proxy.
2. Integrated Elasticsearch for full‑text indexing, PostgreSQL for relational data, and Kibana for visual analytics.
3. A **playbook** framework that automatically enriches alerts from a simulated Syslog/CEF source, runs Cortex analyzers, and creates TheHive cases.
4. End‑to‑end verification steps, troubleshooting tips, and a hardened production checklist (TLS, firewall, SELinux/AppArmor, least‑privilege containers, secret management).

### 1.2 Target Audience
- SOC analysts and incident responders who need a reproducible IR platform.
- Cloud/DevSecOps engineers tasked with building secure, observable infrastructure.
- Security architects evaluating open‑source alternatives to commercial SOAR solutions.

### 1.3 Prerequisites (Free & Open‑Source)

| Component | Minimum Version | Source |
|-----------|----------------|--------|
| **Ubuntu Server 22.04 LTS** (or Debian 12) – host OS | 22.04 LTS | <https://ubuntu.com/download/server> |
| **Docker Engine** | 24.0+ | <https://docs.docker.com/engine/install/ubuntu/> |
| **Docker Compose (v2 plugin)** | 2.20+ | <https://docs.docker.com/compose/install/> |
| **OpenJDK** (for TheHive) | 11 (runtime) | `apt install openjdk-11-jre-headless` |
| **Git** | any | `apt install git` |
| **curl, jq, wget** | any | `apt install curl jq wget` |
| **Nginx** (optional reverse‑proxy) | 1.24+ | `apt install nginx` |
| **Certbot** (Let’s Encrypt) | any | `apt install certbot python3-certbot-nginx` |
| **Fail2Ban** (optional brute‑force protection) | any | `apt install fail2ban` |
| **UFW** (Uncomplicated Firewall) | any | `apt install ufw` |
| **TheHive** (Docker image) | `thehiveproject/thehive:5.2` | Docker Hub |
| **Cortex** (Docker image) | `thehiveproject/cortex:3.2` | Docker Hub |
| **Elasticsearch** (Docker image) | `docker.elastic.co/elasticsearch/elasticsearch:8.13.0` | Elastic |
| **Kibana** (Docker image) | `docker.elastic.co/kibana/kibana:8.13.0` | Elastic |
| **PostgreSQL** (Docker image) | `postgres:15-alpine` | Docker Hub |
| **Syslog-ng** (optional log generator) | any | <https://www.syslog-ng.com/> |

> **Note:** All components are free and community‑maintained. The lab runs entirely on a single VM (minimum 8 vCPU, 16 GB RAM, 200 GB SSD) to emulate an enterprise‑scale deployment while staying cost‑effective.

---

## 2. Enterprise Architecture Topology

The following diagram visualises the logical flow of data from external sensors to the IR playbook. All node labels are double‑quoted as required by the **CRITICAL MERMAID RULE**.

```mermaid
graph LR
    A["External Sensor (Syslog/CEF)"] --> B["Log Collector (syslog-ng)"]
    B --> C["Message Queue (Kafka)"]
    C --> D["Cortex Analyzer Workers"]
    D --> E["TheHive Case Management"]
    E --> F["Elasticsearch (Search & Analytics)"]
    F --> G["Kibana Dashboard"]
    E --> H["PostgreSQL (Relational Store)"]
    I["User Browser (HTTPS)"] --> J["Nginx Reverse‑Proxy (TLS)"]
    J --> E
    J --> D
    style A fill:#f9f,stroke:#333,stroke-width:2px
    style B fill:#bbf,stroke:#333,stroke-width:2px
    style C fill:#bbf,stroke:#333,stroke-width:2px
    style D fill:#bbf,stroke:#333,stroke-width:2px
    style E fill:#ff9,stroke:#333,stroke-width:2px
    style F fill:#9f9,stroke:#333,stroke-width:2px
    style G fill:#9ff,stroke:#333,stroke-width:2px
    style H fill:#f99,stroke:#333,stroke-width:2px
    style I fill:#ccc,stroke:#333,stroke-width:2px
    style J fill:#ccc,stroke:#333,stroke-width:2px
```

### 2.1 Data Flow Description

1. **External sensors** (firewalls, IDS/IPS, endpoint agents) forward CEF‑formatted logs to **syslog-ng** running on the same host.
2. **syslog-ng** normalises the messages and pushes them into **Kafka** (topic `raw-alerts`). Kafka provides durability and decouples producers from consumers.
3. **Cortex** runs a fleet of analyzer containers (e.g., `cortex-analyzer-maltego`, `cortex-analyzer-virustotal`). It subscribes to the `raw-alerts` topic, enriches each observable, and posts the results back to **TheHive** via its REST API.
4. **TheHive** creates a case per enriched alert, stores metadata in **PostgreSQL**, and indexes full‑text data in **Elasticsearch**.
5. **Kibana** visualises alerts, case metrics, and Elasticsearch health.
6. **Nginx** terminates TLS, enforces HTTP security headers, and proxies traffic to TheHive (port 9000) and Cortex (port 9001). All external access is forced through Nginx.

---

## 3. Addressing & Resource Inventory Table

| # | Resource | Hostname / Container Name | IP / CIDR | Port(s) | Protocol | Purpose |
|---|----------|---------------------------|----------|---------|----------|---------|
| 1 | **Ubuntu Host** | `ir-lab-host` | `10.0.0.10/24` | – | – | Base OS |
| 2 | **syslog-ng** | `syslog-ng` (Docker) | `10.0.0.10` | `514/udp` | UDP | Log ingestion |
| 3 | **Kafka Broker** | `kafka` (Docker) | `10.0.0.10` | `9092/tcp` | TCP | Message queue |
| 4 | **Cortex** | `cortex` (Docker) | `10.0.0.10` | `9001/tcp` | TCP | Analyzer orchestrator |
| 5 | **TheHive** | `thehive` (Docker) | `10.0.0.10` | `9000/tcp` | TCP | Case management |
| 6 | **Elasticsearch** | `es01` (Docker) | `10.0.0.10` | `9200/tcp` | TCP | Search & analytics |
| 7 | **Kibana** | `kibana` (Docker) | `10.0.0.10` | `5601/tcp` | TCP | Dashboard |
| 8 | **PostgreSQL** | `postgres` (Docker) | `10.0.0.10` | `5432/tcp` | TCP | Relational DB |
| 9 | **Nginx Reverse‑Proxy** | `nginx` (host) | `10.0.0.10` | `443/tcp` | TCP | TLS termination |
|10| **Fail2Ban** | `fail2ban` (host) | `10.0.0.10` | – | – | Brute‑force mitigation |
|11| **UFW** | `ufw` (host) | `10.0.0.10` | 22, 443, 514, 9092 | TCP/UDP | Host firewall |

> **Tip:** All containers share the same Docker bridge network (`irnet`). The host’s firewall only permits inbound traffic on ports 22 (SSH), 443 (HTTPS), 514/udp (Syslog), and 9092 (Kafka) from trusted subnets.

---

## 4. Step‑By‑Step Configuration

> **All commands are copy‑paste ready.** Inline comments (`#`) explain each line. Run them as a user with `sudo` privileges.

### 4.1 Prepare the Host OS

```bash
# Update OS & install prerequisites
sudo apt update && sudo apt -y upgrade
sudo apt install -y docker.io docker-compose-plugin openjdk-11-jre-headless \
    nginx certbot python3-certbot-nginx ufw fail2ban git curl jq wget \
    syslog-ng syslog-ng-mod-amqp syslog-ng-mod-mongodb

# Enable and start Docker
sudo systemctl enable docker
sudo systemctl start docker

# Add current user to the docker group (log out/in afterwards)
sudo usermod -aG docker $USER
newgrp docker
```

### 4.2 Harden the Host Firewall (UFW)

```bash
# Reset any existing rules
sudo ufw --force reset

# Default deny inbound, allow outbound
sudo ufw default deny incoming
sudo ufw default allow outgoing

# Allow SSH from a trusted admin subnet (example 203.0.113.0/24)
sudo ufw allow from 203.0.113.0/24 to any port 22 proto tcp

# Allow HTTPS (reverse‑proxy)
sudo ufw allow 443/tcp

# Allow Syslog (UDP) from internal sensors only (10.0.0.0/24)
sudo ufw allow from 10.0.0.0/24 to any port 514 proto udp

# Allow Kafka (internal only)
sudo ufw allow from 10.0.0.0/24 to any port 9092 proto tcp

# Enable firewall
sudo ufw --force enable
```

### 4.3 Create a Dedicated Docker Network

```bash
# Create an isolated bridge network with a custom subnet
docker network create \
  --driver bridge \
  --subnet 10.0.0.0/24 \
  --gateway 10.0.0.1 \
  irnet
```

### 4.4 Deploy Elasticsearch & Kibana (Secure TLS)

> **Why TLS?** Elasticsearch stores raw observables; encryption in‑flight prevents sniffing.

```bash
# Create a directory for ES config & certificates
mkdir -p ~/irlab/es/certs ~/irlab/es/data

# Generate a self‑signed CA (for lab only)
openssl genrsa -out ~/irlab/es/certs/ca.key 4096
openssl req -x509 -new -nodes -key ~/irlab/es/certs/ca.key \
  -sha256 -days 3650 -out ~/irlab/es/certs/ca.crt \
  -subj "/C=US/ST=CA/L=SanFrancisco/O=IRLab/OU=Lab/CN=IRLab-CA"

# Generate node certificate
openssl genrsa -out ~/irlab/es/certs/es.key 4096
openssl req -new -key ~/irlab/es/certs/es.key \
  -out ~/irlab/es/certs/es.csr \
  -subj "/C=US/ST=CA/L=SanFrancisco/O=IRLab/OU=Lab/CN=es01"

# Sign with CA
openssl x509 -req -in ~/irlab/es/certs/es.csr \
  -CA ~/irlab/es/certs/ca.crt -CAkey ~/irlab/es/certs/ca.key \
  -CAcreateserial -out ~/irlab/es/certs/es.crt -days 3650 -sha256

# Create elasticsearch.yml
cat > ~/irlab/es/elasticsearch.yml <<'EOF'
cluster.name: irlab-cluster
node.name: es01
network.host: 0.0.0.0
http.port: 9200
discovery.type: single-node
xpack.security.enabled: true
xpack.security.http.ssl.enabled: true
xpack.security.http.ssl.key: /usr/share/elasticsearch/config/certs/es.key
xpack.security.http.ssl.certificate: /usr/share/elasticsearch/config/certs/es.crt
xpack.security.http.ssl.certificate_authorities: [ "/usr/share/elasticsearch/config/certs/ca.crt" ]
EOF

# Deploy Elasticsearch
docker run -d --name es01 \
  --net irnet \
  -p 9200:9200 \
  -e "ES_JAVA_OPTS=-Xms2g -Xmx2g" \
  -v ~/irlab/es/data:/usr/share/elasticsearch/data \
  -v ~/irlab/es/certs:/usr/share/elasticsearch/config/certs \
  -v ~/irlab/es/elasticsearch.yml:/usr/share/elasticsearch/config/elasticsearch.yml \
  --restart unless-stopped \
  docker.elastic.co/elasticsearch/elasticsearch:8.13.0
```

```bash
# Wait for ES to start (≈30s) then set built‑in passwords
sleep 35
docker exec -it es01 /usr/share/elasticsearch/bin/elasticsearch-setup-passwords auto \
  -b > ~/irlab/es/passwords.txt

# Extract the elastic user password for later use
ELASTIC_PWD=$(grep "PASSWORD elastic =" ~/irlab/es/passwords.txt | awk '{print $4}')
echo "Elastic password stored in ELASTIC_PWD variable"
```

```bash
# Deploy Kibana with TLS (reuse same CA)
cat > ~/irlab/kibana/kibana.yml <<EOF
server.host: "0.0.0.0"
server.port: 5601
elasticsearch.hosts: ["https://es01:9200"]
elasticsearch.username: "elastic"
elasticsearch.password: "${ELASTIC_PWD}"
server.ssl.enabled: true
server.ssl.certificate: /usr/share/kibana/config/certs/es.crt
server.ssl.key: /usr/share/kibana/config/certs/es.key
elasticsearch.ssl.certificateAuthorities: [ "/usr/share/kibana/config/certs/ca.crt" ]
EOF

mkdir -p ~/irlab/kibana/certs
cp ~/irlab/es/certs/* ~/irlab/kibana/certs/

docker run -d --name kibana \
  --net irnet \
  -p 5601:5601 \
  -v ~/irlab/kibana/kibana.yml:/usr/share/kibana/config/kibana.yml \
  -v ~/irlab/kibana/certs:/usr/share/kibana/config/certs \
  --restart unless-stopped \
  docker.elastic.co/kibana/kibana:8.13.0
```

### 4.5 Deploy PostgreSQL (Secure Configuration)

```bash
# Create a dedicated volume for persistence
mkdir -p ~/irlab/postgres/data

# Generate a strong password (store in a file)
POSTGRES_PASSWORD=$(openssl rand -base64 32)
echo "POSTGRES_PASSWORD=${POSTGRES_PASSWORD}" > ~/irlab/postgres/.env

# Run PostgreSQL container
docker run -d --name postgres \
  --net irnet \
  -p 5432:5432 \
  -e POSTGRES_USER=thehive \
  -e POSTGRES_PASSWORD=${POSTGRES_PASSWORD} \
  -e POSTGRES_DB=thehive \
  -v ~/irlab/postgres/data:/var/lib/postgresql/data \
  --restart unless-stopped \
  postgres:15-alpine
```

### 4.6 Deploy TheHive

```bash
# Directory for TheHive config & certificates
mkdir -p ~/irlab/thehive/certs

# Copy TLS certs (same CA) for TheHive HTTPS
cp ~/irlab/es/certs/* ~/irlab/thehive/certs/

# Create thehive.conf (TheHive configuration file)
cat > ~/irlab/thehive/application.conf <<'EOF'
play.http.secret.key="`openssl rand -base64 48`"
play.http.secret.key="`openssl rand -base64 48`"
play.http.secret.key="`openssl rand -base64 48`"
play.http.secret.key="`openssl rand -base64 48`"
play.http.secret.key="`openssl rand -base64 48`"
play.http.secret.key="`openssl rand -base64 48`"
play.http.secret.key="`openssl rand -base64 48`"
play.http.secret.key="`openssl rand -base64 48`"

# Database configuration (PostgreSQL)
db.default.driver=org.postgresql.Driver
db.default.url="jdbc:postgresql://postgres:5432/thehive"
db.default.user="thehive"
db.default.password="${POSTGRES_PASSWORD}"
db.default.schema=public

# Elasticsearch (TLS)
cortex.elasticsearch.hosts = ["https://es01:9200"]
cortex.elasticsearch.username = "elastic"
cortex.elasticsearch.password = "${ELASTIC_PWD}"
cortex.elasticsearch.ssl.truststore.path = "/certs/ca.crt"

# TLS for TheHive UI
play.server.https.keyStore.path = "/certs/es.p12"
play.server.https.keyStore.type = "PKCS12"
play.server.https.keyStore.password = "changeit"
EOF

# Convert PEM to PKCS12 for TheHive (required by Play framework)
openssl pkcs12 -export \
  -in ~/irlab/thehive/certs/es.crt \
  -inkey ~/irlab/thehive/certs/es.key \
  -certfile ~/irlab/thehive/certs/ca.crt \
  -out ~/irlab/thehive/certs/es.p12 \
  -password pass:changeit

# Pull TheHive image
docker pull thehiveproject/thehive:5.2

# Run TheHive container
docker run -d --name thehive \
  --net irnet \
  -p 9000:9000 \
  -e "THEHIVE_URL=https://thehive:9000" \
  -v ~/irlab/thehive/application.conf:/etc/thehive/application.conf \
  -v ~/irlab/thehive/certs:/certs \
  --restart unless-stopped \
  thehiveproject/thehive:5.2
```

### 4.7 Deploy Cortex

```bash
# Directory for Cortex config & certs
mkdir -p ~/irlab/cortex/certs

# Re‑use the same PKCS12 keystore
cp ~/irlab/thehive/certs/es.p12 ~/irlab/cortex/certs/
cp ~/irlab/thehive/certs/ca.crt ~/irlab/cortex/certs/

# Create cortex.conf
cat > ~/irlab/cortex/application.conf <<'EOF'
# HTTP/HTTPS configuration
play.server.http.port = 9001
play.server.https.keyStore.path = "/certs/es.p12"
play.server.https.keyStore.type = "PKCS12"
play.server.https.keyStore.password = "changeit"

# Elasticsearch (same as TheHive)
cortex.elasticsearch.hosts = ["https://es01:9200"]
cortex.elasticsearch.username = "elastic"
cortex.elasticsearch.password = "${ELASTIC_PWD}"
cortex.elasticsearch.ssl.truststore.path = "/certs/ca.crt"

# Analyzer configuration (example: VirusTotal, MISP)
analyzers = [
  {
    name = "virustotal"
    description = "VirusTotal public API"
    enabled = true
    config = {
      apiKey = "YOUR_VIRUSTOTAL_PUBLIC_KEY"
    }
  },
  {
    name = "misp"
    description = "MISP instance"
    enabled = true
    config = {
      url = "https://misp.example.com"
      apiKey = "YOUR_MISP_API_KEY"
      verify = false
    }
  }
]
EOF

# Pull Cortex image
docker pull thehiveproject/cortex:3.2

# Run Cortex container
docker run -d --name cortex \
  --net irnet \
  -p 9001:9001 \
  -v ~/irlab/cortex/application.conf:/etc/cortex/application.conf \
  -v ~/irlab/cortex/certs:/certs \
  --restart unless-stopped \
  thehiveproject/cortex:3.2
```

### 4.8 Deploy Kafka (Message Bus)

```bash
# Create a simple single‑node Kafka using bitnami images
docker run -d --name zookeeper \
  --net irnet \
  -e ALLOW_ANONYMOUS_LOGIN=yes \
  -p 2181:2181 \
  bitnami/zookeeper:3.9

docker run -d --name kafka \
  --net irnet \
  -e KAFKA_CFG_ZOOKEEPER_CONNECT=zookeeper:2181 \
  -e KAFKA_CFG_ADVERTISED_LISTENERS=PLAINTEXT://kafka:9092 \
  -e ALLOW_PLAINTEXT_LISTENER=yes \
  -p 9092:9092 \
  bitnami/kafka:3.6
```

### 4.9 Deploy syslog-ng (Log Collector)

```bash
# syslog-ng config (syslog-ng.conf) – forward to Kafka topic "raw-alerts"
cat > ~/irlab/syslog-ng/syslog-ng.conf <<'EOF'
@version: 3.35
@include "scl.conf"

source s_network {
    udp(ip(0.0.0.0) port(514));
};

destination d_kafka {
    kafka(
        bootstrap-servers("kafka:9092")
        topic("raw-alerts")
        client.id("syslog-ng")
        format("json")
    );
};

log {
    source(s_network);
    destination(d_kafka);
};
EOF

docker run -d --name syslog-ng \
  --net irnet \
  -p 514:514/udp \
  -v ~/irlab/syslog-ng/syslog-ng.conf:/etc/syslog-ng/syslog-ng.conf:ro \
  --restart unless-stopped \
  balabit/syslog-ng:latest
```

### 4.10 Configure Nginx Reverse‑Proxy with Let’s Encrypt

```bash
# Assume you own a domain: irlab.example.com
sudo mkdir -p /etc/nginx/snippets

# Create a snippet for SSL parameters (recommended by Mozilla)
cat > /etc/nginx/snippets/ssl-params.conf <<'EOF'
ssl_protocols TLSv1.2 TLSv1.3;
ssl_prefer_server_ciphers on;
ssl_ciphers "EECDH+AESGCM:EDH+AESGCM:AES256+EECDH:AES256+EDH";
ssl_ecdh_curve secp384r1;
ssl_session_cache shared:SSL:10m;
ssl_session_timeout 10m;
ssl_stapling on;
ssl_stapling_verify on;
add_header Strict-Transport-Security "max-age=63072000; includeSubDomains; preload" always;
add_header X-Content-Type-Options nosniff;
add_header X-Frame-Options DENY;
add_header X-XSS-Protection "1; mode=block";
EOF

# Obtain certificates (non‑interactive)
sudo certbot --nginx -d irlab.example.com --non-interactive --agree-tos -m admin@example.com

# Create Nginx site config
cat > /etc/nginx/sites-available/irlab.conf <<'EOF'
server {
    listen 443 ssl http2;
    server_name irlab.example.com;

    include snippets/ssl-params.conf;
    ssl_certificate /etc/letsencrypt/live/irlab.example.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/irlab.example.com/privkey.pem;

    # Proxy TheHive UI
    location / {
        proxy_pass http://thehive:9000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }

    # Proxy Cortex API under /cortex
    location /cortex/ {
        proxy_pass http://cortex:9001/;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        rewrite ^/cortex/(.*) /$1 break;
    }
}
EOF

# Enable site and reload Nginx
sudo ln -s /etc/nginx/sites-available/irlab.conf /etc/nginx/sites-enabled/
sudo nginx -t && sudo systemctl reload nginx
```

### 4.11 Register Cortex Analyzers in TheHive

```bash
# Retrieve TheHive API key (first login via UI, then generate)
# For automation we can use the default admin credentials (admin:admin) – change ASAP.
THEHIVE_URL="https://irlab.example.com"
THEHIVE_USER="admin"
THEHIVE_PASS="admin"

# Get API key (TheHive returns it in JSON)
API_KEY=$(curl -k -s -X POST "${THEHIVE_URL}/api/v1/login" \
  -H "Content-Type: application/json" \
  -d "{\"user\":\"${THEHIVE_USER}\",\"password\":\"${THEHIVE_PASS}\"}" | jq -r .token)

echo "TheHive API key stored in API_KEY variable"

# Register Cortex instance
curl -k -X POST "${THEHIVE_URL}/api/v1/cortex" \
  -H "Authorization: Bearer ${API_KEY}" \
  -H "Content-Type: application/json" \
  -d '{
        "name": "cortex",
        "url": "https://irlab.example.com/cortex",
        "description": "Cortex analyzer cluster",
        "auth": {
          "type": "apiKey",
          "apiKey": "YOUR_CORTEX_API_KEY"
        },
        "sslVerification": false
      }'
```

> **Replace** `YOUR_CORTEX_API_KEY` with the key generated from the Cortex UI (`/api/v1/auth/login` → token). In a production environment you would store this secret in HashiCorp Vault or AWS Secrets Manager.

### 4.12 Create a Sample Playbook (TheHive “Responder”)

TheHive supports **Responder** scripts written in JavaScript (Rhino) or Python (via `thehive4py`). We'll use a simple Python responder that:

1. Pulls the observable from a newly created case.
2. Calls Cortex analyzers (`virustotal`, `misp`).
3. Attaches the results as case artifacts.
4. Updates case status to **In Progress**.

```bash
# Install thehive4py locally (optional, for testing)
python3 -m venv ~/irlab/venv
source ~/irlab/venv/bin/activate
pip install thehive4py requests

# Create responder script (responder.py)
cat > ~/irlab/responder.py <<'PY'
#!/usr/bin/env python3
import os, sys, json, time
import requests
from thehive4py.api import TheHiveApi

# -------------------------------------------------------------------------
# Environment variables (injected by TheHive when the responder runs)
# -------------------------------------------------------------------------
THEHIVE_URL = os.getenv('THEHIVE_URL')
THEHIVE_TOKEN = os.getenv('THEHIVE_TOKEN')
CASE_ID = os.getenv('CASE_ID')
OBSERVABLE_ID = os.getenv('OBSERVABLE_ID')
CORTEX_URL = os.getenv('CORTEX_URL')
CORTEX_TOKEN = os.getenv('CORTEX_TOKEN')
# -------------------------------------------------------------------------

api = TheHiveApi(THEHIVE_URL, THEHIVE_TOKEN, cert=False)

def main():
    # 1. Retrieve observable details
    obs = api.get_observable(CASE_ID, OBSERVABLE_ID).json()
    data_type = obs['dataType']
    data = obs['data']

    # 2. Submit to Cortex (synchronous)
    payload = {
        "data": data,
        "dataType": data_type,
        "tlp": 2,
        "tags": ["auto-enriched"]
    }
    headers = {"Authorization": f"Bearer {CORTEX_TOKEN}"}
    resp = requests.post(f"{CORTEX_URL}/api/v1/analyzer", json=payload, headers=headers, verify=False)
    if resp.status_code != 200:
        print(f"Cortex error: {resp.text}", file=sys.stderr)
        sys.exit(1)

    analysis = resp.json()
    # 3. Attach analysis report as a case artifact
    artifact = {
        "data": json.dumps(analysis, indent=2),
        "dataType": "json",
        "message": f"Cortex analysis ({analysis['status']})",
        "tags": ["cortex", "analysis"]
    }
    api.create_artifact(CASE_ID, artifact)

    # 4. Update case status
    api.update_case(CASE_ID, {"status": "InProgress"})
    print("Responder completed successfully.")

if __name__ == "__main__":
    main()
PY
chmod +x ~/irlab/responder.py
```

**Register the responder in TheHive UI** (`Administration → Responders → Add New`) with:

| Field | Value |
|-------|-------|
| **Name** | `cortex_enrich` |
| **Script Path** | `/opt/thehive/responder.py` (mount the script into the container) |
| **Execution Mode** | `Synchronous` |
| **Environment Variables** | `CORTEX_URL=https://irlab.example.com/cortex`<br>`CORTEX_TOKEN=YOUR_CORTEX_API_KEY` |
| **Trigger** | `On Observable Creation` |

> **Mounting the script:** Add a bind‑mount to the TheHive container definition:

```bash
docker cp ~/irlab/responder.py thehive:/opt/thehive/responder.py
```

Or, if you rebuild the container with a Dockerfile that copies the script into `/opt/thehive/`.

---

## 5. Verification & Troubleshooting Commands

### 5.1 Verify Container Health

```bash
docker ps --format "table {{.Names}}\t{{.Status}}\t{{.Ports}}"
```

**Expected output (excerpt):**

```
NAME        STATUS                     PORTS
es01        Up 2 minutes (healthy)    0.0.0.0:9200->9200/tcp
kibana      Up 2 minutes (healthy)    0.0.0.0:5601->5601/tcp
postgres    Up 2 minutes (healthy)    0.0.0.0:5432->5432/tcp
thehive     Up 2 minutes (healthy)    0.0.0.0:9000->9000/tcp
cortex      Up 2 minutes (healthy)    0.0.0.0:9001->9001/tcp
kafka       Up 2 minutes (healthy)    0.0.0.0:9092->9092/tcp
zookeeper   Up 2 minutes (healthy)    0.0.0.0:2181->2181/tcp
syslog-ng   Up 2 minutes (healthy)    0.0.0.0:514->514/udp
```

### 5.2 Test Elasticsearch TLS Connectivity

```bash
curl -k -u elastic:${ELASTIC_PWD} https://10.0.0.10:9200/_cluster/health?pretty
```

**Expected JSON snippet:**

```json
{
  "cluster_name" : "irlab-cluster",
  "status" : "green",
  "number_of_nodes" : 1,
  "active_shards_percent_as_number" : 100.0
}
```

### 5.3 Verify Kafka Topic Creation

```bash
docker exec -it kafka kafka-topics.sh --list --bootstrap-server localhost:9092
```

**Expected output:**

```
raw-alerts
```

### 5.4 Simulate a Syslog Alert

```bash
logger -n 10.0.0.10 -P 514 -d -t test-sensor "CEF:0|Vendor|Product|1.0|100|Malicious IP|10|src=192.0.2.45 dst=203.0.113.5 spt=443 dpt=80"
```

> The `logger` command sends a CEF‑formatted line to the syslog‑ng listener. It should be forwarded to Kafka.

### 5.5 Confirm Kafka Reception

```bash
docker exec -it kafka kafka-console-consumer.sh \
  --bootstrap-server localhost:9092 \
  --topic raw-alerts \
  --from-beginning \
  --max-messages 1
```

**Expected output (JSON representation of the CEF line):**

```json
{
  "message":"CEF:0|Vendor|Product|1.0|100|Malicious IP|10|src=192.0.2.45 dst=203.0.113.5 spt=443 dpt=80",
  "timestamp":"2026-12-10T12:34:56.789Z",
  "host":"10.0.0.10"
}
```

### 5.6 Verify Cortex Analyzer Execution

```bash
# List available analyzers (requires Cortex API token)
CORTEX_TOKEN="YOUR_CORTEX_API_KEY"
curl -k -s -H "Authorization: Bearer ${CORTEX_TOKEN}" \
  https://irlab.example.com/cortex/api/v1/analyzer | jq .
```

**Expected JSON (truncated):**

```json
[
  {
    "name":"virustotal",
    "description":"VirusTotal public API",
    "type":"file",
    "enabled":true
  },
  {
    "name":"misp",
    "description":"MISP instance",
    "type":"url",
    "enabled":true
  }
]
```

### 5.7 Trigger TheHive Playbook Manually

```bash
# Create a test case via API
CASE_ID=$(curl -k -s -X POST "${THEHIVE_URL}/api/v1/case" \
  -H "Authorization: Bearer ${API_KEY}" \
  -H "Content-Type: application/json" \
  -d '{"title":"Test case – malicious IP","description":"Auto‑generated","severity":2}' | jq -r .id)

# Add an observable (IP address)
OBS_ID=$(curl -k -s -X POST "${THEHIVE_URL}/api/v1/case/${CASE_ID}/observable" \
  -H "Authorization: Bearer ${API_KEY}" \
  -H "Content-Type: application/json" \
  -d '{"data":"192.0.2.45","dataType":"ip","tlp":2}' | jq -r .id)