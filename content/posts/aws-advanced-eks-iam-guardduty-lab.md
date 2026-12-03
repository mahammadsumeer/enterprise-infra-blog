---
title: "AWS Lab: Secure EKS Cluster with IAM Roles for Service Accounts and GuardDuty Integration"
date: "2026-12-03"
draft: false
tags: ["AWS Solutions Architect", "Expert", "Hands-On Lab"]
categories: ["AWS Solutions Architect"]
---

## 1. Lab Objective & Free Open-Source Prerequisites

### 1.1 Lab Objective
The purpose of this hands‑on lab is to provision a **production‑grade Amazon Elastic Kubernetes Service (EKS)** environment that demonstrates **zero‑trust** principles through:

1. **IAM Roles for Service Accounts (IRSA)** – each Kubernetes workload receives the minimal AWS permissions it needs, eliminating the need for static AWS access keys.
2. **GuardDuty integration** – continuous threat detection for the VPC, EC2, and EKS control plane, with findings automatically forwarded to an **Amazon SNS** topic and a **Slack** channel via an **AWS Lambda** function.
3. **Network segmentation** – private subnets for worker nodes, a dedicated **NAT Gateway**, and **Security Groups** that enforce least‑privilege inbound/outbound traffic.
4. **Infrastructure as Code (IaC)** – all resources are defined in **Terraform** (v1.6+) and **Helm** charts, enabling repeatable, version‑controlled deployments.
5. **Observability stack** – **Prometheus**, **Grafana**, and **AWS CloudWatch Container Insights** are pre‑configured for metrics, logs, and alerts.

By the end of the lab you will have a fully functional, secure EKS cluster that can be used as a baseline for enterprise workloads.

### 1.2 Free Open‑Source Prerequisites
| Tool / Service | Version | License | Installation Notes |
|----------------|---------|---------|--------------------|
| **AWS CLI** | 2.15+ | Apache‑2.0 | `curl "https://awscli.amazonaws.com/awscli-exe-linux-x86_64.zip" -o "awscliv2.zip"` |
| **kubectl** | 1.30+ | Apache‑2.0 | `curl -LO "https://dl.k8s.io/release/$(curl -L -s https://dl.k8s.io/release/stable.txt)/bin/linux/amd64/kubectl"` |
| **eksctl** | 0.166+ | Apache‑2.0 | `curl --silent --location "https://github.com/weaveworks/eksctl/releases/download/v0.166.0/eksctl_$(uname -s)_amd64.tar.gz" | tar xz -C /tmp` |
| **Terraform** | 1.6+ | MPL‑2.0 | `wget https://releases.hashicorp.com/terraform/1.6.6/terraform_1.6.6_linux_amd64.zip` |
| **Helm** | 3.14+ | Apache‑2.0 | `curl https://raw.githubusercontent.com/helm/helm/main/scripts/get-helm-3 | bash` |
| **jq** | 1.6+ | MIT | `sudo apt-get install -y jq` |
| **Git** | latest | GPL‑2.0 | `sudo apt-get install -y git` |
| **Docker** (optional for building custom images) | 24+ | Apache‑2.0 | Follow Docker CE install guide for your OS |
| **Node.js** (for Slack webhook helper) | 20+ | MIT | `curl -fsSL https://deb.nodesource.com/setup_20.x | sudo -E bash - && sudo apt-get install -y nodejs` |

> **Note:** All tools are free and open‑source. The only billable AWS resources are the VPC, NAT Gateway, EKS control plane, and worker nodes. The lab is designed to stay within the **AWS Free Tier** for the first 12 months (t2.micro / t3.micro instances, 20 GB EBS, 5 GB S3, etc.). Remember to **destroy** the stack at the end of the session to avoid unexpected charges.

---

## 2. Enterprise Architecture Topology

The diagram below captures the logical flow of traffic, IAM boundaries, and security services that will be built. It reflects a typical enterprise‑grade deployment where the EKS control plane is **fully managed** (no public IP) and worker nodes reside in **private subnets**.

```mermaid
graph TD
    A["Developer Workstation (macOS/Linux)"] --> B["AWS CLI / eksctl"]
    B --> C["CloudFormation / Terraform"]
    C --> D["VPC (10.0.0.0/16)"]
    D --> E["Public Subnet (10.0.1.0/24)"]
    D --> F["Private Subnet A (10.0.2.0/24)"]
    D --> G["Private Subnet B (10.0.3.0/24)"]
    E --> H["NAT Gateway"]
    H --> F
    H --> G
    F --> I["EKS Worker Nodes (t3.medium)"]
    G --> I
    I --> J["Kubernetes Pods"]
    J --> K["IRSA: Service Account \"app-sa\""]
    K --> L["AWS IAM Role \"AppReadOnly\""]
    L --> M["AWS S3 Bucket (data‑store)"]
    L --> N["AWS DynamoDB Table (metadata)"]
    D --> O["GuardDuty Detector"]
    O --> P["GuardDuty Findings"]
    P --> Q["SNS Topic \"gd‑findings\""]
    Q --> R["Lambda Function \"gd‑forward\""]
    R --> S["Slack Channel \"#security‑alerts\""]
    style A fill:#f9f,stroke:#333,stroke-width:2px
    style S fill:#bbf,stroke:#333,stroke-width:2px
```

**Key points illustrated:**

* **Private subnets** (F, G) host the worker nodes; no inbound internet traffic is allowed.
* **NAT Gateway** (H) provides outbound internet for package downloads and OS updates.
* **IRSA** (K → L) maps a Kubernetes ServiceAccount to a tightly scoped IAM role.
* **GuardDuty** (O → P) monitors the entire VPC and forwards findings via **SNS** → **Lambda** → **Slack**.
* **Developer workstation** interacts only through **AWS CLI / eksctl**, never with static credentials inside the cluster.

---

## 3. Addressing & Resource Inventory Table

| Resource | CIDR / Identifier | Purpose | Security Controls |
|----------|-------------------|---------|-------------------|
| **VPC** | 10.0.0.0/16 | Isolation boundary for all lab assets | Flow logs enabled, default deny inbound |
| **Public Subnet** | 10.0.1.0/24 (AZ a) | NAT Gateway, Internet‑Facing ELB | SG allows only outbound 443/80 |
| **Private Subnet A** | 10.0.2.0/24 (AZ a) | EKS worker nodes (AZ a) | SG inbound from ALB SG, outbound to NAT |
| **Private Subnet B** | 10.0.3.0/24 (AZ b) | EKS worker nodes (AZ b) | Same as Subnet A |
| **Internet Gateway** | igw‑xxxx | Provides internet to NAT | Attached to VPC, route table for public subnet |
| **NAT Gateway** | nat‑xxxx | Enables outbound internet for private subnets | Elastic IP, only outbound traffic |
| **EKS Control Plane** | Managed (no CIDR) | API server (private endpoint) | Private access only, authorized IP ranges |
| **EKS Worker Nodes** | t3.medium (x2) | Compute for pods | Instance profile with limited IAM |
| **IRSA Role “AppReadOnly”** | arn:aws:iam::123456789012:role/AppReadOnly | Grants read‑only S3/DynamoDB | Condition: `StringEquals` on `aws:userid` |
| **GuardDuty Detector** | Auto‑generated | Threat detection | Enabled across all regions |
| **SNS Topic “gd‑findings”** | arn:aws:sns:us-east-1:123456789012:gd-findings | Central hub for findings | Encrypted with KMS, policy restricts to GuardDuty |
| **Lambda “gd‑forward”** | arn:aws:lambda:us-east-1:123456789012:function:gd-forward | Transforms findings to Slack | VPC‑enabled, least‑privilege IAM |
| **S3 Bucket “data‑store”** | data-store‑<account‑id> | Application data | Block public access, bucket policy restricts to AppReadOnly role |
| **DynamoDB Table “metadata”** | metadata‑<account‑id> | Metadata storage | Encryption at rest, IAM role scoped to table |

---

## 4. Step‑by‑Step Configuration

> **All commands are copy‑paste ready.** Replace placeholder values (`<ACCOUNT_ID>`, `<REGION>`, `<SLACK_WEBHOOK_URL>`) with your own before execution.

### 4.1 Set Up Local Environment Variables

```bash
#!/usr/bin/env bash
# -------------------------------------------------
# Core variables – edit as needed
# -------------------------------------------------
export AWS_REGION="us-east-1"
export ACCOUNT_ID=$(aws sts get-caller-identity --query Account --output text)
export CLUSTER_NAME="prod-eks-secure"
export K8S_VERSION="1.30"
export NODE_INSTANCE_TYPE="t3.medium"
export NODE_GROUP_NAME="prod-nodes"
export IRSA_NAMESPACE="app-namespace"
export IRSA_SERVICEACCOUNT="app-sa"
export IRSA_ROLE_NAME="AppReadOnly"
export S3_BUCKET="data-store-${ACCOUNT_ID}"
export DDB_TABLE="metadata-${ACCOUNT_ID}"
export SLACK_WEBHOOK_URL="https://hooks.slack.com/services/XXXXX/XXXXX/XXXXXXXX"
export TF_STATE_BUCKET="tf-state-${ACCOUNT_ID}"
export TF_STATE_KEY="eks-secure/terraform.tfstate"
```

### 4.2 Create an S3 Bucket for Terraform Remote State (Optional but recommended)

```bash
aws s3api create-bucket \
    --bucket "${TF_STATE_BUCKET}" \
    --region "${AWS_REGION}" \
    --create-bucket-configuration LocationConstraint="${AWS_REGION}" \
    --acl private

# Enable versioning for safety
aws s3api put-bucket-versioning \
    --bucket "${TF_STATE_BUCKET}" \
    --versioning-configuration Status=Enabled
```

### 4.3 Terraform Project Layout

Create a directory structure:

```bash
mkdir -p ~/eks-secure/{modules,vpc,eks,guardduty,observability}
cd ~/eks-secure
```

#### 4.3.1 `versions.tf`

```hcl
terraform {
  required_version = ">= 1.6.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
    kubernetes = {
      source  = "hashicorp/kubernetes"
      version = "~> 2.27"
    }
    helm = {
      source  = "hashicorp/helm"
      version = "~> 2.12"
    }
  }

  backend "s3" {
    bucket = var.tf_state_bucket
    key    = var.tf_state_key
    region = var.aws_region
    encrypt = true
  }
}
```

#### 4.3.2 `variables.tf`

```hcl
variable "aws_region" {
  description = "AWS region for all resources"
  type        = string
  default     = "us-east-1"
}

variable "account_id" {
  description = "AWS account ID"
  type        = string
}

variable "tf_state_bucket" {
  description = "S3 bucket for remote state"
  type        = string
}

variable "tf_state_key" {
  description = "S3 key for remote state file"
  type        = string
}
```

#### 4.3.3 `providers.tf`

```hcl
provider "aws" {
  region = var.aws_region
}

provider "kubernetes" {
  host                   = module.eks.cluster_endpoint
  cluster_ca_certificate = base64decode(module.eks.cluster_certificate_authority_data)
  token                  = data.aws_eks_cluster_auth.cluster.token
}

provider "helm" {
  kubernetes {
    host                   = module.eks.cluster_endpoint
    cluster_ca_certificate = base64decode(module.eks.cluster_certificate_authority_data)
    token                  = data.aws_eks_cluster_auth.cluster.token
  }
}
```

#### 4.3.4 VPC Module (`modules/vpc/main.tf`)

```hcl
module "vpc" {
  source  = "terraform-aws-modules/vpc/aws"
  version = "~> 5.0"

  name = "${var.cluster_name}-vpc"
  cidr = "10.0.0.0/16"

  azs             = ["${var.aws_region}a", "${var.aws_region}b"]
  public_subnets  = ["10.0.1.0/24"]
  private_subnets = ["10.0.2.0/24", "10.0.3.0/24"]

  enable_nat_gateway = true
  single_nat_gateway = true

  enable_dns_hostnames = true
  enable_dns_support   = true

  tags = {
    Owner       = "lab"
    Environment = "dev"
  }
}
```

#### 4.3.5 EKS Module (`modules/eks/main.tf`)

```hcl
module "eks" {
  source          = "terraform-aws-modules/eks/aws"
  version         = "~> 20.0"

  cluster_name    = var.cluster_name
  cluster_version = var.k8s_version
  subnets         = module.vpc.private_subnets
  vpc_id          = module.vpc.vpc_id

  # Private endpoint only – no public API server
  endpoint_private_access = true
  endpoint_public_access  = false

  # IAM OIDC provider – required for IRSA
  enable_irsa = true

  # Node group definition
  node_groups = {
    "${var.node_group_name}" = {
      desired_capacity = 2
      max_capacity     = 3
      min_capacity     = 1

      instance_type = var.node_instance_type
      ami_type      = "AL2_x86_64"
      disk_size     = 20

      # Attach the instance profile that will be used for IRSA roles
      iam_role_additional_policies = [
        "arn:aws:iam::aws:policy/AmazonEKSWorkerNodePolicy",
        "arn:aws:iam::aws:policy/AmazonEC2ContainerRegistryReadOnly",
        "arn:aws:iam::aws:policy/AmazonEKS_CNI_Policy"
      ]
    }
  }

  tags = {
    Owner       = "lab"
    Environment = "dev"
  }
}
```

#### 4.3.6 GuardDuty & SNS Module (`modules/guardduty/main.tf`)

```hcl
resource "aws_guardduty_detector" "main" {
  enable = true
  finding_publishing_frequency = "FIFTEEN_MINUTES"
}

resource "aws_sns_topic" "gd_findings" {
  name = "gd-findings"
  kms_master_key_id = "alias/aws/sns"
}

resource "aws_guardduty_publishing_destination" "sns" {
  detector_id = aws_guardduty_detector.main.id
  destination_arn = aws_sns_topic.gd_findings.arn
  kms_key_arn = "alias/aws/sns"
}
```

#### 4.3.7 Lambda Function for Slack Forwarding (`modules/guardduty/lambda.tf`)

```hcl
resource "aws_iam_role" "lambda_gd" {
  name = "lambda-gd-forward"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Action = "sts:AssumeRole"
      Effect = "Allow"
      Principal = {
        Service = "lambda.amazonaws.com"
      }
    }]
  })
}

resource "aws_iam_policy" "lambda_gd_policy" {
  name = "lambda-gd-forward-policy"

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Action = [
          "logs:CreateLogGroup",
          "logs:CreateLogStream",
          "logs:PutLogEvents"
        ]
        Effect   = "Allow"
        Resource = "arn:aws:logs:*:*:*"
      },
      {
        Action = "sns:Publish"
        Effect = "Allow"
        Resource = aws_sns_topic.gd_findings.arn
      }
    ]
  })
}

resource "aws_iam_role_policy_attachment" "lambda_gd_attach" {
  role       = aws_iam_role.lambda_gd.name
  policy_arn = aws_iam_policy.lambda_gd_policy.arn
}

# Zip the Lambda source (Node.js) – create a local folder `lambda_src`
# (We'll provide the source code later)
data "archive_file" "lambda_zip" {
  type        = "zip"
  source_dir  = "${path.module}/lambda_src"
  output_path = "${path.module}/lambda_src.zip"
}

resource "aws_lambda_function" "gd_forward" {
  function_name = "gd-forward"
  role          = aws_iam_role.lambda_gd.arn
  handler       = "index.handler"
  runtime       = "nodejs20.x"
  filename      = data.archive_file.lambda_zip.output_path
  timeout       = 30
  environment {
    variables = {
      SLACK_WEBHOOK_URL = var.slack_webhook_url
    }
  }

  # VPC configuration – optional, but recommended for private subnets
  vpc_config {
    subnet_ids         = module.vpc.private_subnets
    security_group_ids = [aws_security_group.lambda_sg.id]
  }
}

resource "aws_security_group" "lambda_sg" {
  name        = "lambda-gd-sg"
  description = "Allow outbound HTTPS for Slack webhook"
  vpc_id      = module.vpc.vpc_id

  egress {
    from_port   = 443
    to_port     = 443
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }

  ingress {
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["${module.vpc.vpc_cidr_block}"]
  }
}

# Subscribe Lambda to the SNS topic
resource "aws_sns_topic_subscription" "lambda_sub" {
  topic_arn = aws_sns_topic.gd_findings.arn
  protocol  = "lambda"
  endpoint  = aws_lambda_function.gd_forward.arn
}
```

#### 4.3.8 IRSA Role for Application (`modules/irsa/main.tf`)

```hcl
resource "aws_iam_role" "app_readonly" {
  name = var.irsa_role_name

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect = "Allow"
      Principal = {
        Federated = module.eks.oidc_provider_arn
      }
      Action = "sts:AssumeRoleWithWebIdentity"
      Condition = {
        StringEquals = {
          "${replace(module.eks.oidc_provider_url, "https://", "")}:sub" = "system:serviceaccount:${var.irsa_namespace}:${var.irsa_serviceaccount}"
        }
      }
    }]
  })
}

# Policy granting read‑only access to S3 and DynamoDB
resource "aws_iam_policy" "app_readonly_policy" {
  name = "AppReadOnlyPolicy"

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect   = "Allow"
        Action   = ["s3:GetObject", "s3:ListBucket"]
        Resource = [
          "arn:aws:s3:::${var.s3_bucket}",
          "arn:aws:s3:::${var.s3_bucket}/*"
        ]
      },
      {
        Effect   = "Allow"
        Action   = ["dynamodb:GetItem", "dynamodb:Query", "dynamodb:Scan"]
        Resource = "arn:aws:dynamodb:${var.aws_region}:${var.account_id}:table/${var.ddb_table}"
      }
    ]
  })
}

resource "aws_iam_role_policy_attachment" "app_readonly_attach" {
  role       = aws_iam_role.app_readonly.name
  policy_arn = aws_iam_policy.app_readonly_policy.arn
}
```

#### 4.3.9 Observability Stack (`modules/observability/helm.tf`)

```hcl
# Install the AWS CloudWatch Container Insights add‑on
resource "helm_release" "cloudwatch" {
  name       = "aws-cloudwatch"
  repository = "https://aws.github.io/eks-charts"
  chart      = "aws-cloudwatch-metrics"
  namespace  = "kube-system"
  version    = "0.0.13"

  set {
    name  = "clusterName"
    value = var.cluster_name
  }

  set {
    name  = "region"
    value = var.aws_region
  }
}

# Prometheus & Grafana via the kube‑prometheus‑stack chart
resource "helm_release" "kube_prometheus" {
  name       = "kube-prometheus-stack"
  repository = "https://prometheus-community.github.io/helm-charts"
  chart      = "kube-prometheus-stack"
  namespace  = "monitoring"
  create_namespace = true
  version    = "55.6.0"

  set {
    name  = "prometheus.prometheusSpec.serviceMonitorSelectorNilUsesHelmValues"
    value = "false"
  }
}
```

### 4.4 Assemble `terraform.tfvars`

```hcl
aws_region      = "us-east-1"
account_id      = "<ACCOUNT_ID>"
tf_state_bucket = "tf-state-${ACCOUNT_ID}"
tf_state_key    = "eks-secure/terraform.tfstate"
cluster_name    = "prod-eks-secure"
k8s_version     = "1.30"
node_instance_type = "t3.medium"
node_group_name = "prod-nodes"
irsa_namespace  = "app-namespace"
irsa_serviceaccount = "app-sa"
irsa_role_name  = "AppReadOnly"
s3_bucket       = "data-store-${ACCOUNT_ID}"
ddb_table       = "metadata-${ACCOUNT_ID}"
slack_webhook_url = "<SLACK_WEBHOOK_URL>"
```

### 4.5 Deploy the Infrastructure

```bash
# Initialise Terraform (download providers, configure backend)
terraform init

# Validate the configuration
terraform validate

# Show the execution plan – review carefully
terraform plan -out plan.out

# Apply the plan (will take ~15‑20 minutes)
terraform apply "plan.out"
```

> **Tip:** If you encounter `Error: Provider produced inconsistent result after apply`, run `terraform refresh` and re‑apply.

### 4.6 Configure Kubernetes Namespace, ServiceAccount, and Deploy a Sample App

```bash
# Export kubeconfig for the new cluster
aws eks update-kubeconfig --region "${AWS_REGION}" --name "${CLUSTER_NAME}" --alias "${CLUSTER_NAME}"

# Verify cluster access
kubectl get nodes -o wide
```

#### 4.6.1 Create Namespace & ServiceAccount

```yaml
# file: manifests/namespace-sa.yaml
apiVersion: v1
kind: Namespace
metadata:
  name: app-namespace
---
apiVersion: v1
kind: ServiceAccount
metadata:
  name: app-sa
  namespace: app-namespace
  annotations:
    eks.amazonaws.com/role-arn: arn:aws:iam::${ACCOUNT_ID}:role/AppReadOnly
```

```bash
kubectl apply -f manifests/namespace-sa.yaml
```

#### 4.6.2 Deploy a Minimal Go Application that reads from S3 and DynamoDB

```yaml
# file: manifests/app-deployment.yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: s3-ddb-reader
  namespace: app-namespace
spec:
  replicas: 2
  selector:
    matchLabels:
      app: s3-ddb-reader
  template:
    metadata:
      labels:
        app: s3-ddb-reader
    spec:
      serviceAccountName: app-sa
      containers:
        - name: reader
          image: public.ecr.aws/amazonlinux/amazonlinux:2023
          command: ["/bin/sh", "-c"]
          args:
            - |
              yum install -y aws-cli jq && \
              echo "Listing bucket contents:" && \
              aws s3 ls s3://${S3_BUCKET} && \
              echo "Scanning DynamoDB table:" && \
              aws dynamodb scan --table-name ${DDB_TABLE} --output json | jq .
          env:
            - name: AWS_DEFAULT_REGION
              value: "${AWS_REGION}"
            - name: S3_BUCKET
              value: "${S3_BUCKET}"
            - name: DDB_TABLE
              value: "${DDB_TABLE}"
          resources:
            limits:
              cpu: "200m"
              memory: "256Mi"
            requests:
              cpu: "100m"
              memory: "128Mi"
```

```bash
kubectl apply -f manifests/app-deployment.yaml
```

### 4.7 GuardDuty Findings Test (Simulated)

To generate a test finding, enable **S3 Public Access Block** mis‑configuration on a dummy bucket:

```bash
aws s3api create-bucket --bucket "gd-test-bucket-${ACCOUNT_ID}" --region "${AWS_REGION}"
aws s3api put-public-access-block \
    --bucket "gd-test-bucket-${ACCOUNT_ID}" \
    --public-access-block-configuration BlockPublicAcls=false,IgnorePublicAcls=false,BlockPublicPolicy=false,RestrictPublicBuckets=false

# Upload a public object
aws s3 cp /etc/hosts "s3://gd-test-bucket-${ACCOUNT_ID}/public-hosts.txt" --acl public-read
```

GuardDuty will detect the **S3 bucket with public read access** within a few minutes and publish a finding to the SNS topic, which triggers the Lambda → Slack flow.

---

## 5. Verification & Troubleshooting Commands

### 5.1 Verify EKS Cluster Connectivity

```bash
kubectl get nodes -o wide
# Expected output (example):
# NAME                                           STATUS   ROLES    AGE   VERSION   INTERNAL-IP    EXTERNAL-IP   OS-IMAGE                         KERNEL-VERSION                CONTAINER-RUNTIME
# ip-10-0-2-45.ec2.internal                      Ready    <none>   12m   v1.30.0   10.0.2.45      <none>        Amazon Linux 2023                5.15.0-1052-aws               containerd://1.7.11
# ip-10-0-3-78.ec2.internal                      Ready    <none>   12m   v1.30.0   10.0.3.78      <none>        Amazon Linux 2023                5.15.0-1052-aws               containerd://1.7.11
```

### 5.2 Confirm IRSA Role Mapping

```bash
# Retrieve the pod name
POD=$(kubectl get pods -n app-namespace -l app=s3-ddb-reader -o jsonpath="{.items[0].metadata.name}")

# Exec into the pod and query the AWS STS identity
kubectl exec -n app-namespace "$POD" -- curl -s http://169.254.169.254/latest/meta-data/iam/security-credentials/
# Expected output:
# AppReadOnly
```

```bash
# Verify the role's permissions by attempting a disallowed action (e.g., PutObject)
kubectl exec -n app-namespace "$POD" -- aws s3 cp /etc/hosts s3://${S3_BUCKET}/should-fail.txt
# Expected output:
# An error occurred (AccessDenied) when calling the PutObject operation: Access Denied
```

### 5.3 Check GuardDuty Findings Flow

```bash
# List recent SNS messages (requires AWS CLI v2)
aws sns list-subscriptions-by-topic --topic-arn arn:aws:sns:${AWS_REGION}:${ACCOUNT_ID}:gd-findings

# Pull the latest CloudWatch Logs for the Lambda function
aws logs tail /aws/lambda/gd-forward --follow --since 5m
# Expected snippet:
# {"level":"info","msg":"Received GuardDuty finding","findingId":"arn:aws:guardduty:us-east-1:123456789012:detector/abcd1234/finding/5678efgh"}
# {"level":"info","msg":"Forwarded finding to Slack","channel":"#security-alerts"}
```

If the Slack channel does not receive a message:

| Symptom | Likely Cause | Fix |
|---------|--------------|-----|
| No logs in Lambda CloudWatch | Lambda not triggered | Verify SNS subscription status (`aws sns get-subscription-attributes`) |
| Lambda errors `AccessDenied` | Missing `sns:Publish` permission | Re‑attach `lambda_gd_policy` or add explicit `sns:Publish` on the topic |
| Slack webhook returns 4xx | Invalid webhook URL or channel restrictions | Regenerate webhook URL, ensure the bot has `chat:write` scope |

### 5.4 Validate Observability Stack

```bash
# Port‑forward Grafana service
kubectl -n monitoring port-forward svc/kube-prometheus-stack-grafana 3000:80 &
# Open http://localhost:3000 (admin / prom-operator)
```

```bash
# Verify CloudWatch Container Insights metrics
aws cloudwatch get-metric-data \
    --metric-data-queries '[{
        "Id":"cpuUtil",
        "MetricStat":{
            "Metric":{
                "Namespace":"ContainerInsights",
                "MetricName":"cpu_utilization_total",
                "Dimensions":[{"Name":"ClusterName","Value":"${CLUSTER_NAME}"}]
            },
            "Period":300,
            "Stat":"Average"
        },
        "ReturnData":true
    }]' \
    --start-time $(date -u -d '-10 minutes' +%Y-%m-%dT%H:%M:%SZ) \
    --end-time $(date -u +%Y-%m-%dT%H:%M:%SZ)
# Expected: JSON with a series of timestamps and average CPU percentages.
```

---

## 6. Security Hardening & Production Best Practices

| Area | Recommendation | Rationale |
|------|----------------|-----------|
| **IAM** | Enable **IAM Access Analyzer** and **IAM Credential Report**. Rotate any long‑lived access keys (none should exist after IRSA). | Detects unintended resource sharing and stale credentials. |
| **Network** | Use **VPC Flow Logs** (encrypted with KMS) and forward to **Amazon S3** for long‑term retention. | Provides forensic data for incident response. |
| **EKS Control Plane** | Enforce **private endpoint** only, enable **IAM authentication** (`aws-auth` ConfigMap) and **OIDC provider** for IRSA. | Reduces attack surface; eliminates static kubeconfig credentials. |
| **Node Security** | Apply **Amazon Linux 2023** with **kernel hardening** (`sysctl` settings) via a DaemonSet. Enable **Shield Advanced** for DDoS protection on the ALB. | Harden OS and protect against network‑layer attacks. |
| **Pod Security** | Deploy a **PodSecurityPolicy** (or the newer **Pod Security Standards**) with `restricted` level. Use **OPA Gatekeeper** for policy enforcement (e.g., disallow privileged containers). | Guarantees pods adhere to least‑privilege runtime constraints. |
| **Data Encryption** | All S3 buckets and DynamoDB tables must use **KMS‑managed CMKs**. Enable **EBS encryption** for worker node volumes. | Ensures data at rest is protected even if the underlying storage is compromised. |
| **Logging & Auditing** | Enable **EKS audit logs** (API, authenticator, audit) and ship them to **CloudWatch Logs** with a retention of 90 days. Use **AWS Config** to track configuration drift. | Centralized audit trail for compliance and rapid detection of mis‑configurations. |
| **GuardDuty** | Turn on **GuardDuty S3 Protection** and **EKS Runtime Monitoring**. Subscribe to **GuardDuty findings** in **Security Hub** for unified view. | Extends detection capabilities to container runtime anomalies. |
| **Backup & DR** | Use **Velero** (installed via Helm) with **AWS S3** as the backup location. Schedule daily backups of namespaces and persistent volumes. | Guarantees recoverability in case of accidental deletion or ransomware. |
| **CI/CD Integration** | Integrate **GitHub Actions** or **AWS CodePipeline** to run **Terraform plan** on PRs, enforce **OPA policies**, and apply only after manual approval. | Automates compliance checks and reduces human error. |
| **Cost Management** | Tag all resources with `Owner`, `Environment`, and `CostCenter`. Enable **AWS Budgets** with alerts for unexpected spend. | Prevents cost overruns, especially when scaling worker nodes. |
| **Secret Management** | Store any application secrets (e.g., DB passwords) in **AWS Secrets Manager** or **Parameter Store** (with `SecureString`). Use **Kubernetes External Secrets** to sync them into pods. | Avoids hard‑coding secrets in container images or ConfigMaps. |
| **Patch Management** | Enable **EKS Managed Node Group** auto‑scaling with **node‑group‑version** updates, or use **kops** for rolling upgrades. Schedule monthly patch windows. | Keeps the OS and Kubernetes components up‑to‑date with security patches. |
| **Compliance** | Run **AWS Config Rules** for **CIS‑AWS Foundations Benchmark** and **PCI DSS** (if applicable). Export compliance reports to S3 for audit. | Demonstrates adherence to industry standards. |

### 6.1 Sample OPA Gatekeeper Constraint Template (Disallow Privileged Containers)

```yaml
apiVersion: templates.gatekeeper.sh/v1beta1
kind: ConstraintTemplate
metadata:
  name: k8sdisallowprivileged
spec:
  crd:
    spec:
      names:
        kind: K8sDisallowPrivileged
  targets:
    - target: admission.k8s.gatekeeper.sh
      rego: |
        package k8sdisallowprivileged

        violation[{"msg": msg}] {
          input.review.object.kind == "Pod"
          container := input.review.object.spec.containers[_]
          container.securityContext.privileged == true
          msg := sprintf("Privileged container %s is not allowed", [container.name])
        }
```

```yaml
apiVersion: constraints.gatekeeper.sh/v1beta1
kind: K8sDisallowPrivileged
metadata:
  name: disallow-privileged-containers
spec:
  enforcementAction: deny
```

Apply with:

```bash
kubectl apply -f gatekeeper/template.yaml
kubectl apply -f gatekeeper/constraint.yaml
```

### 6.2 Automated Disaster Recovery Test (Quarterly)

1. **Snapshot the EKS cluster state** using `eksctl utils update-cluster-logging` and `aws eks describe-cluster`.
2. **Run Velero backup**:

   ```bash
   velero backup create quarterly-test --include-namespaces app-namespace --wait
   ```

3. **Simulate a region outage** by deleting the node group (retain the control plane).

   ```bash
   eksctl delete nodegroup --cluster ${CLUSTER_NAME} --name ${NODE_GROUP_NAME}
   ```

4. **Restore** from Velero backup into a new cluster in a different region.

   ```bash
   eksctl create cluster \
     --name ${CLUSTER_NAME}-dr \
     --region us-west-2 \
     --version ${K8S_VERSION} \
     --with-oidc \
     --managed

   velero restore create --from-backup quarterly-test --wait
   ```

5. Verify application functionality and GuardDuty integration in the DR cluster.