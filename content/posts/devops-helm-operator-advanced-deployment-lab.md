---
title: "DevOps Lab: Advanced Application Deployment using Helm Operator and Flux CD"
date: "2026-12-16"
draft: false
tags: ["DevOps", "Expert", "Hands-On Lab"]
categories: ["DevOps"]
---

## 1. Lab Objective & Free Open-Source Prerequisites

### 1.1 Lab Objective
The purpose of this hands‑on lab is to demonstrate a **production‑grade, Git‑Ops driven continuous delivery pipeline** for a multi‑tier micro‑service application using the following open‑source components:

| Component | Role in the pipeline |
|-----------|----------------------|
| **Kubernetes (v1.30)** | Immutable runtime for containerised workloads |
| **Helm v3** | Package manager that renders Kubernetes manifests from charts |
| **Helm Operator (Flux v2)** | Watches a Git repository for HelmRelease CRDs and reconciles them automatically |
| **Flux CD (v2)** | Core GitOps engine that syncs Git → cluster state, provides notifications, and enforces drift detection |
| **Argo Rollouts** | Progressive delivery (Canary, Blue/Green) integrated with Flux |
| **Prometheus & Grafana** | Observability stack for SLO/SLI monitoring |
| **OPA Gatekeeper** | Policy‑as‑code enforcement for security & compliance |
| **cert‑manager** | Automated TLS certificate provisioning via Let’s Encrypt (or self‑signed for lab) |
| **GitHub (free tier)** | Remote Git source of truth |
| **Docker** | Local image builder (Docker Desktop or rootless Docker) |
| **Kind (Kubernetes IN Docker)** | Lightweight, disposable K8s cluster for lab execution |

By the end of the lab you will have a **self‑healing, policy‑guarded, observability‑enabled** deployment pipeline that can be promoted from a dev namespace to production with a single Git commit.

### 1.2 Prerequisite Checklist (Free, Open‑Source)

| Tool | Minimum Version | Installation Link |
|------|-----------------|-------------------|
| **Docker Desktop** (or Docker Engine) | 24.0+ | https://docs.docker.com/get-docker/ |
| **kubectl** | v1.30+ | https://kubernetes.io/docs/tasks/tools/ |
| **kind** | v0.22+ | https://kind.sigs.k8s.io/docs/user/quick-start/ |
| **helm** | v3.14+ | https://helm.sh/docs/intro/install/ |
| **flux** (CLI) | v2.3+ | https://fluxcd.io/flux/installation/ |
| **git** | 2.30+ | https://git-scm.com/downloads |
| **jq** (optional, for JSON parsing) | 1.6+ | https://stedolan.github.io/jq/download/ |
| **curl** | any | pre‑installed on macOS/Linux |
| **make** (optional, for lab automation) | any | https://www.gnu.org/software/make/ |

> **Tip:** All tools can be installed via Homebrew on macOS (`brew install docker kubectl kind helm fluxcd/tap/flux git jq curl make`) or via apt/yum on Linux.

### 1.3 Lab Environment Assumptions
* You are running a **Unix‑like shell** (bash, zsh, or fish).  
* You have **admin rights** on the host machine to create Docker networks and mount volumes.  
* The lab will be executed on a **single workstation**; however, the architecture diagram reflects a multi‑zone, multi‑cluster production scenario.

---

## 2. Enterprise Architecture Topology

The following Mermaid diagram visualises the logical topology that the lab will emulate. All node labels are wrapped in double quotes as required by the “CRITICAL MERMAID RULE”.

```mermaid
graph TD
    A["Developer Workstation (macOS/Linux)"] --> B["GitHub Repo (infra‑as‑code)"]
    B --> C["Flux CD Controller (in‑cluster)"]
    C --> D["Helm Operator (Flux v2)"]
    D --> E["Kubernetes Cluster (Kind)"]
    E --> F["Namespace: dev"]
    E --> G["Namespace: prod"]
    F --> H["Microservice A (Helm Chart)"]
    F --> I["Microservice B (Helm Chart)"]
    G --> J["Microservice A (Helm Chart)"]
    G --> K["Microservice B (Helm Chart)"]
    H --> L["Argo Rollout (Canary)"]
    J --> M["Argo Rollout (Canary)"]
    E --> N["cert‑manager"]
    E --> O["OPA Gatekeeper"]
    E --> P["Prometheus"]
    E --> Q["Grafana"]
    B --> R["GitHub Actions (CI)"]
    R --> S["Docker Registry (GHCR)"]
    S --> H
    S --> I
    S --> J
    S --> K
```

**Explanation of key components:**

* **Developer Workstation** – Where code, Helm charts, and GitOps manifests live.  
* **GitHub Repo** – Single source of truth containing:  
  * Application source code (Dockerfile)  
  * Helm charts (`charts/`)  
  * Flux `kustomization.yaml` and `helmrelease.yaml` CRDs  
  * OPA policies (`policy/`)  
* **Flux CD Controller** – Runs in the Kind cluster, watches the Git repo, and reconciles Kustomizations.  
* **Helm Operator** – Part of Flux v2; processes `HelmRelease` CRDs and renders Helm charts.  
* **Kubernetes Cluster (Kind)** – Emulates a production‑grade multi‑namespace cluster.  
* **cert‑manager** – Issues TLS certificates for Ingress resources.  
* **OPA Gatekeeper** – Enforces policies such as “no privileged containers” or “image tag must be semver”.  
* **Prometheus & Grafana** – Collect metrics from the application and the GitOps components.  
* **Argo Rollouts** – Provides progressive delivery strategies, invoked via Flux annotations.  

---

## 3. Addressing & Resource Inventory Table

| Resource | CIDR / Identifier | Purpose | Owner |
|----------|-------------------|---------|-------|
| **Kind Cluster Pod Network** | 10.244.0.0/16 | Internal pod IP space for all namespaces | Flux |
| **Service CIDR** | 10.96.0.0/12 | ClusterIP services (default) | Kubernetes |
| **Ingress LoadBalancer IP** | 172.18.0.2 (Docker bridge) | Exposes `api.example.com` & `app.example.com` via `kind` port‑forward | DevOps |
| **GitHub Repository** | `git@github.com:yourorg/advanced‑flux‑lab.git` | GitOps source of truth | Development Team |
| **Docker Registry** | `ghcr.io/yourorg` | Stores built container images | CI |
| **Helm Chart Repository** | `oci://ghcr.io/yourorg/charts` | Optional chart repo for external consumption | Release Engineering |
| **Prometheus Scrape Targets** | `10.96.0.1:9090` (kube‑system) | Metrics collection endpoint | Observability |
| **Grafana Dashboard UID** | `flux‑lab‑dash` | Pre‑built dashboard for Flux & Helm Operator | SRE |
| **OPA Constraint Template** | `k8srequiredlabels` | Enforces mandatory labels (`app.kubernetes.io/name`, `environment`) | Security |
| **TLS Certificate** | `*.example.com` (self‑signed) | Secures Ingress traffic | Platform Ops |

---

## 4. Step‑by‑Step Configuration

> **All commands are copy‑paste ready.** Inline comments (`#`) explain each step.  
> The lab uses a **Makefile** to orchestrate repetitive actions; the file is provided at the end of the section.

### 4.1 Create the GitHub Repository Structure

```bash
# 1️⃣ Create a local directory that mirrors the remote repo
mkdir -p ~/labs/flux-advanced && cd ~/labs/flux-advanced

# 2️⃣ Initialise a new Git repo
git init .

# 3️⃣ Directory layout
mkdir -p charts/app-a charts/app-b \
         config/flux \
         policy \
         ci

# 4️⃣ Add a README
cat <<'EOF' > README.md
# Advanced Flux & Helm Operator Lab
This repository contains:
- Application source (Dockerfiles)
- Helm charts for two micro‑services
- Flux CD Kustomizations & HelmRelease CRDs
- OPA Gatekeeper policies
- CI workflow (GitHub Actions)
EOF

# 5️⃣ Commit the skeleton
git add . && git commit -m "Initial repo skeleton"
```

> **Push to GitHub** (replace `yourorg` with your GitHub username/organization):
```bash
git remote add origin git@github.com:yourorg/advanced-flux-lab.git
git branch -M main
git push -u origin main
```

### 4.2 Build Sample Micro‑Service Docker Images

Create two minimal Go HTTP services (App A & App B). For brevity, we use a single‑file Go program.

```bash
# App A
cat <<'EOF' > app-a/main.go
package main
import (
    "fmt"
    "net/http"
)
func handler(w http.ResponseWriter, r *http.Request) {
    fmt.Fprintln(w, "Hello from App A")
}
func main() {
    http.HandleFunc("/", handler)
    http.ListenAndServe(":8080", nil)
}
EOF

# Dockerfile for App A
cat <<'EOF' > app-a/Dockerfile
FROM golang:1.22-alpine AS builder
WORKDIR /src
COPY main.go .
RUN go build -o /app

FROM alpine:3.20
COPY --from=builder /app /app
EXPOSE 8080
ENTRYPOINT ["/app"]
EOF

# App B (similar but different message)
cat <<'EOF' > app-b/main.go
package main
import (
    "fmt"
    "net/http"
)
func handler(w http.ResponseWriter, r *http.Request) {
    fmt.Fprintln(w, "Greetings from App B")
}
func main() {
    http.HandleFunc("/", handler)
    http.ListenAndServe(":8080", nil)
}
EOF

cat <<'EOF' > app-b/Dockerfile
FROM golang:1.22-alpine AS builder
WORKDIR /src
COPY main.go .
RUN go build -o /app

FROM alpine:3.20
COPY --from=builder /app /app
EXPOSE 8080
ENTRYPOINT ["/app"]
EOF
```

#### 4.2.1 CI Pipeline (GitHub Actions)

Create `.github/workflows/ci.yml`:

```yaml
name: CI

on:
  push:
    branches: [ main ]
  pull_request:
    branches: [ main ]

jobs:
  build-and-push:
    runs-on: ubuntu-latest
    permissions:
      contents: read
      packages: write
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
          password: ${{ secrets.GITHUB_TOKEN }}

      - name: Build & push App A
        uses: docker/build-push-action@v5
        with:
          context: ./app-a
          push: true
          tags: ghcr.io/${{ github.repository_owner }}/app-a:${{ github.sha }}

      - name: Build & push App B
        uses: docker/build-push-action@v5
        with:
          context: ./app-b
          push: true
          tags: ghcr.io/${{ github.repository_owner }}/app-b:${{ github.sha }}
```

> **Result:** Every commit to `main` builds new images and pushes them to `ghcr.io/yourorg/app-a:<sha>` and `app-b:<sha>`.

### 4.3 Create Helm Charts

We will use the `helm create` scaffold and then trim unnecessary files.

```bash
# App A chart
helm create charts/app-a
# Remove default templates we don't need
rm -rf charts/app-a/templates/tests tests
# Simplify values.yaml
cat <<'EOF' > charts/app-a/values.yaml
replicaCount: 2
image:
  repository: ghcr.io/yourorg/app-a
  pullPolicy: IfNotPresent
  tag: "latest"   # Flux will replace with the exact tag from Git
service:
  type: ClusterIP
  port: 80
ingress:
  enabled: true
  className: "nginx"
  hosts:
    - host: app-a.example.com
      paths:
        - path: /
          pathType: ImplementationSpecific
  tls:
    - secretName: app-a-tls
      hosts:
        - app-a.example.com
resources: {}
nodeSelector: {}
tolerations: []
affinity: {}
EOF
```

Repeat for App B:

```bash
helm create charts/app-b
rm -rf charts/app-b/templates/tests tests
cat <<'EOF' > charts/app-b/values.yaml
replicaCount: 2
image:
  repository: ghcr.io/yourorg/app-b
  pullPolicy: IfNotPresent
  tag: "latest"
service:
  type: ClusterIP
  port: 80
ingress:
  enabled: true
  className: "nginx"
  hosts:
    - host: app-b.example.com
      paths:
        - path: /
          pathType: ImplementationSpecific
  tls:
    - secretName: app-b-tls
      hosts:
        - app-b.example.com
resources: {}
nodeSelector: {}
tolerations: []
affinity: {}
EOF
```

Commit the charts:

```bash
git add charts/
git commit -m "Add Helm charts for App A & B"
git push
```

### 4.4 Spin Up the Kind Cluster

```bash
# 1️⃣ Create a Kind config that enables Ingress and a separate control‑plane node
cat <<'EOF' > kind-config.yaml
kind: Cluster
apiVersion: kind.x-k8s.io/v1
nodes:
  - role: control-plane
    extraPortMappings:
      - containerPort: 80
        hostPort: 8080   # HTTP Ingress
      - containerPort: 443
        hostPort: 8443   # HTTPS Ingress
  - role: worker
    extraPortMappings: []
EOF

# 2️⃣ Create the cluster
kind create cluster --name flux-lab --config kind-config.yaml

# 3️⃣ Verify nodes
kubectl get nodes -o wide
```

Expected output (trimmed):

```
NAME                 STATUS   ROLES                  AGE   VERSION   INTERNAL-IP   EXTERNAL-IP   OS-IMAGE             KERNEL-VERSION      CONTAINER-RUNTIME
flux-lab-control-plane   Ready    control-plane,master   1m    v1.30.0   172.18.0.2    <none>        Ubuntu 22.04.5 LTS   5.15.0-106-generic   containerd://1.7.2
flux-lab-worker          Ready    <none>                 1m    v1.30.0   172.18.0.3    <none>        Ubuntu 22.04.5 LTS   5.15.0-106-generic   containerd://1.7.2
```

### 4.5 Install Core Add‑Ons (cert‑manager, OPA Gatekeeper, Prometheus, Grafana)

```bash
# Namespace for system components
kubectl create namespace flux-system
kubectl create namespace monitoring
kubectl create namespace security

# 1️⃣ cert‑manager (v1.14)
helm repo add jetstack https://charts.jetstack.io
helm repo update
helm upgrade --install cert-manager jetstack/cert-manager \
  --namespace cert-manager \
  --create-namespace \
  --version v1.14.5 \
  --set installCRDs=true

# 2️⃣ OPA Gatekeeper (v3.16)
helm repo add gatekeeper https://open-policy-agent.github.io/gatekeeper/charts
helm repo update
helm upgrade --install gatekeeper gatekeeper/gatekeeper \
  --namespace security \
  --create-namespace \
  --version 3.16.0

# 3️⃣ Prometheus Stack (kube‑prometheus‑stack)
helm repo add prometheus-community https://prometheus-community.github.io/helm-charts
helm repo update
helm upgrade --install prometheus prometheus-community/kube-prometheus-stack \
  --namespace monitoring \
  --create-namespace \
  --version 55.5.0 \
  --set grafana.adminPassword="admin123" \
  --set prometheus.prometheusSpec.serviceMonitorSelectorNilUsesHelmValues=false

# 4️⃣ Install NGINX Ingress Controller (required for external traffic)
helm repo add ingress-nginx https://kubernetes.github.io/ingress-nginx
helm repo update
helm upgrade --install ingress-nginx ingress-nginx/ingress-nginx \
  --namespace ingress-nginx \
  --create-namespace \
  --set controller.publishService.enabled=true
```

### 4.6 Deploy Flux CD (v2) and Helm Operator

```bash
# Install Flux CLI (if not already)
curl -s https://fluxcd.io/install.sh | sudo bash

# Bootstrap Flux into the Kind cluster, pointing at the GitHub repo
flux bootstrap github \
  --owner=yourorg \
  --repository=advanced-flux-lab \
  --branch=main \
  --path=./config/flux \
  --personal

# The bootstrap command does the following:
# - Creates a `flux-system` namespace
# - Installs the Flux controllers (source-controller, kustomize-controller, helm-controller, notification-controller)
# - Generates a deploy key and adds it to the GitHub repo (requires GitHub token with repo permissions)
```

#### 4.6.1 Verify Flux Pods

```bash
kubectl -n flux-system get pods
```

Expected output (example):

```
NAME                                    READY   STATUS    RESTARTS   AGE
helm-controller-7d5c9f9c8b-9z9xk        1/1     Running   0          2m
kustomize-controller-5b8c8d9c9f-8g7h   1/1     Running   0          2m
notification-controller-6c9d8f7b9c-2k3l Running   0          2m
source-controller-8d9f7c6b5a-9l0m       1/1     Running   0          2m
```

### 4.7 Define Flux Kustomization & HelmRelease Manifests

Create the following directory structure under `config/flux`:

```bash
mkdir -p config/flux/dev config/flux/prod
```

#### 4.7.1 `config/flux/dev/kustomization.yaml`

```yaml
apiVersion: kustomize.toolkit.fluxcd.io/v1
kind: Kustomization
metadata:
  name: dev
  namespace: flux-system
spec:
  interval: 5m0s
  path: ./config/flux/dev
  prune: true
  sourceRef:
    kind: GitRepository
    name: flux-system
  targetNamespace: dev
  validation: client
  healthChecks:
    - apiVersion: apps/v1
      kind: Deployment
      name: app-a
    - apiVersion: apps/v1
      kind: Deployment
      name: app-b
```

#### 4.7.2 `config/flux/prod/kustomization.yaml`

```yaml
apiVersion: kustomize.toolkit.fluxcd.io/v1
kind: Kustomization
metadata:
  name: prod
  namespace: flux-system
spec:
  interval: 5m0s
  path: ./config/flux/prod
  prune: true
  sourceRef:
    kind: GitRepository
    name: flux-system
  targetNamespace: prod
  validation: client
  healthChecks:
    - apiVersion: apps/v1
      kind: Deployment
      name: app-a
    - apiVersion: apps/v1
      kind: Deployment
      name: app-b
```

#### 4.7.3 HelmRelease for App A (dev)

Create `config/flux/dev/app-a-helmrelease.yaml`:

```yaml
apiVersion: helm.toolkit.fluxcd.io/v2beta1
kind: HelmRelease
metadata:
  name: app-a
  namespace: dev
spec:
  chart:
    spec:
      chart: ./charts/app-a
      sourceRef:
        kind: GitRepository
        name: flux-system
        namespace: flux-system
      interval: 1m
  interval: 5m
  values:
    image:
      tag: "${{ env.GITHUB_SHA }}"   # Flux substitutes env var from GitHub Actions
    ingress:
      hosts:
        - host: app-a.dev.example.com
          paths:
            - path: /
              pathType: ImplementationSpecific
      tls:
        - secretName: app-a-dev-tls
          hosts:
            - app-a.dev.example.com
  # Enable progressive delivery via Argo Rollouts
  dependsOn:
    - name: cert-manager
  # Annotation for Argo Rollouts (Canary)
  annotations:
    fluxcd.io/automated: "true"
    fluxcd.io/rollback: "true"
    fluxcd.io/strategy: "Canary"
```

#### 4.7.4 HelmRelease for App B (dev)

`config/flux/dev/app-b-helmrelease.yaml`:

```yaml
apiVersion: helm.toolkit.fluxcd.io/v2beta1
kind: HelmRelease
metadata:
  name: app-b
  namespace: dev
spec:
  chart:
    spec:
      chart: ./charts/app-b
      sourceRef:
        kind: GitRepository
        name: flux-system
        namespace: flux-system
      interval: 1m
  interval: 5m
  values:
    image:
      tag: "${{ env.GITHUB_SHA }}"
    ingress:
      hosts:
        - host: app-b.dev.example.com
          paths:
            - path: /
              pathType: ImplementationSpecific
      tls:
        - secretName: app-b-dev-tls
          hosts:
            - app-b.dev.example.com
  annotations:
    fluxcd.io/automated: "true"
    fluxcd.io/rollback: "true"
    fluxcd.io/strategy: "Canary"
```

#### 4.7.5 Production Manifests

Copy the dev manifests to `config/flux/prod/` and adjust the hostnames and namespace:

```bash
cp config/flux/dev/app-a-helmrelease.yaml config/flux/prod/app-a-helmrelease.yaml
cp config/flux/dev/app-b-helmrelease.yaml config/flux/prod/app-b-helmrelease.yaml

# Edit in‑place (using sed for brevity)
sed -i 's/dev.example.com/prod.example.com/g' config/flux/prod/app-a-helmrelease.yaml
sed -i 's/dev.example.com/prod.example.com/g' config/flux/prod/app-b-helmrelease.yaml
```

Commit the Flux configuration:

```bash
git add config/flux/
git commit -m "Add Flux Kustomizations and HelmRelease CRDs for dev & prod"
git push
```

Flux will now detect the new manifests, pull the Helm charts, render them, and apply them to the respective namespaces.

### 4.8 OPA Gatekeeper Policy – Enforce Image Tag SemVer

Create a ConstraintTemplate and a Constraint.

```bash
# 1️⃣ ConstraintTemplate (policy/templates/k8srequiredlabels.yaml)
cat <<'EOF' > policy/k8srequiredlabels.yaml
apiVersion: templates.gatekeeper.sh/v1
kind: ConstraintTemplate
metadata:
  name: k8srequiredlabels
spec:
  crd:
    spec:
      names:
        kind: K8sRequiredLabels
  targets:
    - target: admission.k8s.gatekeeper.sh
      rego: |
        package k8srequiredlabels

        violation[{"msg": msg}] {
          provided := {label.key | input.review.object.metadata.labels[label.key]}
          required := {"app.kubernetes.io/name", "environment"}
          missing := required - provided
          count(missing) > 0
          msg := sprintf("Missing required labels: %v", [missing])
        }
EOF

# 2️⃣ Constraint (policy/require-labels.yaml)
cat <<'EOF' > policy/require-labels.yaml
apiVersion: constraints.gatekeeper.sh/v1
kind: K8sRequiredLabels
metadata:
  name: require-app-labels
spec:
  match:
    kinds:
      - apiGroups: [""]
        kinds: ["Pod"]
EOF

# Apply to the cluster
kubectl apply -f policy/k8srequiredlabels.yaml
kubectl apply -f policy/require-labels.yaml
```

Now any Pod that lacks the two mandatory labels will be rejected.

### 4.9 Enable Argo Rollouts Integration

```bash
# Install Argo Rollouts (v1.7)
kubectl create namespace argo-rollouts
helm repo add argo https://argoproj.github.io/argo-helm
helm repo update
helm upgrade --install argo-rollouts argo/argo-rollouts \
  --namespace argo-rollouts \
  --version 1.7.0

# Expose Rollouts Dashboard via port‑forward (optional)
kubectl -n argo-rollouts port-forward svc/argo-rollouts-dashboard 8081:3100 &
```

Add the Rollouts CRD to Flux (so that Flux can watch it):

```bash
flux create source git rollouts-source \
  --url=https://github.com/argoproj/argo-rollouts \
  --branch=master \
  --interval=1m \
  --export > rollouts-source.yaml
kubectl apply -f rollouts-source.yaml -n flux-system
```

### 4.10 Makefile – Lab Automation

Create a `Makefile` at the repository root to simplify repetitive tasks.

```makefile
# -------------------------------------------------
# Makefile for Advanced Flux Lab
# -------------------------------------------------
SHELL := /bin/bash
REPO ?= ghcr.io/$(shell git config --get remote.origin.url | sed -E 's|.*github.com[:/](.*)\.git|\1|')
SHA  := $(shell git rev-parse --short HEAD)

.PHONY: all build-images push-images helm-docs kind-up kind-down flux-bootstrap verify

all: kind-up flux-bootstrap build-images push-images verify

kind-up:
	@kind create cluster --name flux-lab --config kind-config.yaml

kind-down:
	@kind delete cluster --name flux-lab

build-images:
	@echo "🔨 Building Docker images..."
	@docker build -t $(REPO)/app-a:$(SHA) ./app-a
	@docker build -t $(REPO)/app-b:$(SHA) ./app-b

push-images:
	@echo "🚀 Pushing images to GHCR..."
	@docker push $(REPO)/app-a:$(SHA)
	@docker push $(REPO)/app-b:$(SHA)

flux-bootstrap:
	@echo "⚡ Bootstrapping Flux..."
	@flux bootstrap github \
	  --owner=$(shell git config --get remote.origin.url | cut -d':' -f2 | cut -d'/' -f1) \
	  --repository=$(shell git rev-parse --show-toplevel | xargs basename) \
	  --branch=main \
	  --path=./config/flux \
	  --personal

verify:
	@echo "🔎 Verifying deployments..."
	@kubectl get pods -n dev -o wide
	@kubectl get pods -n prod -o wide
	@kubectl get helmrelease -A
```

Run the entire lab with a single command:

```bash
make all
```

---

## 5. Verification & Troubleshooting Commands

### 5.1 Basic Cluster Health

```bash
kubectl get nodes -o wide
kubectl get ns
kubectl get crd | grep flux
```

**Expected output snippets:**

```
NAME                 STATUS   ROLES                  AGE   VERSION   INTERNAL-IP   OS-IMAGE
flux-lab-control-plane   Ready    control-plane,master   5m    v1.30.0   172.18.0.2    Ubuntu 22.04 LTS
flux-lab-worker          Ready    <none>                 5m    v1.30.0   172.18.0.3    Ubuntu 22.04 LTS

NAME          STATUS   AGE
default       Active   6m
dev           Active   4m
prod          Active   4m
flux-system   Active   5m
monitoring    Active   5m
security      Active   5m
```

### 5.2 Flux Reconciliation Status

```bash
flux get all
```

Typical output:

```
NAME        READY   MESSAGE                                 SUSPENDED
kustomization/dev   True    Applied revision: main/abcd1234   false
kustomization/prod  True    Applied revision: main/abcd1234   false

NAME        READY   MESSAGE                                 SUSPENDED
helmrelease/app-a   True    Release succeeded                    false
helmrelease/app-b   True    Release succeeded                    false
```

If a HelmRelease shows `False`, inspect the logs:

```bash
kubectl -n flux-system logs deployment/helm-controller -c manager
```

### 5.3 Verify Ingress & TLS

```bash
# List Ingress objects
kubectl get ingress -A

# Test HTTP connectivity via host mapping (add to /etc/hosts)
echo "127.0.0.1 app-a.dev.example.com app-b.dev.example.com" | sudo tee -a /etc/hosts

# Curl the services
curl -k https://app-a.dev.example.com
curl -k https://app-b.dev.example.com
```

**Expected responses:**

```
Hello from App A
Greetings from App B
```

If you receive a `404` or TLS error, check:

```bash
kubectl describe ingress -n dev app-a
kubectl get secret -n dev app-a-dev-tls -o yaml
```

### 5.4 OPA Gatekeeper Violation Test

Create a pod without required labels:

```bash
cat <<'EOF' > test-pod.yaml
apiVersion: v1
kind: Pod
metadata:
  name: bad-pod
spec:
  containers:
    - name: pause
      image: k8s.gcr.io/pause:3.9
EOF

kubectl apply -f test-pod.yaml
```

**Expected output:**

```
error: admission webhook "validation.gatekeeper.sh" denied the request: 
[require-app-labels] Missing required labels: set(["app.kubernetes.io/name","environment"])
```

Delete the offending pod:

```bash
kubectl delete pod bad-pod
```

### 5.5 Argo Rollouts Observation

```bash
# List Rollout resources
kubectl get rollouts -n dev

# Watch a specific rollout
kubectl argo rollouts get rollout app-a -n dev --watch
```

You should see a **Canary** progression:

```
Step 1/2: set weight 20%
Step 2/2: set weight 100% (promotion)
```

If the rollout stalls, inspect the analysis:

```bash
kubectl argo rollouts get analysisrun <analysis-name> -n dev -o yaml
```

### 5.6 Prometheus & Grafana Access

```bash
# Port‑forward Grafana
kubectl -n monitoring port-forward svc/prometheus-grafana 3000:80 &
# Open http://localhost:3000 (admin / admin123)
```

Import the pre‑built dashboard `flux‑lab‑dash` (UID `flux‑lab‑dash`) to visualize:

* GitOps sync latency  
* HelmRelease success/failure counters  
* Rollout success rate  

### 5.7 Common Troubleshooting Checklist

| Symptom | Likely Cause | Diagnostic Command | Fix |
|---------|--------------|---------------------|-----|
| Flux shows `Ready=False` for a HelmRelease | Image tag not found | `kubectl get helmrelease -A -o yaml | grep image` | Ensure CI pushed the image with the exact SHA; update `values.image.tag` |
| Ingress returns 502 Bad Gateway | Service not exposing port 80 | `kubectl get svc -n dev` | Verify Helm chart `service.port` matches container port (8080) and that `targetPort` is set correctly |
| OPA denies all Pods | ConstraintTemplate syntax error | `kubectl get constrainttemplate k8srequiredlabels -o yaml` | Re‑apply the template after fixing RegO syntax |
| Rollout stuck at Canary step | Analysis failure or missing metrics | `kubectl argo rollouts get analysisrun <name> -n dev -o yaml` | Adjust analysis criteria or ensure Prometheus metrics are scraped |
| TLS cert not issued | cert‑manager Issuer not ready | `kubectl describe certificate -n dev` | Check `ClusterIssuer` status; ensure ACME server reachable |

---

## 6. Security Hardening & Production Best Practices

### 6.1 Network Policies (Zero‑Trust Pod‑to‑Pod)

Create a default‑deny policy and then allow only required traffic.

```yaml
# config/flux/base/networkpolicy-default-deny.yaml
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: default-deny-all
  namespace: dev
spec:
  podSelector: {}
  policyTypes:
    - Ingress
    - Egress
```

Allow ingress from the Ingress controller to the app pods:

```yaml
# config/flux/base/networkpolicy-allow-ingress.yaml
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: allow-ingress-nginx
  namespace: dev
spec:
  podSelector: {}
  ingress:
    - from:
        - namespaceSelector:
            matchLabels:
              name: ingress-nginx
      ports:
        - protocol: TCP
          port: 80
        - protocol: TCP
          port: 443
```

Apply the policies via a separate Kustomization (`config/flux/base/kustomization.yaml`) and reference it from both `dev` and `prod` Kustomizations.

### 6.2 RBAC Segregation

Create distinct ServiceAccounts for Flux controllers and bind them to minimal ClusterRoles.

```yaml
# config/flux/base/flux-sa.yaml
apiVersion: v1
kind: ServiceAccount
metadata:
  name: flux
  namespace: flux-system
---
apiVersion: rbac.authorization.k8s.io/v1
kind: ClusterRole
metadata:
  name: flux-view
rules:
  - apiGroups: [""]
    resources: ["pods", "services", "configmaps", "secrets"]
    verbs: ["get", "list", "watch"]
  - apiGroups: ["apps"]
    resources: ["deployments", "statefulsets", "daemonsets"]
    verbs: ["get", "list", "watch"]
---
apiVersion: rbac.authorization.k8s.io/v1
kind: ClusterRoleBinding
metadata:
  name: flux-view-binding
subjects:
  - kind: ServiceAccount
    name: flux
    namespace: flux-system
roleRef:
  kind: ClusterRole
  name: flux-view
  apiGroup: rbac.authorization.k8s.io
```

Update the Flux deployment to use this ServiceAccount (`spec.template.spec.serviceAccountName: flux`).

### 6.3