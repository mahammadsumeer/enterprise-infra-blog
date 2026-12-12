---
title: "Ethical Hacking Lab: Crafting Phishing Emails and Simulating User Clicks with GoPhish"
date: "2026-12-12"
draft: false
tags: ["Ethical Hacking", "Beginner", "Hands-On Lab"]
categories: ["Ethical Hacking"]
---

## 1. Lab Objective & Free Open-Source Prerequisites

### 1.1 Lab Objective
The purpose of this hands‑on lab is to give security engineers, red‑team members, and security‑awareness trainers a **complete, production‑grade workflow** for:

1. **Deploying GoPhish** – an open‑source phishing framework – in a containerised, isolated environment.
2. **Designing a realistic phishing campaign** (email template, landing page, credential capture).
3. **Simulating user interaction** by programmatically “clicking” the malicious link and submitting credentials, thereby demonstrating the end‑to‑end attack chain without compromising real users.
4. **Collecting telemetry**, analysing campaign results, and applying **hardening controls** that would be required for a production deployment (TLS, network segmentation, logging, rate‑limiting, etc.).

By the end of the lab you will have a reproducible, version‑controlled repository that can be reused for internal awareness programs, security‑testing pipelines, or as a teaching aid for SOC analysts.

### 1.2 Free Open‑Source Prerequisites
| Component | Version (minimum) | Why it’s needed | Installation notes |
|-----------|-------------------|----------------|--------------------|
| **Docker Engine** | 24.0+ | Provides isolated containers for GoPhish, PostgreSQL, and a mock SMTP server. | `curl -fsSL https://get.docker.com | sh` (Linux) or Docker Desktop (Win/macOS). |
| **Docker Compose** | v2.20+ | Orchestrates multi‑container stack with a single `docker-compose.yml`. | Included with Docker Desktop; on Linux run `sudo apt-get install docker-compose-plugin`. |
| **GoPhish** | 0.12.0 (latest) | Core phishing framework. | Pulled automatically via Docker image `gophish/gophish`. |
| **PostgreSQL** | 15 | Persistent storage for GoPhish data (campaigns, results). | Official Docker image `postgres:15`. |
| **MailHog** | 1.0.1 | Lightweight SMTP sink that captures outbound mail for inspection without sending to the internet. | Docker image `mailhog/mailhog`. |
| **cURL** | 7.88+ | Used to simulate user clicks and credential submission. | Pre‑installed on most *nix; install via package manager if missing. |
| **jq** | 1.6+ | JSON processor for parsing API responses. | `sudo apt-get install jq` (Debian/Ubuntu). |
| **Git** | 2.40+ | Version‑control for lab artefacts. | `sudo apt-get install git`. |
| **OpenSSL** | 3.0+ | Generates self‑signed certificates for TLS termination. | `sudo apt-get install openssl`. |
| **Python 3.11** (optional) | 3.11+ | For optional script that automates “user click” simulation. | `sudo apt-get install python3 python3-pip`. |

> **Note:** All components are free, open‑source, and can be run on a single‑node VM (minimum 4 vCPU, 8 GB RAM, 50 GB SSD). For a more realistic enterprise scenario we will later place the containers on separate VLANs using Docker’s macvlan driver – see the topology diagram in the next section.

---

## 2. Enterprise Architecture Topology

The following diagram illustrates a **segmented, zero‑trust network** that isolates the phishing infrastructure from production assets while still allowing controlled interaction for the lab.

```mermaid
graph TD
    subgraph "User Zone"
        U["User Workstation (Windows 10)"]
    end

    subgraph "Attacker Zone"
        A["Attacker VM (Kali Linux)"]
        G["GoPhish Server (Docker Host)"]
        DB["PostgreSQL DB (Docker)"]
        MH["MailHog SMTP (Docker)"]
        LB["Landing Page (NGINX)"]
    end

    subgraph "Network Services"
        FW["Firewall (IPTables)"]
        DNS["Internal DNS (CoreDNS)"]
    end

    subgraph "Logging & SIEM"
        LS["Logstash"]
        ES["Elasticsearch"]
        Kib["Kibana"]
    end

    U -->|HTTPS (phish.example.com)| G
    A -->|HTTPS (phish.example.com)| G
    G -->|SQL| DB
    G -->|SMTP| MH
    G -->|HTTP| LB
    G -->|Syslog| LS
    LS -->|Forward| ES
    ES -->|Dashboard| Kib
    FW -->|Allow 443/80| G
    FW -->|Allow 25| MH
    DNS -->|Resolve phish.example.com| G
    DNS -->|Resolve internal services| LS
```

**Key points of the topology**

* **Segmentation** – The *Attacker Zone* runs on a dedicated Docker host that is placed behind a host‑based firewall (`iptables`). Only required ports (443, 80, 25) are opened.
* **TLS termination** – NGINX (`LB`) terminates TLS using a self‑signed certificate generated in the lab. In production you would replace this with a certificate from an internal PKI.
* **Logging pipeline** – All GoPhish logs are shipped via syslog to Logstash, indexed in Elasticsearch, and visualised in Kibana. This mirrors a typical SOC pipeline.
* **SMTP sink** – MailHog captures outbound phishing emails, allowing us to verify payloads without spamming real users.
* **DNS** – CoreDNS resolves `phish.example.com` to the GoPhish container’s IP, mimicking an internal domain that would be used in a targeted campaign.

---

## 3. Addressing & Resource Inventory Table

| Resource | Hostname / Container Name | IP Address (Docker network `phish_net`) | MAC Address | Purpose |
|----------|---------------------------|------------------------------------------|-------------|---------|
| Docker Host (GoPhish) | `gophish-host` | 172.20.0.10 | 02:42:ac:14:00:0a | Runs GoPhish, NGINX, PostgreSQL, MailHog |
| GoPhish App | `gophish_app` | 172.20.0.11 | 02:42:ac:14:00:0b | Web UI (port 3333) and phishing server (port 80/443) |
| PostgreSQL DB | `gophish_db` | 172.20.0.12 | 02:42:ac:14:00:0c | Persistent storage for campaigns |
| MailHog SMTP | `mailhog` | 172.20.0.13 | 02:42:ac:14:00:0d | Captures outbound emails |
| NGINX Landing Page | `nginx_lp` | 172.20.0.14 | 02:42:ac:14:00:0e | Serves credential‑capture page |
| CoreDNS | `coredns` | 172.20.0.15 | 02:42:ac:14:00:0f | Internal DNS for `phish.example.com` |
| Attacker VM | `kali-attacker` | 192.168.100.20 (external) | 00:0c:29:4f:8e:7a | Generates phishing payload, simulates clicks |
| User Workstation | `win10-user` | 192.168.100.30 (external) | 00:15:5d:4a:3b:2c | Optional – used to demonstrate real‑world click |

All containers share the custom Docker bridge network `phish_net` (subnet `172.20.0.0/24`). The host’s firewall only permits inbound traffic on ports **80**, **443**, and **3333** from the `192.168.100.0/24` subnet.

---

## 4. Step‑by‑Step Configuration

> **All commands are copy‑paste ready.** Inline comments (`#`) explain each step.  
> The lab assumes you are operating on a Linux host with `sudo` privileges.

### 4.1 Create Project Directory & Initialise Git

```bash
# Create a dedicated folder for the lab
mkdir -p ~/gophish-lab && cd ~/gophish-lab

# Initialise a Git repository to version‑control the artefacts
git init
git commit --allow-empty -m "Initial commit – lab scaffold"
```

### 4.2 Generate Self‑Signed TLS Certificate

```bash
# Create a folder for TLS assets
mkdir -p tls && cd tls

# Generate a private key (2048‑bit RSA)
openssl genrsa -out phish.key 2048

# Generate a CSR with CN=phish.example.com
openssl req -new -key phish.key -out phish.csr -subj "/C=US/ST=California/L=San Francisco/O=Acme Corp/OU=Security/CN=phish.example.com"

# Self‑sign the certificate (valid for 2 years)
openssl x509 -req -days 730 -in phish.csr -signkey phish.key -out phish.crt

# Verify the certificate
openssl x509 -in phish.crt -text -noout | grep "Subject:"
cd ..
```

### 4.3 Docker Compose File (`docker-compose.yml`)

Create the file with the exact content below. It defines the entire stack, attaches the TLS cert to NGINX, and configures environment variables for GoPhish.

```yaml
version: "3.9"

networks:
  phish_net:
    driver: bridge
    ipam:
      config:
        - subnet: 172.20.0.0/24

services:
  # PostgreSQL – persistent storage for GoPhish
  db:
    image: postgres:15
    container_name: gophish_db
    restart: unless-stopped
    environment:
      POSTGRES_USER: gophish
      POSTGRES_PASSWORD: StrongP@ssw0rd!
      POSTGRES_DB: gophish
    volumes:
      - db_data:/var/lib/postgresql/data
    networks:
      phish_net:
        ipv4_address: 172.20.0.12

  # MailHog – SMTP sink for captured phishing emails
  mailhog:
    image: mailhog/mailhog
    container_name: mailhog
    restart: unless-stopped
    ports:
      - "8025:8025"   # UI
      - "1025:1025"   # SMTP
    networks:
      phish_net:
        ipv4_address: 172.20.0.13

  # NGINX – serves the credential‑capture landing page over TLS
  nginx:
    image: nginx:alpine
    container_name: nginx_lp
    restart: unless-stopped
    ports:
      - "443:443"
      - "80:80"
    volumes:
      - ./nginx/conf.d:/etc/nginx/conf.d:ro
      - ./nginx/html:/usr/share/nginx/html:ro
      - ./tls:/etc/nginx/certs:ro
    depends_on:
      - db
    networks:
      phish_net:
        ipv4_address: 172.20.0.14

  # GoPhish – core phishing framework
  gophish:
    image: gophish/gophish:latest
    container_name: gophish_app
    restart: unless-stopped
    ports:
      - "3333:3333"   # Admin UI (restricted later)
    environment:
      - GPHISH_DB_HOST=db
      - GPHISH_DB_PORT=5432
      - GPHISH_DB_USER=gophish
      - GPHISH_DB_PASSWORD=StrongP@ssw0rd!
      - GPHISH_DB_NAME=gophish
      - GPHISH_SMTP_HOST=mailhog
      - GPHISH_SMTP_PORT=1025
      - GPHISH_SMTP_FROM=phish@example.com
    volumes:
      - ./gophish:/opt/gophish
    depends_on:
      - db
      - mailhog
    networks:
      phish_net:
        ipv4_address: 172.20.0.11

volumes:
  db_data:
```

> **Explanation of critical sections**
> * **TLS** – NGINX mounts `./tls` where we placed `phish.crt` and `phish.key`. The NGINX config (see next step) references these files.
> * **Database credentials** – Hard‑coded for the lab; in production move them to Docker secrets or a vault.
> * **Port exposure** – Only the admin UI (`3333`) is exposed on the host for initial configuration; later we will restrict it to localhost.

### 4.4 NGINX Configuration (`nginx/conf.d/default.conf`)

```nginx
server {
    listen 80;
    server_name phish.example.com;
    return 301 https://$host$request_uri;
}

server {
    listen 443 ssl;
    server_name phish.example.com;

    ssl_certificate /etc/nginx/certs/phish.crt;
    ssl_certificate_key /etc/nginx/certs/phish.key;
    ssl_protocols TLSv1.2 TLSv1.3;
    ssl_ciphers HIGH:!aNULL:!MD5;

    root /usr/share/nginx/html;
    index index.html;

    # Simple credential capture page
    location / {
        try_files $uri $uri/ =404;
    }

    # Optional: log all POST data to a file for forensic review
    location /login {
        proxy_pass http://127.0.0.1:8080; # placeholder – not used in this lab
    }
}
```

### 4.5 Landing Page HTML (`nginx/html/index.html`)

```html
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <title>Acme Corp – Secure Sign‑In</title>
    <style>
        body {font-family:Arial,Helvetica,sans-serif;background:#f2f2f2;margin:0;padding:0;}
        .container {max-width:400px;margin:100px auto;background:#fff;padding:30px;border-radius:8px;box-shadow:0 2px 4px rgba(0,0,0,.1);}
        input {width:100%;padding:10px;margin:10px 0;border:1px solid #ccc;border-radius:4px;}
        button {background:#0078d4;color:#fff;padding:10px;border:none;border-radius:4px;width:100%;}
    </style>
</head>
<body>
<div class="container">
    <h2>Acme Corp – Sign In</h2>
    <form method="POST" action="/login">
        <input type="email" name="email" placeholder="Corporate Email" required>
        <input type="password" name="password" placeholder="Password" required>
        <button type="submit">Sign In</button>
    </form>
</div>
</body>
</html>
```

> **Note:** The form posts to `/login`. In a real campaign you would point this to a backend that stores credentials. For the lab we will capture the POST request using `tcpdump` on the NGINX container.

### 4.6 CoreDNS Configuration (`coredns/Corefile`)

```coredns
.:53 {
    forward . 8.8.8.8
    log
    errors
}

phish.example.com:53 {
    hosts {
        172.20.0.11 phish.example.com
        fallthrough
    }
    log
    errors
}
```

Create a Docker service for CoreDNS (optional, but demonstrates internal DNS).

```yaml
  coredns:
    image: coredns/coredns:latest
    container_name: coredns
    restart: unless-stopped
    volumes:
      - ./coredns/Corefile:/Corefile
    ports:
      - "53:53/udp"
    networks:
      phish_net:
        ipv4_address: 172.20.0.15
```

Add the `coredns` service to the `docker-compose.yml` under `services:` (indentation matters).  

### 4.7 Bring Up the Stack

```bash
# Pull all images and start containers in detached mode
docker compose up -d --pull always

# Verify that all containers are healthy
docker compose ps
```

You should see something like:

```
NAME                COMMAND                  SERVICE          STATUS          PORTS
gophish_app         "/opt/gophish/goph..."   gophish          running         0.0.0.0:3333->3333/tcp
gophish_db          "docker-entrypoint.s…"   db               running         5432/tcp
mailhog             "MailHog"                mailhog          running         0.0.0.0:8025->8025/tcp, 0.0.0.0:1025->1025/tcp
nginx_lp            "nginx -g daemon of…"    nginx            running         0.0.0.0:80->80/tcp, 0.0.0.0:443->443/tcp
coredns             "/coredns -conf /Cor…"   coredns          running         53/udp
```

### 4.8 Initial GoPhish Admin Setup

1. Open a browser on the host (or via SSH tunnel) and navigate to `https://localhost:3333`.  
2. Accept the self‑signed certificate warning.  
3. Default credentials are `admin:gophish`. **Change the password immediately**:

   - Click **Settings → Users → Edit** (admin user).  
   - Set a strong password (e.g., `P@ssw0rd!2026`).  

4. Update the **Site URL** under **Settings → Server** to `https://phish.example.com`. This ensures all generated links use the correct domain.

### 4.9 Create a Phishing Template

In the GoPhish UI:

1. **Templates → New Template**  
   - **Name:** `Acme Secure Login`  
   - **Subject:** `Important: Update Your Acme Corp Credentials`  
   - **HTML Body:**  

```html
<p>Dear {{.FirstName}},</p>
<p>Our security team has detected unusual activity on your Acme Corp account. Please verify your credentials by clicking the link below:</p>
<p><a href="{{.URL}}">Verify Account</a></p>
<p>If you did not request this, please ignore this email.</p>
<p>Regards,<br/>Acme IT Security</p>
```

2. **Save** the template.

### 4.10 Create a Landing Page (Campaign Page)

1. **Pages → New Page**  
   - **Name:** `Acme Login Page`  
   - **URL:** `https://phish.example.com` (auto‑filled)  
   - **HTML:** Use the `index.html` we placed in the NGINX volume.  
   - **Redirect URL (optional):** `https://www.acme.com` (after successful credential capture).  

2. **Save**.

### 4.11 Create a Target Group

Since this is a lab, we’ll use a single synthetic target.

1. **Groups → New Group**  
   - **Name:** `Lab Victims`  
   - **CSV Upload:** Create a local file `victims.csv`:

```csv
first_name,last_name,email
Alice,Smith,alice.smith@example.com
Bob,Jones,bob.jones@example.com
```

2. **Import** the CSV.

### 4.12 Launch the Campaign

1. **Campaigns → New Campaign**  
   - **Name:** `Lab Phishing – Credential Harvest`  
   - **Template:** `Acme Secure Login`  
   - **Page:** `Acme Login Page`  
   - **Group:** `Lab Victims`  
   - **Launch Options:**  
     - **Launch Date:** *Now*  
     - **Send Rate:** `1/min` (slow enough for observation)  

2. Click **Launch**.  

GoPhish will now send two emails to the MailHog SMTP sink.  

### 4.13 Verify Email Delivery in MailHog

```bash
# Open MailHog UI (no auth) on host
xdg-open http://localhost:8025
```

You should see two messages with the subject *Important: Update Your Acme Corp Credentials*. Click one to view the raw HTML – the link should resolve to `https://phish.example.com`.

### 4.14 Simulate a User Click (Automated)

We will use `curl` to mimic a user clicking the link and submitting credentials.

```bash
# Step 1 – Retrieve the phishing email from MailHog via its API
EMAIL_ID=$(curl -s http://localhost:8025/api/v2/messages | jq -r '.items[0].ID')
echo "Email ID: $EMAIL_ID"

# Step 2 – Extract the first URL from the email body
PHISH_URL=$(curl -s http://localhost:8025/api/v2/messages/$EMAIL_ID | \
            jq -r '.MIME.Body' | grep -oE 'https://[^"]+' | head -n1)
echo "Phish URL: $PHISH_URL"

# Step 3 – Simulate a browser GET request (follow redirects)
curl -k -L -c cookies.txt "$PHISH_URL" -o /dev/null
echo "GET request simulated, cookies saved to cookies.txt"

# Step 4 – Submit fake credentials via POST (mimic form submission)
curl -k -X POST "$PHISH_URL/login" \
     -b cookies.txt \
     -d "email=alice.smith@example.com&password=SuperSecret123!" \
     -H "Content-Type: application/x-www-form-urlencoded" \
     -o /dev/null
echo "POSTed credentials."
```

**Explanation of each line**

* `-k` – ignore self‑signed TLS warnings.  
* `-c cookies.txt` – store session cookies (some GoPhish landing pages set a tracking cookie).  
* `-L` – follow any HTTP 301/302 redirects (our NGINX config forces HTTPS).  

### 4.15 Capture the Credential POST with `tcpdump`

```bash
# Exec into the NGINX container
docker exec -it nginx_lp /bin/sh

# Inside the container, start tcpdump on eth0 for POST /login
apk add --no-cache tcpdump   # Alpine package manager
tcpdump -i eth0 -nn -s 0 -w /tmp/login.pcap 'tcp port 443 and (((ip[2:2] - ((ip[0]&0xf)<<2)) - ((tcp[12]>>4)&0xf)) != 0)'

# In another terminal, repeat the POST step from 4.14 (or just wait for it)
# After the POST, stop tcpdump with Ctrl‑C

# Exit container, then extract the payload
docker cp nginx_lp:/tmp/login.pcap ./login.pcap
# Use tshark to decode (install tshark on host)
tshark -r login.pcap -Y http.request.method=="POST" -T fields -e http.file_data
```

You should see the raw form data:

```
email=alice.smith%40example.com&password=SuperSecret123%21
```

### 4.16 View Campaign Results in GoPhish UI

Navigate back to `https://localhost:3333`, open **Campaigns → Lab Phishing – Credential Harvest**. The dashboard will show:

| Metric | Value |
|--------|-------|
| Emails Sent | 2 |
| Emails Opened | 2 |
| Links Clicked | 1 |
| Credentials Submitted | 1 |
| Unique IPs | 1 (the attacker VM) |

Click the **Results** tab to see the captured email and password in clear text (stored in the GoPhish DB).

---

## 5. Verification & Troubleshooting Commands

Below is a curated list of commands you can run at any point to verify that each component is healthy. Expected outputs are shown for a correctly configured lab.

### 5.1 Container Health Checks

```bash
docker compose ps
```

**Expected output (excerpt):**

```
NAME                COMMAND                  SERVICE          STATUS          PORTS
gophish_app         "/opt/gophish/goph..."   gophish          running         0.0.0.0:3333->3333/tcp
gophish_db          "docker-entrypoint.s…"   db               running         5432/tcp
mailhog             "MailHog"                mailhog          running         0.0.0.0:8025->8025/tcp, 0.0.0.0:1025->1025/tcp
nginx_lp            "nginx -g daemon of…"    nginx            running         0.0.0.0:80->80/tcp, 0.0.0.0:443->443/tcp
coredns             "/coredns -conf /Cor…"   coredns         running         53/udp
```

### 5.2 Database Connectivity Test

```bash
docker exec -it gophish_db pg_isready -U gophish -d gophish
```

**Expected output:**

```
/var/run/postgresql:5432 - accepting connections
```

### 5.3 NGINX TLS Verification

```bash
openssl s_client -connect localhost:443 -servername phish.example.com -showcerts </dev/null 2>/dev/null | openssl x509 -noout -subject -dates
```

**Expected output:**

```
subject=CN = phish.example.com
notBefore=Oct 12 12:00:00 2026 GMT
notAfter=Oct 12 12:00:00 2028 GMT
```

### 5.4 GoPhish API Health Check

```bash
curl -k -s -u admin:P@ssw0rd!2026 https://localhost:3333/api/campaigns | jq '.count'
```

**Expected output:** `2` (the number of campaigns you have created).

### 5.5 MailHog API Email Count

```bash
curl -s http://localhost:8025/api/v2/messages | jq '.total'
```

**Expected output:** `2`

### 5.6 DNS Resolution Test

```bash
dig @127.0.0.1 -p 53 phish.example.com +short
```

**Expected output:** `172.20.0.11`

If you get `NXDOMAIN` or no answer, verify that the CoreDNS container is running and that the host’s `/etc/resolv.conf` points to `127.0.0.1` (or use `docker exec coredns dig phish.example.com`).

### 5.7 Common Failure Scenarios & Fixes

| Symptom | Likely Cause | Fix |
|---------|--------------|-----|
| `curl: (60) SSL certificate problem` | Self‑signed cert not trusted | Add `-k` flag or import the cert into the host trust store (`sudo cp tls/phish.crt /usr/local/share/ca-certificates/ && sudo update-ca-certificates`). |
| No emails appear in MailHog UI | GoPhish SMTP settings incorrect | Verify `GPHISH_SMTP_HOST` and `GPHISH_SMTP_PORT` env vars; ensure MailHog container is reachable (`docker exec gophish_app ping -c 3 mailhog`). |
| Campaign shows 0 clicks | NGINX not reachable via HTTPS | Confirm that `phish.example.com` resolves to `172.20.0.11` and that port 443 is open on the host firewall (`sudo iptables -L -n`). |
| Credential POST not captured | `tcpdump` filter too strict | Use a broader filter: `tcpdump -i eth0 -nn -s 0 -w /tmp/login.pcap 'port 443'`. |
| GoPhish UI returns 502 Bad Gateway | Database container not ready | Restart stack with `docker compose up -d --force-recreate`. |
| CoreDNS returns SERVFAIL | CoreDNS config syntax error | Validate `Corefile` with `coredns -conf /Corefile -dns.port 53 -log`. |

---

## 6. Security Hardening & Production Best Practices

While the lab intentionally uses permissive defaults (self‑signed certs, open SMTP sink), a production deployment must address **confidentiality, integrity, availability, and auditability**. Below is a checklist that can be applied directly to the Docker‑Compose stack.

### 6.1 Network Segmentation & Zero‑Trust

| Action | Implementation |
|--------|----------------|
| **Separate management plane** | Deploy GoPhish UI (`:3333`) on an internal VLAN reachable only from a bastion host. Add `network_mode: "bridge"` and a dedicated `admin_net` network. |
| **Restrict inter‑container traffic** | Use Docker’s `internal: true` flag for the `phish_net` and create explicit `depends_on` only where needed. |
| **Micro‑segmentation** | Apply `iptables` rules on the Docker host to limit outbound traffic from the GoPhish container to only the SMTP sink and the landing page. Example: `iptables -A DOCKER-USER -s 172.20.0.11 -p tcp --dport 25 -j ACCEPT`. |

### 6.2 TLS & Certificate Management

1. **Replace self‑signed certs** with certificates issued by an internal PKI (e.g., HashiCorp Vault PKI or Microsoft AD CS).  
2. **Enforce TLS 1.2+** – modify NGINX `ssl_protocols` to `TLSv1.2 TLSv1.3`.  
3. **Enable HSTS** – add `add_header Strict-Transport-Security "max-age=31536000; includeSubDomains" always;` to NGINX config.  
4. **OCSP Stapling** – `ssl_stapling on; ssl_stapling_verify on;` (requires a trusted CA).

### 6.3 Credential Storage & Data Retention

| Concern | Mitigation |
|---------|------------|
| **Plain‑text passwords** stored in GoPhish DB | Enable **encryption at rest** for PostgreSQL (`pgcrypto` extension) and store passwords as salted hashes. |
| **Long‑term retention** of harvested credentials | Implement a **retention policy** (e.g., 30 days) via a scheduled `DELETE FROM credentials WHERE created_at < now() - interval '30 days';`. |
| **Regulatory compliance** (GDPR, HIPAA) | Anonymise email addresses after analysis, and ensure audit logs are immutable (write‑once storage). |

### 6.4 Logging, Monitoring, and Alerting

1. **Syslog Forwarding** – In `gophish` container, set `GPHISH_LOG_LEVEL=info` and configure `rsyslog` to forward to a central SIEM.  
2. **ELK Stack Integration** – Already present in the topology; fine‑tune Logstash pipelines to parse GoPhish JSON logs. Example Logstash filter:

```ruby
filter {
  json {
    source => "message"
    target => "gophish"
  }
  date {
    match => ["gophish.timestamp", "ISO8601"]
  }
}
```

3. **Alerting** – Create a Kibana Watcher that triggers when **>5 credentials** are captured within 10 minutes, sending a Slack webhook to the SOC channel.

### 6.5 Rate‑Limiting & Abuse Prevention

Add the following snippet to the NGINX `server` block to limit the number of POST attempts per IP:

```nginx
limit_req_zone $binary_remote_addr zone=login:10m rate=5r/m;

server {
    ...
    location /login {
        limit_req zone=login burst=10 nodelay;
        proxy_pass http://127.0.0.1:8080;
    }
}
```

This caps credential submissions to **5 per minute** per source IP, mitigating credential‑stuffing attacks.

### 6.6 Container Hardening

| Hardening Technique | Docker‑Compose Example |
|---------------------|------------------------|
| **Read‑only filesystem** | `read_only: true` under each service (except DB). |
| **Drop unnecessary capabilities** | `cap_drop: ["ALL"]` for NGINX and GoPhish containers. |
| **User namespace mapping** | Run containers as non‑root: `user: "1000:1000"` (UID/GID of a non‑privileged host user). |
| **Resource limits** | `mem_limit: 512m`, `cpus: "1.0"` to prevent DoS. |
| **Healthchecks** | Add `healthcheck:` sections to each service to auto‑restart on failure. |

Example for GoPhish:

```yaml
  gophish:
    ...
    read_only: true
    cap_drop:
      - ALL
    user: "1000:1000"
    mem_limit: 512m
    cpus: "1.0"
    healthcheck:
      test: ["CMD", "curl", "-f", "http://localhost:3333"]
      interval: 30s
      timeout: 10s
      retries: 3
```

### 6.7 Secrets Management

Replace hard‑coded passwords with Docker secrets:

```bash
# Create secrets
echo "StrongP@ssw0rd!" | docker secret create gophish_db_password -
echo "P@ssw0rd!2026" | docker secret create gophish_admin_pass -

# Reference in compose
services:
  db:
    secrets:
      - gophish_db_password
  gophish:
    secrets:
      - gophish_admin_pass
secrets:
  gophish_db_password:
    external: true
  gophish_admin_pass:
    external: true
```

Inside the container, secrets appear at `/run/secrets/<name>` and can be read by the application at startup.

### 6.8 Incident Response Playbook (Brief)

1. **Detect** – SIEM alerts on a surge of credential submissions.  
2. **Contain** – Block the source IP on the firewall (`iptables -I INPUT -s <attacker_ip> -j DROP`).  
3. **Eradicate** – Shut down the GoPhish container (`docker compose stop gophish`).  
4. **Recover** – Rotate all compromised credentials, re‑issue TLS certs, and restore the DB from a clean backup.  
5. **Post‑mortem** – Review logs, update rate‑limits, and improve user awareness training.

---

## 7. Clean‑Up & Lab Reset

When you have finished the lab, you can safely tear down the environment and optionally preserve the data for future runs.

```bash
# Stop and remove containers, networks, and volumes
docker compose down -v --remove-orphans

# Optionally delete the Git history (if you want a fresh start)
rm -rf .git
git init
git commit --allow-empty -m "Lab reset – fresh start"
```

If you wish to keep the PostgreSQL data for later analysis:

```bash
docker cp gophish_db:/var/lib/postgresql/data ./db_backup
```

You can later restore it with:

```bash
docker cp ./db_backup gophish_db:/var/lib/postgresql/data
docker compose up -d db
```

---

## 8. Extending the Lab

| Extension | Description | Additional Tools |
|-----------|-------------|------------------|
| **Multi‑Stage Phishing** | Chain a credential‑stealing page to a second-stage payload (e.g., malicious macro). | `Office365 Ph