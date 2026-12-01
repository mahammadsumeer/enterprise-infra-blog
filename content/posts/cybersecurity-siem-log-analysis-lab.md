---
title: "Cyber Security Lab: SIEM Log Collection, Correlation, and Alerting with Elastic Stack"
date: "2026-12-01"
draft: false
tags: ["Cyber Security", "Intermediate", "Hands-On Lab"]
categories: ["Cyber Security"]
---

## 1. Lab Objective & Free Open-Source Prerequisites

### 1.1 Lab Objective
The purpose of this hands‑on lab is to build a **production‑grade Security Information and Event Management (SIEM)** platform using the **Elastic Stack (ELK)**. Participants will:

1. Deploy a multi‑node Elasticsearch cluster (master‑eligible, data, and ingest nodes) on Ubuntu 22.04 LTS VMs.
2. Install and configure **Filebeat** on heterogeneous log sources (Linux, Windows, and a simulated firewall) to ship logs securely to the ingest node.
3. Create **Logstash pipelines** that parse, enrich, and correlate events from multiple sources.
4. Build **Kibana dashboards** that visualize security‑relevant metrics (failed logins, port scans, privilege escalations, etc.).
5. Define **Watcher** alerts (or the open‑source **Alerting** feature) that trigger on predefined thresholds and send notifications via Slack and email.
6. Harden the entire stack (TLS, RBAC, audit logging, and OS hardening) to meet a baseline **CIS Benchmarks** for Elasticsearch and Linux.

By the end of the lab, you will have a **fully functional, secure, and scalable SIEM** that can be extended to ingest any syslog, JSON, or custom log format.

### 1.2 Free Open‑Source Prerequisites
| Component | Version | License | Download / Install |
|-----------|---------|---------|--------------------|
| Ubuntu Server | 22.04 LTS | GPLv3 | `apt-get install` |
| Docker Engine | 24.x | Apache 2.0 | `apt-get install docker.io` |
| Docker‑Compose | 2.27 | Apache 2.0 | `apt-get install docker-compose` |
| Elastic Stack (Elasticsearch, Logstash, Kibana, Beats) | 8.13.x | Elastic License (Free tier) | Official Elastic APT repo |
| OpenSSL | 3.0.x | OpenSSL License | `apt-get install openssl` |
| jq | 1.6 | MIT | `apt-get install jq` |
| curl | 8.x | curl License | pre‑installed |
| Git | 2.43.x | GPLv2 | `apt-get install git` |
| Slack Incoming Webhook URL | N/A | Free Slack tier | Create in Slack workspace |
| Postfix (optional for email alerts) | 3.6.x | BSD | `apt-get install postfix` |

> **Note:** All components are freely available and can be installed on a single physical host using Docker containers for isolation, or on separate VMs for a more realistic enterprise topology.

---

## 2. Enterprise Architecture Topology

The following diagram illustrates the logical flow of log data from sources to the SIEM, the placement of security controls, and the separation of responsibilities.

```mermaid
graph LR
    subgraph "Log Sources"
        L1["Linux Server (Ubuntu)"]
        L2["Windows Server (Win2022)"]
        L3["Simulated Firewall (pfSense)"]
        L4["Application Server (Node.js)"]
    end

    subgraph "Ingestion Layer"
        I1["Filebeat (Linux)"]
        I2["Winlogbeat (Windows)"]
        I3["Packetbeat (App Server)"]
        I4["Syslog (rsyslog)"]
    end

    subgraph "Processing Layer"
        LS["Logstash (Ingest Node)"]
    end

    subgraph "Data Layer"
        ES_M["Elasticsearch Master Node"]
        ES_D["Elasticsearch Data Node"]
        ES_I["Elasticsearch Ingest Node"]
    end

    subgraph "Visualization & Alerting"
        K["Kibana (Web UI)"]
        W["Watcher / Alerting"]
    end

    subgraph "Security Controls"
        TLS["TLS Termination (NGINX)"]
        RBAC["RBAC (Elastic)"]
        AUD["Auditbeat (Host)"]
    end

    L1 --> I1
    L2 --> I2
    L3 --> I4
    L4 --> I3

    I1 --> LS
    I2 --> LS
    I3 --> LS
    I4 --> LS

    LS --> ES_I
    ES_I --> ES_D
    ES_D --> ES_M

    ES_M --> K
    ES_D --> K
    ES_I --> K

    K --> W
    W --> TLS
    TLS -->|HTTPS| K
    RBAC -->|Roles/Users| K
    AUD -->|Host Metrics| ES_D
```

*All node labels are double‑quoted as required by the Mermaid rule.*

---

## 3. Addressing & Resource Inventory Table

| # | Hostname | IP Address | Role | OS | CPU | RAM | Disk | Docker Containers |
|---|----------|------------|------|----|-----|-----|------|-------------------|
| 1 | `es-master-01` | 10.0.0.10 | Elasticsearch master‑eligible | Ubuntu 22.04 | 2 vCPU | 4 GB | 50 GB (SSD) | `elasticsearch:8.13` |
| 2 | `es-data-01` | 10.0.0.11 | Elasticsearch data node | Ubuntu 22.04 | 4 vCPU | 8 GB | 100 GB (SSD) | `elasticsearch:8.13` |
| 3 | `es-ingest-01` | 10.0.0.12 | Elasticsearch ingest + Logstash | Ubuntu 22.04 | 2 vCPU | 4 GB | 60 GB (SSD) | `elasticsearch:8.13`, `logstash:8.13` |
| 4 | `kibana-01` | 10.0.0.13 | Kibana UI + Watcher | Ubuntu 22.04 | 2 vCPU | 4 GB | 30 GB (SSD) | `kibana:8.13` |
| 5 | `linux-app-01` | 10.0.0.20 | Application server (Linux) | Ubuntu 22.04 | 2 vCPU | 4 GB | 40 GB (SSD) | `node:20-alpine` |
| 6 | `windows-app-01` | 10.0.0.21 | Application server (Windows) | Windows Server 2022 | 2 vCPU | 4 GB | 40 GB (SSD) | N/A (Winlogbeat runs as service) |
| 7 | `fw-sim-01` | 10.0.0.30 | Simulated firewall (pfSense) | pfSense 2.7 | 1 vCPU | 2 GB | 20 GB (SSD) | N/A (syslog) |
| 8 | `nginx-proxy-01` | 10.0.0.40 | TLS termination & reverse proxy | Ubuntu 22.04 | 1 vCPU | 2 GB | 20 GB (SSD) | `nginx:1.27` |

All hosts are placed in a **/24** private network (`10.0.0.0/24`). The lab can be reproduced on a single physical server using **Docker‑Compose** with network isolation, but the IP schema above helps when scaling to real VMs.

---

## 4. Step‑By‑Step Configuration

> **Tip:** Every command block is copy‑paste ready. Inline comments (`#`) explain each flag.

### 4.1 Prepare the Host OS (common for all Linux nodes)

```bash
# Update packages and install prerequisites
sudo apt-get update && sudo apt-get upgrade -y
sudo apt-get install -y apt-transport-https ca-certificates curl gnupg lsb-release software-properties-common

# Add Docker official GPG key and repo
curl -fsSL https://download.docker.com/linux/ubuntu/gpg | sudo gpg --dearmor -o /usr/share/keyrings/docker-archive-keyring.gpg
echo "deb [arch=$(dpkg --print-architecture) signed-by=/usr/share/keyrings/docker-archive-keyring.gpg] \
https://download.docker.com/linux/ubuntu $(lsb_release -cs) stable" | \
sudo tee /etc/apt/sources.list.d/docker.list > /dev/null

# Install Docker Engine and Docker‑Compose
sudo apt-get update
sudo apt-get install -y docker-ce docker-ce-cli containerd.io docker-compose-plugin

# Enable Docker daemon to start on boot
sudo systemctl enable docker
sudo systemctl start docker

# Add current user to docker group (requires re‑login)
sudo usermod -aG docker $USER
newgrp docker
```

### 4.2 Create a Shared Docker‑Compose File

Create a directory `elastic-siem` on the **control node** (any host with Docker) and place the following `docker-compose.yml`. This file defines the three Elasticsearch nodes, Logstash, Kibana, and an NGINX reverse‑proxy for TLS termination.

```yaml
version: "3.9"

networks:
  esnet:
    driver: bridge
    ipam:
      config:
        - subnet: 10.0.0.0/24

services:
  # -------------------------------------------------
  # Elasticsearch Master Node
  # -------------------------------------------------
  es-master:
    image: docker.elastic.co/elasticsearch/elasticsearch:8.13.0
    container_name: es-master
    environment:
      - node.name=es-master-01
      - cluster.name=siem-cluster
      - discovery.seed_hosts=es-master,es-data,es-ingest
      - cluster.initial_master_nodes=es-master-01
      - node.roles=master
      - bootstrap.memory_lock=true
      - "ES_JAVA_OPTS=-Xms2g -Xmx2g"
      - xpack.security.enabled=true
      - xpack.security.http.ssl.enabled=true
      - xpack.security.http.ssl.key=certs/es-master.key
      - xpack.security.http.ssl.certificate=certs/es-master.crt
      - xpack.security.http.ssl.certificate_authorities=certs/ca.crt
    ulimits:
      memlock:
        soft: -1
        hard: -1
    volumes:
      - es-master-data:/usr/share/elasticsearch/data
      - ./certs:/usr/share/elasticsearch/config/certs
    ports:
      - "9200:9200"
    networks:
      esnet:
        ipv4_address: 10.0.0.10

  # -------------------------------------------------
  # Elasticsearch Data Node
  # -------------------------------------------------
  es-data:
    image: docker.elastic.co/elasticsearch/elasticsearch:8.13.0
    container_name: es-data
    environment:
      - node.name=es-data-01
      - cluster.name=siem-cluster
      - discovery.seed_hosts=es-master,es-data,es-ingest
      - node.roles=data
      - bootstrap.memory_lock=true
      - "ES_JAVA_OPTS=-Xms4g -Xmx4g"
      - xpack.security.enabled=true
      - xpack.security.http.ssl.enabled=true
      - xpack.security.http.ssl.key=certs/es-data.key
      - xpack.security.http.ssl.certificate=certs/es-data.crt
      - xpack.security.http.ssl.certificate_authorities=certs/ca.crt
    ulimits:
      memlock:
        soft: -1
        hard: -1
    volumes:
      - es-data-data:/usr/share/elasticsearch/data
      - ./certs:/usr/share/elasticsearch/config/certs
    networks:
      esnet:
        ipv4_address: 10.0.0.11

  # -------------------------------------------------
  # Elasticsearch Ingest Node + Logstash
  # -------------------------------------------------
  es-ingest:
    image: docker.elastic.co/elasticsearch/elasticsearch:8.13.0
    container_name: es-ingest
    environment:
      - node.name=es-ingest-01
      - cluster.name=siem-cluster
      - discovery.seed_hosts=es-master,es-data,es-ingest
      - node.roles=ingest
      - bootstrap.memory_lock=true
      - "ES_JAVA_OPTS=-Xms2g -Xmx2g"
      - xpack.security.enabled=true
      - xpack.security.http.ssl.enabled=true
      - xtrack.security.http.ssl.key=certs/es-ingest.key
      - xtrack.security.http.ssl.certificate=certs/es-ingest.crt
      - xtrack.security.http.ssl.certificate_authorities=certs/ca.crt
    ulimits:
      memlock:
        soft: -1
        hard: -1
    volumes:
      - es-ingest-data:/usr/share/elasticsearch/data
      - ./certs:/usr/share/elasticsearch/config/certs
    networks:
      esnet:
        ipv4_address: 10.0.0.12

  # -------------------------------------------------
  # Logstash (connected to ingest node)
  # -------------------------------------------------
  logstash:
    image: docker.elastic.co/logstash/logstash:8.13.0
    container_name: logstash
    environment:
      - "LS_JAVA_OPTS=-Xms1g -Xmx1g"
    volumes:
      - ./logstash/pipeline:/usr/share/logstash/pipeline:ro
      - ./certs:/usr/share/logstash/config/certs:ro
    ports:
      - "5044:5044"   # Beats input
      - "9600:9600"   # Monitoring API
    networks:
      esnet:
        ipv4_address: 10.0.0.13
    depends_on:
      - es-ingest

  # -------------------------------------------------
  # Kibana
  # -------------------------------------------------
  kibana:
    image: docker.elastic.co/kibana/kibana:8.13.0
    container_name: kibana
    environment:
      - SERVER_NAME=kibana
      - ELASTICSEARCH_HOSTS=https://es-ingest-01:9200
      - ELASTICSEARCH_USERNAME=elastic
      - ELASTICSEARCH_PASSWORD=changeme   # will be replaced later
      - SERVER_SSL_ENABLED=true
      - SERVER_SSL_CERTIFICATE=/usr/share/kibana/config/certs/kibana.crt
      - SERVER_SSL_KEY=/usr/share/kibana/config/certs/kibana.key
      - XPACK_SECURITY_ENABLED=true
    ports:
      - "5601:5601"
    volumes:
      - ./certs:/usr/share/kibana/config/certs:ro
    networks:
      esnet:
        ipv4_address: 10.0.0.14
    depends_on:
      - es-ingest

  # -------------------------------------------------
  # NGINX Reverse Proxy (TLS termination)
  # -------------------------------------------------
  nginx-proxy:
    image: nginx:1.27-alpine
    container_name: nginx-proxy
    ports:
      - "443:443"
    volumes:
      - ./nginx/conf.d:/etc/nginx/conf.d:ro
      - ./certs:/etc/nginx/certs:ro
    networks:
      esnet:
        ipv4_address: 10.0.0.40
    depends_on:
      - kibana

volumes:
  es-master-data:
  es-data-data:
  es-ingest-data:
```

> **Explanation of key sections**
> - **TLS certificates** are mounted from `./certs`. They will be generated in the next step.
> - **Bootstrap memory lock** prevents the JVM from swapping.
> - **Discovery seed hosts** use the container names; Docker’s internal DNS resolves them.
> - **Kibana** authenticates to Elasticsearch using the built‑in `elastic` user (password will be reset later).
> - **NGINX** terminates TLS for external browsers, forwarding traffic to Kibana over the internal network.

### 4.3 Generate a Private CA and Node Certificates

```bash
# Create a directory for certificates
mkdir -p elastic-siem/certs && cd elastic-siem/certs

# 1) Generate a self‑signed CA (valid for 10 years)
openssl genrsa -out ca.key 4096
openssl req -x509 -new -nodes -key ca.key -sha256 -days 3650 \
  -subj "/C=US/ST=California/L=SanFrancisco/O=DemoCorp/OU=Security/CN=DemoCA" \
  -out ca.crt

# 2) Helper function to generate a key+CSR+cert for a given hostname
generate_cert() {
  HOST=$1
  openssl genrsa -out ${HOST}.key 4096
  openssl req -new -key ${HOST}.key -subj "/C=US/ST=California/L=SanFrancisco/O=DemoCorp/OU=Security/CN=${HOST}" -out ${HOST}.csr
  openssl x509 -req -in ${HOST}.csr -CA ca.crt -CAkey ca.key -CAcreateserial \
    -out ${HOST}.crt -days 3650 -sha256 -extensions v3_req \
    -extfile <(printf "[v3_req]\nsubjectAltName=DNS:${HOST},IP:10.0.0.10")
}
# Generate certs for each Elasticsearch node (master, data, ingest) and Kibana
generate_cert es-master-01
generate_cert es-data-01
generate_cert es-ingest-01
generate_cert kibana

# 3) Verify the chain
openssl verify -CAfile ca.crt *.crt
```

> **Why the IP address is hard‑coded in `subjectAltName`?**  
> Docker’s internal DNS resolves the container name, but Kibana validates the certificate against the **IP** used in the `ELASTICSEARCH_HOSTS` variable (`https://es-ingest-01:9200`). Adding the IP prevents hostname verification errors.

### 4.4 Deploy the Elastic Stack

```bash
cd ~/elastic-siem
docker compose up -d
```

*Docker will pull ~2 GB of images and start the cluster. The first boot may take 2‑3 minutes while the master node forms the cluster.*

### 4.5 Secure the Built‑in `elastic` User

```bash
# Retrieve the temporary password from the master container logs
docker logs es-master 2>&1 | grep "password for the elastic superuser"

# Example output:
# 2026-11-30T12:34:56.789Z  INFO [node] ... password for the elastic superuser is abcdef1234567890

# Store it in a variable
ELASTIC_TEMP_PWD=$(docker logs es-master 2>&1 | grep -i "password for the elastic superuser" | awk '{print $NF}')

# Change the password (replace NEW_PASSWORD with a strong passphrase)
curl -k -u "elastic:${ELASTIC_TEMP_PWD}" \
  -X POST "https://10.0.0.12:9200/_security/user/elastic/_password" \
  -H "Content-Type: application/json" \
  -d '{"password":"NewStrongP@ssw0rd!"}'
```

> **Important:** The `-k` flag disables certificate verification because we are using a self‑signed CA. In production you would import the CA into the client trust store.

### 4.6 Install Beats on Log Sources

#### 4.6.1 Filebeat on Linux Application Server (`linux-app-01`)

```bash
# On the Linux source host
curl -L -O https://artifacts.elastic.co/downloads/beats/filebeat/filebeat-8.13.0-amd64.deb
sudo dpkg -i filebeat-8.13.0-amd64.deb

# Enable the system module (collects auth logs, syslog, kernel)
sudo filebeat modules enable system

# Configure the output (TLS to Logstash)
sudo tee /etc/filebeat/filebeat.yml > /dev/null <<'EOF'
filebeat.inputs:
- type: log
  enabled: true
  paths:
    - /var/log/*.log
  fields:
    host: linux-app-01
    environment: production

output.logstash:
  hosts: ["10.0.0.13:5044"]
  ssl.certificate_authorities: ["/etc/filebeat/certs/ca.crt"]
  ssl.certificate: "/etc/filebeat/certs/filebeat.crt"
  ssl.key: "/etc/filebeat/certs/filebeat.key"
EOF

# Copy the CA and generate a client cert for Filebeat
sudo mkdir -p /etc/filebeat/certs
sudo cp ~/elastic-siem/certs/ca.crt /etc/filebeat/certs/
sudo openssl genrsa -out /etc/filebeat/certs/filebeat.key 4096
sudo openssl req -new -key /etc/filebeat/certs/filebeat.key \
  -subj "/C=US/ST=California/L=SanFrancisco/O=DemoCorp/OU=Security/CN=filebeat.linux-app-01" \
  -out /etc/filebeat/certs/filebeat.csr
sudo openssl x509 -req -in /etc/filebeat/certs/filebeat.csr -CA /etc/filebeat/certs/ca.crt \
  -CAkey ~/elastic-siem/certs/ca.key -CAcreateserial -out /etc/filebeat/certs/filebeat.crt -days 3650 -sha256

# Start and enable Filebeat
sudo systemctl enable filebeat
sudo systemctl start filebeat
```

#### 4.6.2 Winlogbeat on Windows Server (`windows-app-01`)

1. Download the Windows zip from Elastic’s website.
2. Extract to `C:\Program Files\Winlogbeat`.
3. Edit `winlogbeat.yml`:

```yaml
winlogbeat.event_logs:
  - name: Application
    ignore_older: 72h
  - name: Security
    ignore_older: 72h
  - name: System
    ignore_older: 72h

output.logstash:
  hosts: ["10.0.0.13:5044"]
  ssl.certificate_authorities: ["C:\\Program Files\\Winlogbeat\\certs\\ca.crt"]
  ssl.certificate: ["C:\\Program Files\\Winlogbeat\\certs\\winlogbeat.crt"]
  ssl.key: ["C:\\Program Files\\Winlogbeat\\certs\\winlogbeat.key"]
```

4. Copy the same CA (`ca.crt`) and generate a client cert (`winlogbeat.crt/key`) using PowerShell:

```powershell
# PowerShell commands
$certPassword = ConvertTo-SecureString -String "P@ssw0rd!" -Force -AsPlainText
$ca = Get-PfxCertificate -FilePath "C:\certs\ca.pfx"
$cert = New-SelfSignedCertificate -DnsName "winlogbeat.windows-app-01" -CertStoreLocation Cert:\CurrentUser\My -KeyExportPolicy Exportable -Provider "Microsoft Enhanced RSA and AES Cryptographic Provider" -NotAfter (Get-Date).AddYears(10)
Export-PfxCertificate -Cert $cert -FilePath "C:\Program Files\Winlogbeat\certs\winlogbeat.pfx" -Password $certPassword
# Extract .crt and .key from the .pfx (use OpenSSL on a Linux workstation if needed)
```

5. Install as a Windows service:

```powershell
cd 'C:\Program Files\Winlogbeat'
.\install-service-winlogbeat.ps1
Start-Service winlogbeat
```

#### 4.6.3 Packetbeat on Application Server (Node.js)

```bash
# On linux-app-01 (or a dedicated host)
curl -L -O https://artifacts.elastic.co/downloads/beats/packetbeat/packetbeat-8.13.0-amd64.deb
sudo dpkg -i packetbeat-8.13.0-amd64.deb

# Enable the HTTP protocol analyzer (Node.js runs on port 3000)
sudo packetbeat modules enable http

sudo tee /etc/packetbeat/packetbeat.yml > /dev/null <<'EOF'
packetbeat.interfaces.device: any
packetbeat.protocols.http:
  ports: [3000, 80, 8080]
  send_request: true
  send_response: true

output.logstash:
  hosts: ["10.0.0.13:5044"]
  ssl.certificate_authorities: ["/etc/packetbeat/certs/ca.crt"]
  ssl.certificate: "/etc/packetbeat/certs/packetbeat.crt"
  ssl.key: "/etc/packetbeat/certs/packetbeat.key"
EOF

# Copy CA and generate client cert (same steps as Filebeat)
sudo mkdir -p /etc/packetbeat/certs
sudo cp ~/elastic-siem/certs/ca.crt /etc/packetbeat/certs/
sudo openssl genrsa -out /etc/packetbeat/certs/packetbeat.key 4096
sudo openssl req -new -key /etc/packetbeat/certs/packetbeat.key \
  -subj "/C=US/ST=California/L=SanFrancisco/O=DemoCorp/OU=Security/CN=packetbeat.linux-app-01" \
  -out /etc/packetbeat/certs/packetbeat.csr
sudo openssl x509 -req -in /etc/packetbeat/certs/packetbeat.csr -CA /etc/packetbeat/certs/ca.crt \
  -CAkey ~/elastic-siem/certs/ca.key -CAcreateserial -out /etc/packetbeat/certs/packetbeat.crt -days 3650 -sha256

sudo systemctl enable packetbeat
sudo systemctl start packetbeat
```

#### 4.6.4 Syslog Forwarding from pfSense (`fw-sim-01`)

On the pfSense GUI:

1. **System → Advanced → System Logs → Settings**  
   - Enable **Remote Syslog**.  
   - Set **Remote Syslog Servers** to `10.0.0.13` port `514` (UDP).  
   - Choose **Log All**.

2. **Firewall → NAT → Outbound** – ensure NAT rules allow outbound UDP 514.

3. **Create a Logstash UDP input** (see next section).

### 4.7 Logstash Pipeline Configuration

Create the directory `elastic-siem/logstash/pipeline` and add three pipeline files.

#### 4.7.1 `01-beats-input.conf`

```conf
input {
  beats {
    port => 5044
    ssl => true
    ssl_certificate => "/usr/share/logstash/config/certs/logstash.crt"
    ssl_key => "/usr/share/logstash/config/certs/logstash.key"
    ssl_certificate_authorities => ["/usr/share/logstash/config/certs/ca.crt"]
  }
}
```

#### 4.7.2 `02-syslog-udp.conf`

```conf
input {
  udp {
    port => 514
    codec => json
    type => "firewall"
  }
}
```

#### 4.7.3 `03-pipeline.conf`

```conf
filter {
  # ------------------------------
  # Common fields
  # ------------------------------
  if [host] {
    mutate { add_field => { "source_host" => "%{host}" } }
  }

  # ------------------------------
  # System module (Linux) – parse auth logs
  # ------------------------------
  if [fileset.module] == "system" {
    dissect {
      tokenizer => "%{timestamp} %{+timestamp} %{log.level} %{message}"
      field => "message"
      target_prefix => "system"
    }
    date {
      match => ["system.timestamp", "ISO8601"]
    }
  }

  # ------------------------------
  # Windows Event logs – normalize fields
  # ------------------------------
  if [type] == "winlogbeat" {
    mutate {
      rename => { "event.code" => "event_id" }
    }
    # Example: Detect failed logon (event_id 4625)
    if [event_id] == 4625 {
      mutate { add_tag => ["failed_logon"] }
    }
  }

  # ------------------------------
  # Firewall logs – simple JSON parsing
  # ------------------------------
  if [type] == "firewall" {
    # Assume pfSense sends JSON like {"src":"10.0.0.5","dst":"10.0.0.12","action":"block","proto":"TCP","dst_port":22}
    mutate { add_tag => ["firewall"] }
  }

  # ------------------------------
  # Enrichment – GeoIP (optional)
  # ------------------------------
  if [source_ip] {
    geoip {
      source => "source_ip"
      target => "geo"
      database => "/usr/share/GeoLite2-City.mmdb"
    }
  }
}

output {
  # Send to Elasticsearch (ingest node) with index per data type
  if [fileset.module] == "system" {
    elasticsearch {
      hosts => ["https://es-ingest-01:9200"]
      index => "logs-system-%{+YYYY.MM.dd}"
      user => "elastic"
      password => "NewStrongP@ssw0rd!"
      ssl_certificate_authorities => ["/usr/share/logstash/config/certs/ca.crt"]
    }
  } else if [type] == "winlogbeat" {
    elasticsearch {
      hosts => ["https://es-ingest-01:9200"]
      index => "logs-windows-%{+YYYY.MM.dd}"
      user => "elastic"
      password => "NewStrongP@ssw0rd!"
      ssl_certificate_authorities => ["/usr/share/logstash/config/certs/ca.crt"]
    }
  } else if [type] == "firewall" {
    elasticsearch {
      hosts => ["https://es-ingest-01:9200"]
      index => "logs-firewall-%{+YYYY.MM.dd}"
      user => "elastic"
      password => "NewStrongP@ssw0rd!"
      ssl_certificate_authorities => ["/usr/share/logstash/config/certs/ca.crt"]
    }
  } else {
    # Default catch‑all
    elasticsearch {
      hosts => ["https://es-ingest-01:9200"]
      index => "logs-misc-%{+YYYY.MM.dd}"
      user => "elastic"
      password => "NewStrongP@ssw0rd!"
      ssl_certificate_authorities => ["/usr/share/logstash/config/certs/ca.crt"]
    }
  }
}
```

> **Key points**
> - All Beats connections use **mutual TLS** (`ssl_certificate`, `ssl_key`, `ssl_certificate_authorities`).
> - The pipeline creates **separate indices** per source type, simplifying retention policies.
> - A **GeoIP** enrichment step is optional but demonstrates how to add context (install the GeoLite2 database on the Logstash container).

#### 4.7.4 Add Logstash TLS Certificates

```bash
# From the host where docker-compose lives
cd ~/elastic-siem/certs
# Re‑use the same CA; generate a Logstash server cert
openssl genrsa -out logstash.key 4096
openssl req -new -key logstash.key -subj "/C=US/ST=California/L=SanFrancisco/O=DemoCorp/OU=Security/CN=logstash" -out logstash.csr
openssl x509 -req -in logstash.csr -CA ca.crt -CAkey ca.key -CAcreateserial -out logstash.crt -days 3650 -sha256
# Copy to the Logstash config volume (already mounted)
cp logstash.* ~/elastic-siem/logstash/
```

### 4.8 Kibana Dashboard Creation (Manual Steps)

1. Open a browser and navigate to `https://<NGINX_IP>/` (e.g., `https://10.0.0.40`). Accept the self‑signed certificate warning.
2. Log in with:
   - **Username:** `elastic`
   - **Password:** `NewStrongP@ssw0rd!`
3. **Create an index pattern** for each log type:
   - `logs-system-*`
   - `logs-windows-*`
   - `logs-firewall-*`
4. **Discover** tab – verify that events appear from each source.
5. **Create visualizations**:
   - **Bar chart**: Top 10 source IPs with failed logins (`event_id:4625` tag `failed_logon`).
   - **Heat map**: GeoIP distribution of firewall blocks.
   - **Line chart**: Number of `sudo` executions per hour (parse from `/var/log/auth.log`).
6. **Combine visualizations** into a **Dashboard** named **“Security Operations Center (SOC) Overview”**.
7. **Save** the dashboard and set it as the default landing page for the `elastic` user (Management → Advanced Settings → `defaultRoute`).

### 4.9 Alerting with Watcher (or Open‑Source Alerting)

> **Watcher** is part of the Elastic License but free for the basic tier. If you prefer a fully OSS solution, replace the `watcher` sections with **Kibana Alerting** rules (the UI steps are similar).

Create a Watch that triggers on **> 5 failed Windows logon attempts from the same source IP within 10 minutes** and sends a Slack notification.

```json
PUT _watcher/watch/failed_windows_logon
{
  "trigger": {
    "schedule": { "interval": "5m" }
  },
  "input": {
    "search": {
      "request": {
        "indices": [ "logs-windows-*" ],
        "body": {
          "size": 0,
          "query": {
            "bool": {
              "filter": [
                { "term": { "tags": "failed_logon" } },
                { "range": { "@timestamp": { "gte": "now-10m" } } }
              ]
            }
          },
          "aggs": {
            "by_src_ip": {
              "terms": { "field": "source_ip", "size": 10 },
              "aggs": {
                "failed_count": { "value_count": { "field": "event_id" } }
              }
            }
          }
        }
      }
    }
  },
  "condition": {
    "script": {
      "source": """
        for (def bucket : ctx.payload.aggregations.by_src_ip.buckets) {
          if (bucket.failed_count.value > params.threshold) {
            ctx.metadata.triggered_ip = bucket.key;
            return true;
          }
        }
        return false;
      """,
      "lang": "painless",
      "params": { "threshold": 5 }
    }
  },
  "actions": {
    "slack_alert": {
      "throttle_period": "15m",
      "slack": {
        "message": {
          "to": ["#security-ops"],
          "text": "⚠️ *Multiple failed Windows logons* from IP {{ctx.metadata.triggered_ip}} ({{ctx.payload.aggregations.by_src_ip.buckets.size}} sources) in the last 10 minutes."
        }
      }
    },
    "email_alert": {
      "email": {
        "to": "soc@example.com",
        "subject": "Failed Windows Logon Alert",
        "body": "Detected {{ctx.payload.aggregations.by_src_ip.buckets.size}} source IPs with >5 failed logons each. Check Kibana dashboard for details."
      }
    }
  }
}
```

> **Explanation**
> - The watch runs every **5 minutes**.
> - It aggregates failed logon events per source IP over the last **10 minutes**.
> - If any IP exceeds the **threshold** (5 attempts), a Slack message and an email are sent.
> - `throttle_period` prevents spamming the same IP more than once per 15 minutes.

**Activate the watch**

```bash
curl -k -u "elastic:NewStrongP@ssw0rd!" -X POST "https://10.0.0.12: