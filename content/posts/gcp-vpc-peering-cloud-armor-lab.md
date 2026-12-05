---
title: "GCP Lab: VPC Peering with Cloud Armor Security Policies for Web Apps"
date: "2026-12-05"
draft: false
tags: ["GCP", "Intermediate", "Hands-On Lab"]
categories: ["GCP"]
---

## 1. Lab Objective & Free Open-Source Prerequisites

### 1.1 Lab Objective
The purpose of this hands‑on lab is to build a **production‑grade, multi‑project network architecture** on Google Cloud Platform (GCP) that demonstrates:

1. **VPC Peering** between two isolated projects – one hosting a public‑facing web tier (Project `web‑frontend`) and the other hosting a private API tier (Project `backend‑services`).
2. **Google Cloud Armor** security policies applied to the external HTTP(S) Load Balancer protecting the web tier, with custom rule sets that mitigate OWASP Top‑10 threats, rate‑limit abusive clients, and enforce geo‑based allow‑lists.
3. **IAM least‑privilege** bindings for service accounts that drive the automation, ensuring that the lab reflects real‑world governance.
4. **Observability** via Cloud Logging, Cloud Monitoring dashboards, and VPC Flow Logs to illustrate how security events are captured and correlated.

By the end of the lab you will have a reproducible Terraform module (open‑source) that can be version‑controlled, CI/CD‑tested, and promoted through dev → staging → prod environments.

### 1.2 Free Open‑Source Prerequisites
| Category | Tool | License | Why it’s needed |
|----------|------|---------|-----------------|
| IaC | **Terraform (v1.8+)** | MPL‑2.0 | Declarative provisioning of GCP resources, state management, and modular reuse. |
| CI/CD | **GitHub Actions** | MIT | Automates `terraform init/apply` on push, demonstrates GitOps workflow. |
| Monitoring | **Prometheus + Grafana** (optional) | Apache‑2.0 / AGPL‑3.0 | Shows how to scrape Cloud Monitoring metrics via the GCP Prometheus sidecar. |
| CLI | **Google Cloud SDK (gcloud) 470.0.0+** | Apache‑2.0 | Direct interaction with GCP for quick validation and troubleshooting. |
| Container Runtime | **Docker** | Apache‑2.0 | Builds custom container images for the sample web app and API service. |
| Code Editor | **VS Code** (or any IDE) | MIT | Syntax highlighting for Terraform, YAML, and Bash scripts. |
| Browser | **Google Chrome/Firefox** | – | Access to Cloud Console, Cloud Shell, and the deployed web UI. |

> **Note:** All tools listed above are freely available for personal or commercial use. The lab does **not** require any paid third‑party software; only a GCP billing account with the **Free Tier** enabled (the resources used stay well within the $300 90‑day trial limits).

---

## 2. Enterprise Architecture Topology

The diagram below visualises the logical flow of traffic, security controls, and the separation of duties across two GCP projects.

```mermaid
graph LR
    subgraph "Project: web-frontend"
        A["Client (Browser)"] --> B["External HTTP(S) LB"]
        B --> C["Cloud Armor Policy"]
        C --> D["Managed Instance Group (Web VM)"]
        D --> E["Cloud NAT"]
        E --> F["VPC (web‑vpc)"]
    end

    subgraph "Project: backend-services"
        G["VPC (backend‑vpc)"] --> H["Private Service Connect (PSC) Endpoint"]
        H --> I["Cloud Run (API)"]
        I --> J["Cloud SQL (PostgreSQL)"]
    end

    F -- Peering --> G
    D -- Outbound API Calls --> H
    style A fill:#f9f,stroke:#333,stroke-width:2px
    style B fill:#bbf,stroke:#333,stroke-width:2px
    style C fill:#ffb,stroke:#333,stroke-width:2px
    style D fill:#bfb,stroke:#333,stroke-width:2px
    style E fill:#ddf,stroke:#333,stroke-width:2px
    style F fill:#cce,stroke:#333,stroke-width:2px
    style G fill:#cce,stroke:#333,stroke-width:2px
    style H fill:#ffb,stroke:#333,stroke-width:2px
    style I fill:#bfb,stroke:#333,stroke-width:2px
    style J fill:#fdd,stroke:#333,stroke-width:2px
```

**Key points illustrated:**

* **Isolation** – `web‑frontend` and `backend‑services` reside in separate GCP projects, each with its own VPC (`web‑vpc` and `backend‑vpc`).  
* **VPC Peering** – Enables private IP connectivity without traversing the public internet.  
* **Cloud Armor** – Enforced at the edge (before the load balancer forwards traffic).  
* **Private Service Connect** – Provides a secure, private endpoint for the web tier to invoke the API tier.  
* **Cloud NAT** – Guarantees outbound internet access for the web VMs without exposing their private IPs.  

---

## 3. Addressing & Resource Inventory Table

| Resource | Project | Region | CIDR Block | Purpose |
|----------|---------|--------|------------|---------|
| `web-vpc` | `web-frontend` | `us-central1` | `10.10.0.0/16` | Hosts the public web tier, Cloud NAT, and load balancer subnet. |
| `backend-vpc` | `backend-services` | `us-central1` | `10.20.0.0/16` | Hosts the private API tier, Cloud Run, and Cloud SQL. |
| `web-subnet` | `web-frontend` | `us-central1-a` | `10.10.1.0/24` | MIG instances and internal services. |
| `backend-subnet` | `backend-services` | `us-central1-a` | `10.20.1.0/24` | Cloud Run VPC connector and Cloud SQL private IP. |
| `web-mig` | `web-frontend` | `us-central1-a` | – | Autoscaling group of NGINX containers serving static HTML. |
| `cloud-armor-policy` | `web-frontend` | – | – | OWASP‑based rule set + rate‑limit + geo‑allow. |
| `psc-endpoint` | `backend-services` | `us-central1-a` | – | Private Service Connect endpoint exposing Cloud Run API. |
| `cloud-sql-instance` | `backend-services` | `us-central1` | – | PostgreSQL 15, private IP only. |
| `cloud-nat` | `web-frontend` | `us-central1-a` | – | Provides egress for the web VMs. |
| `service‑account‑web` | `web-frontend` | – | – | Runs the MIG, has `roles/compute.instanceAdmin.v1` and `roles/logging.logWriter`. |
| `service‑account‑api` | `backend-services` | – | – | Runs Cloud Run, has `roles/run.invoker` and `roles/cloudsql.client`. |

---

## 4. Step‑by‑Step Configuration

> **All commands are copy‑paste ready.** Replace placeholder values (e.g., `YOUR_ORG_ID`) with your own identifiers.  
> The lab uses **Terraform** for the bulk of the provisioning. A minimal Bash wrapper is provided for convenience.

### 4.1 Prepare the Working Directory

```bash
# Clone the lab repository (public GitHub)
git clone https://github.com/example/gcp-vpc-peering-cloudarmor-lab.git
cd gcp-vpc-peering-cloudarmor-lab

# Initialise Terraform (download providers)
terraform init
```

### 4.2 Define Terraform Variables (`variables.tf`)

```hcl
variable "org_id" {
  description = "Organization ID where the projects will be created"
  type        = string
}

variable "billing_account" {
  description = "Billing account ID to attach to the new projects"
  type        = string
}

variable "region" {
  description = "Default region for all resources"
  type        = string
  default     = "us-central1"
}

variable "web_project_id" {
  description = "Project ID for the web‑frontend tier"
  type        = string
  default     = "web-frontend-$(random_id.web_suffix.hex)"
}

variable "backend_project_id" {
  description = "Project ID for the backend‑services tier"
  type        = string
  default     = "backend-services-$(random_id.backend_suffix.hex)"
}
```

### 4.3 Core Terraform Modules (`main.tf`)

```hcl
terraform {
  required_version = ">= 1.8"
  required_providers {
    google = {
      source  = "hashicorp/google"
      version = "~> 5.0"
    }
    random = {
      source  = "hashicorp/random"
      version = "~> 3.6"
    }
  }
}

provider "google" {
  # The provider will be re‑configured per‑project using alias blocks.
  # Default project is left empty; each module sets its own.
}

# Random suffixes to guarantee globally unique project IDs
resource "random_id" "web_suffix" {
  byte_length = 4
}
resource "random_id" "backend_suffix" {
  byte_length = 4
}

# -------------------------------------------------
# 1️⃣ Project creation (web‑frontend)
# -------------------------------------------------
resource "google_project" "web" {
  name            = "Web Frontend"
  project_id      = var.web_project_id
  org_id          = var.org_id
  billing_account = var.billing_account
  labels = {
    environment = "lab"
    owner       = "network-team"
  }
}

# -------------------------------------------------
# 2️⃣ Project creation (backend‑services)
# -------------------------------------------------
resource "google_project" "backend" {
  name            = "Backend Services"
  project_id      = var.backend_project_id
  org_id          = var.org_id
  billing_account = var.billing_account
  labels = {
    environment = "lab"
    owner       = "api-team"
  }
}

# -------------------------------------------------
# 3️⃣ Enable required APIs (both projects)
# -------------------------------------------------
resource "google_project_service" "web_services" {
  for_each = toset([
    "compute.googleapis.com",
    "cloudresourcemanager.googleapis.com",
    "iam.googleapis.com",
    "cloudkms.googleapis.com",
    "cloudbuild.googleapis.com",
    "run.googleapis.com",
    "sqladmin.googleapis.com",
    "networksecurity.googleapis.com"
  ])
  project = google_project.web.project_id
  service = each.key
  disable_on_destroy = false
}

resource "google_project_service" "backend_services" {
  for_each = toset([
    "compute.googleapis.com",
    "cloudresourcemanager.googleapis.com",
    "iam.googleapis.com",
    "run.googleapis.com",
    "sqladmin.googleapis.com",
    "networksecurity.googleapis.com"
  ])
  project = google_project.backend.project_id
  service = each.key
  disable_on_destroy = false
}
```

### 4.4 VPCs, Subnets, and Peering

```hcl
# ---------- Web VPC ----------
resource "google_compute_network" "web_vpc" {
  name                    = "web-vpc"
  project                 = google_project.web.project_id
  auto_create_subnetworks = false
  routing_mode            = "GLOBAL"
}

resource "google_compute_subnetwork" "web_subnet" {
  name          = "web-subnet"
  ip_cidr_range = "10.10.1.0/24"
  region        = var.region
  network       = google_compute_network.web_vpc.id
  project       = google_project.web.project_id
  private_ip_google_access = true
}

# ---------- Backend VPC ----------
resource "google_compute_network" "backend_vpc" {
  name                    = "backend-vpc"
  project                 = google_project.backend.project_id
  auto_create_subnetworks = false
  routing_mode            = "GLOBAL"
}

resource "google_compute_subnetwork" "backend_subnet" {
  name          = "backend-subnet"
  ip_cidr_range = "10.20.1.0/24"
  region        = var.region
  network       = google_compute_network.backend_vpc.id
  project       = google_project.backend.project_id
  private_ip_google_access = true
}

# ---------- VPC Peering ----------
resource "google_compute_network_peering" "web_to_backend" {
  name               = "web-to-backend-peering"
  network            = google_compute_network.web_vpc.id
  peer_network       = google_compute_network.backend_vpc.id
  export_custom_routes = true
  import_custom_routes = true
  project            = google_project.web.project_id
}

resource "google_compute_network_peering" "backend_to_web" {
  name               = "backend-to-web-peering"
  network            = google_compute_network.backend_vpc.id
  peer_network       = google_compute_network.web_vpc.id
  export_custom_routes = true
  import_custom_routes = true
  project            = google_project.backend.project_id
}
```

### 4.5 Cloud NAT for the Web Tier

```hcl
resource "google_compute_router" "web_router" {
  name    = "web-router"
  network = google_compute_network.web_vpc.id
  region  = var.region
  project = google_project.web.project_id
}

resource "google_compute_router_nat" "web_nat" {
  name                               = "web-nat"
  router                             = google_compute_router.web_router.name
  region                             = var.region
  project                            = google_project.web.project_id
  nat_ip_allocate_option             = "AUTO_ONLY"
  source_subnetwork_ip_ranges_to_nat = "ALL_SUBNETWORKS_ALL_IP_RANGES"
}
```

### 4.6 Service Accounts & IAM Bindings

```hcl
# Web tier service account
resource "google_service_account" "web_sa" {
  account_id   = "web-sa"
  display_name = "Web Tier Service Account"
  project      = google_project.web.project_id
}

# Backend tier service account (used by Cloud Run)
resource "google_service_account" "api_sa" {
  account_id   = "api-sa"
  display_name = "API Tier Service Account"
  project      = google_project.backend.project_id
}

# IAM bindings – least privilege
resource "google_project_iam_member" "web_sa_compute_admin" {
  project = google_project.web.project_id
  role    = "roles/compute.instanceAdmin.v1"
  member  = "serviceAccount:${google_service_account.web_sa.email}"
}

resource "google_project_iam_member" "web_sa_logging" {
  project = google_project.web.project_id
  role    = "roles/logging.logWriter"
  member  = "serviceAccount:${google_service_account.web_sa.email}"
}

resource "google_project_iam_member" "api_sa_run_invoker" {
  project = google_project.backend.project_id
  role    = "roles/run.invoker"
  member  = "serviceAccount:${google_service_account.api_sa.email}"
}

resource "google_project_iam_member" "api_sa_sql_client" {
  project = google_project.backend.project_id
  role    = "roles/cloudsql.client"
  member  = "serviceAccount:${google_service_account.api_sa.email}"
}
```

### 4.7 Cloud SQL (PostgreSQL) – Private IP Only

```hcl
resource "google_sql_database_instance" "postgres" {
  name             = "backend-postgres"
  project          = google_project.backend.project_id
  region           = var.region
  database_version = "POSTGRES_15"

  settings {
    tier = "db-f1-micro"
    ip_configuration {
      ipv4_enabled    = false
      private_network = google_compute_network.backend_vpc.id
    }
    activation_policy = "ALWAYS"
  }

  deletion_protection = false
}

resource "google_sql_user" "app_user" {
  name     = "appuser"
  instance = google_sql_database_instance.postgres.name
  project  = google_project.backend.project_id
  password = random_password.db_password.result
}

resource "random_password" "db_password" {
  length  = 16
  special = true
}
```

### 4.8 Cloud Run Service (API) with VPC Connector

```hcl
resource "google_vpc_access_connector" "backend_connector" {
  name    = "backend-connector"
  region  = var.region
  network = google_compute_network.backend_vpc.id
  project = google_project.backend.project_id
  ip_cidr_range = "10.20.2.0/28"
}

resource "google_cloud_run_service" "api_service" {
  name     = "backend-api"
  location = var.region
  project  = google_project.backend.project_id

  template {
    spec {
      containers {
        image = "gcr.io/${google_project.backend.project_id}/api-image:latest"
        env {
          name  = "DB_CONNECTION_NAME"
          value = google_sql_database_instance.postgres.connection_name
        }
        env {
          name  = "DB_USER"
          value = google_sql_user.app_user.name
        }
        env {
          name  = "DB_PASSWORD"
          value = random_password.db_password.result
        }
      }
      vpc_access {
        connector = google_vpc_access_connector.backend_connector.id
        egress    = "ALL_TRAFFIC"
      }
    }
    metadata {
      annotations = {
        "run.googleapis.com/cloudsql-instances" = google_sql_database_instance.postgres.connection_name
      }
    }
  }

  traffic {
    percent         = 100
    latest_revision = true
  }

  autogenerate_revision_name = true
}

# Allow the web‑tier SA to invoke the API via PSC (see next section)
```

### 4.9 Private Service Connect (PSC) Endpoint

```hcl
resource "google_compute_service_attachment" "api_psc" {
  name        = "api-psc-attachment"
  region      = var.region
  project     = google_project.backend.project_id
  nat_subnetworks = [google_compute_subnetwork.backend_subnet.id]
  connection_preference = "ACCEPT_AUTOMATIC"

  target_service = google_cloud_run_service.api_service.id
  enable_proxy_protocol = false
}
```

### 4.10 Managed Instance Group (MIG) for the Web Tier

```hcl
# Build a simple NGINX container image (Dockerfile in repo)
resource "google_cloudbuild_trigger" "web_image" {
  name        = "web-image-trigger"
  project     = google_project.web.project_id
  description = "Builds the NGINX web image on push to main"
  github {
    owner = "example"
    name  = "gcp-vpc-peering-cloudarmor-lab"
    push {
      branch = "^main$"
    }
  }
  build {
    steps {
      name = "gcr.io/cloud-builders/docker"
      args = ["build", "-t", "gcr.io/${google_project.web.project_id}/web-image:latest", "."]
    }
    images = ["gcr.io/${google_project.web.project_id}/web-image:latest"]
  }
}

resource "google_compute_instance_template" "web_template" {
  name         = "web-instance-template"
  project      = google_project.web.project_id
  machine_type = "e2-micro"
  region       = var.region

  service_account {
    email  = google_service_account.web_sa.email
    scopes = ["https://www.googleapis.com/auth/cloud-platform"]
  }

  network_interface {
    network    = google_compute_network.web_vpc.id
    subnetwork = google_compute_subnetwork.web_subnet.id
    access_config {} # No external IP – traffic goes through LB
  }

  disk {
    auto_delete  = true
    boot         = true
    source_image = "projects/debian-cloud/global/images/family/debian-12"
  }

  metadata_startup_script = <<-EOT
    #!/bin/bash
    apt-get update && apt-get install -y docker.io
    docker run -d -p 80:80 gcr.io/${google_project.web.project_id}/web-image:latest
  EOT

  tags = ["http-server"]
}
```

```hcl
resource "google_compute_region_instance_group_manager" "web_mig" {
  name               = "web-mig"
  project            = google_project.web.project_id
  region             = var.region
  version {
    instance_template = google_compute_instance_template.web_template.id
  }
  base_instance_name = "web-instance"
  target_size        = 2
  named_port {
    name = "http"
    port = 80
  }
}
```

### 4.11 External HTTP(S) Load Balancer + Cloud Armor

```hcl
# 1️⃣ Global static IP for the LB
resource "google_compute_global_address" "lb_ip" {
  name    = "web-lb-ip"
  project = google_project.web.project_id
  ip_version = "IPV4"
}

# 2️⃣ Backend service pointing to the MIG
resource "google_compute_backend_service" "web_backend" {
  name                  = "web-backend"
  project               = google_project.web.project_id
  protocol              = "HTTP"
  port_name             = "http"
  timeout_sec           = 30
  connection_draining {
    draining_timeout_sec = 300
  }
  health_checks = [google_compute_health_check.web_hc.id]
  backend {
    group = google_compute_region_instance_group_manager.web_mig.instance_group
  }
  load_balancing_scheme = "EXTERNAL"
  enable_cdn            = false
}

resource "google_compute_health_check" "web_hc" {
  name               = "web-hc"
  project            = google_project.web.project_id
  check_interval_sec = 5
  timeout_sec        = 5
  healthy_threshold  = 2
  unhealthy_threshold = 2

  http_health_check {
    request_path = "/"
    port         = 80
  }
}
```

```hcl
# 3️⃣ URL map & target HTTP proxy
resource "google_compute_url_map" "web_urlmap" {
  name            = "web-urlmap"
  project         = google_project.web.project_id
  default_service = google_compute_backend_service.web_backend.id
}

resource "google_compute_target_http_proxy" "web_proxy" {
  name    = "web-http-proxy"
  project = google_project.web.project_id
  url_map = google_compute_url_map.web_urlmap.id
}
```

```hcl
# 4️⃣ Forwarding rule (global)
resource "google_compute_global_forwarding_rule" "web_forwarding" {
  name       = "web-forwarding-rule"
  project    = google_project.web.project_id
  ip_address = google_compute_global_address.lb_ip.id
  port_range = "80"
  target     = google_compute_target_http_proxy.web_proxy.id
}
```

#### Cloud Armor Policy

```hcl
resource "google_compute_security_policy" "web_armor" {
  name    = "web-armor-policy"
  project = google_project.web.project_id
  description = "OWASP‑based rules, rate limiting, and geo allow‑list"

  # 1️⃣ OWASP Top‑10 rule set (SQLi, XSS, RFI, etc.)
  rule {
    priority = 1000
    description = "Block common OWASP attacks"
    match {
      versioned_expr = "SRC_IPS_V1"
      config {
        src_ip_ranges = ["0.0.0.0/0"]
      }
    }
    action = "deny(403)"
    preview = false
    expression = "evaluatePreconfiguredWaf('owasp-crs')"
  }

  # 2️⃣ Rate limiting – 100 requests per minute per IP
  rule {
    priority = 2000
    description = "Rate limit abusive clients"
    match {
      versioned_expr = "SRC_IPS_V1"
      config {
        src_ip_ranges = ["0.0.0.0/0"]
      }
    }
    rate_limit_options {
      rate_limit_threshold {
        count = 100
        interval_sec = 60
      }
      conform_action = "allow"
      exceed_action  = "deny(429)"
    }
  }

  # 3️⃣ Geo‑allow list – only US, CA, GB
  rule {
    priority = 3000
    description = "Allow traffic from selected countries"
    match {
      versioned_expr = "GEO_MATCH"
      config {
        src_ip_ranges = ["0.0.0.0/0"]
        regions = ["US", "CA", "GB"]
      }
    }
    action = "allow"
  }

  # 4️⃣ Default deny
  rule {
    priority = 2147483647
    description = "Default deny all"
    match {
      versioned_expr = "SRC_IPS_V1"
      config {
        src_ip_ranges = ["0.0.0.0/0"]
      }
    }
    action = "deny(403)"
  }
}
```

```hcl
# Bind the policy to the backend service
resource "google_compute_backend_service_security_policy_attachment" "attach_armor" {
  backend_service = google_compute_backend_service.web_backend.id
  security_policy = google_compute_security_policy.web_armor.id
  project         = google_project.web.project_id
}
```

### 4.12 Granting PSC Access to the Web Service Account

```hcl
resource "google_compute_service_attachment_iam_member" "web_sa_invoker" {
  project = google_project.backend.project_id
  service_attachment = google_compute_service_attachment.api_psc.name
  role    = "roles/servicenetworking.serviceConsumer"
  member  = "serviceAccount:${google_service_account.web_sa.email}"
}
```

### 4.13 Output Variables (for quick verification)

```hcl
output "web_lb_ip" {
  description = "Public IP of the external load balancer"
  value       = google_compute_global_address.lb_ip.address
}

output "api_psc_endpoint" {
  description = "Fully qualified DNS name for the PSC endpoint"
  value       = google_compute_service_attachment.api_psc.fqdn
}
```

### 4.14 Apply the Configuration

```bash
# Validate the plan first
terraform validate

# Generate an execution plan
terraform plan -out=lab-plan.tfplan

# Apply (you will be prompted for confirmation)
terraform apply "lab-plan.tfplan"
```

> **Tip:** If you prefer a CI/CD approach, push the repository to a GitHub branch and let the pre‑configured GitHub Actions workflow (`.github/workflows/terraform.yml`) run `terraform fmt`, `terraform validate`, and `terraform apply` automatically.

---

## 5. Verification & Troubleshooting Commands

Below are the **copy‑pasteable** gcloud commands you can run from Cloud Shell or your local workstation. Expected outputs are shown as comments.

### 5.1 Verify VPC Peering Status

```bash
# Web project view
gcloud compute networks peerings list \
  --project=$(terraform output -raw web_project_id) \
  --format="table(name, network, state, exportCustomRoutes, importCustomRoutes)"

# Expected:
# NAME                NETWORK   STATE   EXPORT_CUSTOM_ROUTES   IMPORT_CUSTOM_ROUTES
# web-to-backend-peering   web-vpc   ACTIVE   True                   True

# Backend project view
gcloud compute networks peerings list \
  --project=$(terraform output -raw backend_project_id) \
  --format="table(name, network, state, exportCustomRoutes, importCustomRoutes)"
# Expected:
# NAME                NETWORK      STATE   EXPORT_CUSTOM_ROUTES   IMPORT_CUSTOM_ROUTES
# backend-to-web-peering   backend-vpc   ACTIVE   True                   True
```

### 5.2 Confirm Cloud Armor Policy Attachment

```bash
gcloud compute backend-services get-iam-policy \
  $(terraform output -raw web_backend_name) \
  --project=$(terraform output -raw web_project_id) \
  --format=json | jq '.bindings[] | select(.role=="roles/compute.securityPolicyUser")'

# Expected: a binding that includes the service account used by Terraform.
```

```bash
gcloud compute security-policies describe web-armor-policy \
  --project=$(terraform output -raw web_project_id) \
  --format="yaml(rules)"
# Expected: list of 4 rules with priorities 1000, 2000, 3000, 2147483647.
```

### 5.3 Test HTTP Access Through the Load Balancer

```bash
WEB_IP=$(terraform output -raw web_lb_ip)
curl -I http://$WEB_IP
# Expected HTTP/1.1 200 OK (if request originates from an allowed country)
```

```bash
# Simulate a blocked country (e.g., using a VPN or curl with a spoofed IP is not possible directly)
# Instead, test the rate‑limit by hammering the endpoint:
for i in {1..120}; do curl -s -o /dev/null -w "%{http_code}\n" http://$WEB_IP; done | tail -n 5
# Expected last few lines: 429 (rate‑limit exceeded)
```

### 5.4 Verify Private Service Connect Connectivity

```bash
# From a web‑tier VM (SSH into one of the MIG instances)
gcloud compute ssh $(gcloud compute instances list \
  --filter="name~'web-instance'" \
  --project=$(terraform output -raw web_project_id) \
  --format="value(name)" | head -n1) \
  --project=$(terraform output -raw web_project_id) \
  --command="curl -s -o /dev/null -w \"%{http_code}\" http://$(terraform output -raw api_psc_endpoint)/health"

# Expected: 200 (the Cloud Run health endpoint returns OK)
```

### 5.5 Cloud Logging & Monitoring Checks

```bash
# View recent Cloud Armor deny logs
gcloud logging read 'resource.type="http_load_balancer" AND
  jsonPayload.securityPolicy.name="web-armor-policy" AND
  jsonPayload.action="deny(403)"' \
  --project=$(terraform output -raw web_project_id) \
  --limit=5 \
  --format="table(timestamp, jsonPayload.ruleId, jsonPayload.sourceIp)"
```

```bash
# Verify VPC Flow Logs are enabled on both subnets
gcloud compute networks subnets describe web-subnet \
  --region=$REGION \
  --project=$(terraform output -raw web_project_id) \
  --format="value(logConfig.enable)"

/* Expected: true */
```

### 5.6 Common Troubleshooting Checklist

| Symptom | Likely Cause | Fix |
|---------|--------------|-----|
| `curl` returns **403** from the LB even from a US IP | Cloud Armor rule priority too low (custom rule overriding allow) | Reduce priority number of the geo‑allow rule (e.g., 500) or adjust rule order. |
| Backend returns **502 Bad Gateway** | PSC endpoint not reachable (peering not active) | Verify both peering resources are `ACTIVE`. Re‑run `terraform apply` to re‑establish. |
| Cloud Run cannot connect to Cloud SQL | Missing `cloudsql.instances` annotation or IAM permission | Ensure `run.googleapis.com/cloudsql-instances` annotation includes the connection name and that `api-sa` has `roles/cloudsql.client`. |
| No flow logs appear in Logging | Subnet `logConfig.enable` set to `false` | Set `logConfig.enable = true` in the subnet definition and re‑apply. |
| Rate‑limit never triggers | `rate_limit_options` mis‑configured (e.g., missing `exceed_action`) | Add `exceed_action = "deny(429)"` and re‑apply. |

---

## 6. Security Hardening & Production Best Practices

### 6.1 Network Segmentation & Zero‑Trust Principles
| Practice | Implementation |
|----------|----------------|
| **Least‑privilege network access** | Use **VPC Service Controls** to create a per‑project service perimeter that blocks data exfiltration. |
| **Micro‑segmentation** | Deploy **firewall rules** that only allow required ports (e.g., `tcp:80` from the LB to the MIG, `tcp:443` from the web tier to the PSC endpoint). |
| **Private Google Access** | Enabled on both subnets (`private_ip_google_access = true`) so that VMs can reach Google APIs without a public IP. |
| **Egress control** | Cloud NAT ensures that outbound traffic is NAT‑ed through a single IP, simplifying egress firewall policies and audit trails. |

```hcl
resource "google_compute_firewall" "allow_lb_to_web" {
  name    = "allow-lb-to-web"
  network = google_compute_network.web_vpc.id
  project = google_project.web.project_id
  direction = "INGRESS"
  priority  = 1000
  target_tags = ["http-server"]
  source_ranges = ["130.211.0.0/22", "35.191.0.0/16"] # GCP LB health‑check ranges
  allow {
    protocol = "tcp"
    ports    = ["80"]
  }
}
```

### 6.2 Identity & Access Management (IAM)

1. **Service Account Isolation** – Each tier has its own dedicated SA; no cross‑project SA sharing beyond the minimal `roles/servicenetworking.serviceConsumer` required for PSC.
2. **Workload Identity Federation** – In production you would replace static service‑account keys with **Workload Identity** to avoid credential leakage.
3. **Organization Policy Constraints** – Enforce `constraints/compute.requireOsLogin` and `constraints/iam.disableServiceAccountKeyCreation` at the org level.

### 6.3 Cloud Armor Advanced Hardening

| Feature | Recommended Setting |
|---------|----------------------|
| **Pre‑configured WAF** | `evaluatePreconfiguredWaf('owasp-crs')` – keep updated to latest rule set. |
| **Bot Management** | Enable `botManagement` with `threatPrevention` for automated bot mitigation. |
| **Custom Rules** | Add a rule to block known bad User‑Agents (`User-Agent` header regex). |
| **Adaptive Protection** | Turn on **Adaptive Protection** (if you have a paid tier) to auto‑scale rate limits based on traffic anomalies. |

```hcl
resource "google_compute_security_policy" "web_armor" {
  # Existing definition …
  rule {
    priority = 2500
    description = "Block suspicious User‑Agents"
    match {
      versioned_expr = "CUSTOM"
      config {
        expression = "request.headers['User-Agent'].matches('(?i)curl|wget|python-requests')"
      }
    }
    action = "deny(403)"
  }
}
```

### 6.4 Observability & Incident Response

| Component | Configuration |
|-----------|----------------|
| **Cloud Logging** | Export logs to a **Log Sink** that forwards to a **Pub/Sub** topic; downstream SIEM (e.g., Splunk, Elastic) can ingest for correlation. |
| **Cloud Monitoring** | Create a dashboard that visualises: <br>• LB request count <br>• Cloud Armor deny counts per rule <br>• VPC Flow Log traffic volume <br>• Cloud Run latency |
| **Alerting** | Set up an alert policy on `security_policy_rule_deny_count` > 100 in 5 min → PagerDuty webhook. |
| **Backup & DR** | Enable **automated snapshots** for the Cloud SQL instance and store them in a separate project with **IAM‑restricted** access. |

```hcl
resource "google_logging_project_sink" "armor_to_pubsub" {
  name        = "armor-to-pubsub"
  destination = "pubsub.googleapis.com/projects/${google_project.web.project_id}/topics/armor-logs"
  filter      = "resource.type=\"http_load_balancer\" AND jsonPayload.securityPolicy.name=\"web-armor-policy\""
  unique_writer_identity = true
}
```

### 6.5 CI