---
title: "DevSecOps Lab: Automated Incident Response with AWS Lambda, CloudWatch Events, and Secrets Manager"
date: "2026-12-07"
draft: false
tags: ["DevSecOps", "Expert", "Hands-On Lab"]
categories: ["DevSecOps"]
---

## 1. Lab Objective & Free Open-Source Prerequisites

### 1.1 Lab Objective
The purpose of this hands‑on lab is to build a **production‑grade, automated incident‑response pipeline** that reacts to AWS GuardDuty findings (or any custom security event) by:

1. **Triggering** an AWS Lambda function via CloudWatch Events (EventBridge).
2. **Fetching** secret credentials (e.g., RDS admin password) from AWS Secrets Manager **without hard‑coding** them.
3. **Executing** a remediation playbook (Python + Boto3) that can:
   - Isolate the compromised EC2 instance (modify its security group).
   - Rotate database credentials.
   - Notify the security operations center (SOC) via SNS → PagerDuty.
4. **Logging** every step to CloudWatch Logs for auditability and compliance.

By the end of the lab you will have a **repeatable IaC template**, a **fully instrumented Lambda**, and a **set of hardening guidelines** that can be promoted to production environments.

### 1.2 Free Open‑Source Prerequisites
| Category | Tool | Reason | Installation |
|----------|------|--------|--------------|
| IaC | **Terraform (v1.6+)** | Declarative provisioning of all AWS resources. | `brew install terraform` (macOS) or download from <https://developer.hashicorp.com/terraform/downloads> |
| Scripting | **Python 3.11** | Lambda runtime & local testing. | `sudo apt-get install python3.11 python3.11-venv` |
| Linting | **tflint** | Terraform linting. | `brew install tflint` |
| Secrets Management (local) | **git‑crypt** | Optional: encrypt local Terraform state files before committing. | `sudo apt-get install git-crypt` |
| CI/CD (optional) | **GitHub Actions** | Demonstrate pipeline automation. | No local install needed – use GitHub. |
| Monitoring | **Grafana Loki (optional)** | Centralised log aggregation for multi‑account setups. | Docker: `docker run -d --name=loki -p 3100:3100 grafana/loki:2.9.1` |
| Documentation | **Hugo (v0.124+)** | Render this lab as a static site. | `brew install hugo` |

> **Note:** All AWS services used (Lambda, EventBridge, Secrets Manager, SNS, GuardDuty) are **free‑tier eligible** for the first 12 months, but you should verify your account limits before proceeding.

---

## 2. Enterprise Architecture Topology

The following diagram visualises the end‑to‑end flow from a security event to remediation and notification. Every node label is wrapped in double quotes as required by the **CRITICAL MERMAID RULE**.

```mermaid
graph TD
    A["GuardDuty Finding (Security Event)"] --> B["EventBridge Rule (GuardDuty → Lambda)"]
    B --> C["Lambda Function (Python – Remediation)"]
    C --> D["Secrets Manager (RDS Admin Credentials)"]
    C --> E["CloudWatch Logs (Remediation Audit)"]
    C --> F["SNS Topic (SOC Alert)"]
    F --> G["PagerDuty Service (Incident Creation)"]
    C --> H["EC2 Instance (Target for Isolation)"]
    C --> I["RDS Instance (Credential Rotation)"]
    H --> J["Security Group (Quarantine SG)"]
    I --> K["RDS Parameter Group (Password Rotation)"]
```

### 2.1 Data Flow Description
1. **GuardDuty** detects a suspicious activity and publishes a finding.
2. **EventBridge** (formerly CloudWatch Events) matches the finding pattern and invokes the **Lambda**.
3. The **Lambda** pulls the latest **RDS admin password** from **Secrets Manager** using a **least‑privilege IAM role**.
4. The Lambda:
   - Calls EC2 APIs to replace the instance’s security group with a **quarantine SG**.
   - Calls RDS APIs to generate a new password, updates the secret, and forces a password reset on the DB.
   - Publishes a concise JSON payload to **SNS**, which forwards it to **PagerDuty** via an HTTP integration.
5. All actions are streamed to **CloudWatch Logs** for forensic analysis.

---

## 3. Address & Resource Inventory Table

| # | Resource Type | Logical Name | AWS Region | CIDR / Identifier | Purpose |
|---|---------------|--------------|------------|-------------------|---------|
| 1 | VPC | `lab-vpc` | us-east-1 | 10.10.0.0/16 | Isolate lab workloads |
| 2 | Subnet (Public) | `lab-public-subnet` | us-east-1 | 10.10.1.0/24 | Host NAT & Bastion |
| 3 | Subnet (Private) | `lab-private-subnet` | us-east-1 | 10.10.2.0/24 | EC2 & RDS (no internet) |
| 4 | Security Group | `sg-quarantine` | us-east-1 | N/A | Deny all inbound/outbound (except CloudWatch) |
| 5 | EC2 Instance | `compromised-instance` | us-east-1 | 10.10.2.10 | Simulated compromised host |
| 6 | RDS Instance (PostgreSQL) | `lab-db` | us-east-1 | N/A | Target for credential rotation |
| 7 | Secrets Manager Secret | `rds-admin-secret` | us-east-1 | N/A | Stores DB admin password |
| 8 | Lambda Function | `incident-response-lambda` | us-east-1 | N/A | Remediation engine |
| 9 | EventBridge Rule | `guardduty-to-lambda` | us-east-1 | N/A | Event trigger |
|10 | SNS Topic | `soc-alert-topic` | us-east-1 | N/A | SOC notification |
|11 | IAM Role | `lambda-ir-role` | us-east-1 | N/A | Least‑privilege execution role |
|12 | CloudWatch Log Group | `/aws/lambda/incident-response` | us-east-1 | N/A | Centralised logging |

---

## 4. Step‑by‑Step Configuration

> **All commands are copy‑paste ready.** Replace placeholder values (e.g., `YOUR_GITHUB_REPO`) with your own identifiers.

### 4.1 Repository Layout

```text
devsecops-lab/
├── README.md
├── terraform/
│   ├── main.tf
│   ├── variables.tf
│   ├── outputs.tf
│   └── lambda/
│       ├── handler.py
│       └── requirements.txt
└── .github/
    └── workflows/
        └── ci-cd.yml
```

### 4.2 Terraform – Provider & Backend

Create `terraform/main.tf`:

```hcl
terraform {
  required_version = ">= 1.6.0"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.30"
    }
  }

  backend "local" {
    path = "terraform.tfstate"
  }
}

provider "aws" {
  region = var.aws_region
}
```

Create `terraform/variables.tf`:

```hcl
variable "aws_region" {
  description = "AWS region for all resources"
  type        = string
  default     = "us-east-1"
}

variable "vpc_cidr" {
  description = "CIDR block for the lab VPC"
  type        = string
  default     = "10.10.0.0/16"
}
```

### 4.3 VPC, Subnets, and Security Groups

Add to `terraform/main.tf` after the provider block:

```hcl
# VPC
resource "aws_vpc" "lab_vpc" {
  cidr_block           = var.vpc_cidr
  enable_dns_hostnames = true
  tags = {
    Name = "lab-vpc"
  }
}

# Public Subnet (for NAT & bastion)
resource "aws_subnet" "public" {
  vpc_id            = aws_vpc.lab_vpc.id
  cidr_block        = cidrsubnet(var.vpc_cidr, 8, 1)
  map_public_ip_on_launch = true
  availability_zone = "${var.aws_region}a"
  tags = { Name = "lab-public-subnet" }
}

# Private Subnet (EC2 + RDS)
resource "aws_subnet" "private" {
  vpc_id            = aws_vpc.lab_vpc.id
  cidr_block        = cidrsubnet(var.vpc_cidr, 8, 2)
  map_public_ip_on_launch = false
  availability_zone = "${var.aws_region}a"
  tags = { Name = "lab-private-subnet" }
}

# Quarantine Security Group (deny all)
resource "aws_security_group" "quarantine_sg" {
  name        = "sg-quarantine"
  description = "Quarantine SG – no inbound/outbound traffic"
  vpc_id      = aws_vpc.lab_vpc.id

  egress {
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = []
  }

  ingress {
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = []
  }

  tags = { Name = "sg-quarantine" }
}
```

### 4.4 EC2 Instance (Simulated Compromise)

```hcl
resource "aws_instance" "compromised" {
  ami                         = data.aws_ami.ubuntu.id
  instance_type               = "t3.micro"
  subnet_id                   = aws_subnet.private.id
  associate_public_ip_address = false
  vpc_security_group_ids      = [aws_security_group.default.id] # default SG allows SSH for lab prep

  tags = {
    Name = "compromised-instance"
  }

  # User data installs the AWS CLI and a dummy script that will be “compromised”
  user_data = <<-EOF
              #!/bin/bash
              apt-get update -y
              apt-get install -y awscli
              echo "Compromised host ready" > /var/log/compromise.log
              EOF
}
```

> **Helper data source** for the latest Ubuntu 22.04 LTS AMI:

```hcl
data "aws_ami" "ubuntu" {
  most_recent = true
  owners      = ["099720109477"] # Canonical
  filter {
    name   = "name"
    values = ["ubuntu/images/hvm-ssd/ubuntu-jammy-22.04-amd64-server-*"]
  }
}
```

### 4.5 RDS PostgreSQL Instance

```hcl
resource "aws_db_subnet_group" "lab_subnet_group" {
  name       = "lab-db-subnet-group"
  subnet_ids = [aws_subnet.private.id]

  tags = { Name = "lab-db-subnet-group" }
}

resource "aws_db_instance" "lab_pg" {
  identifier              = "lab-db"
  engine                  = "postgres"
  engine_version          = "15.5"
  instance_class          = "db.t3.micro"
  allocated_storage       = 20
  username                = "admin"
  password                = random_password.db_admin.result
  db_subnet_group_name    = aws_db_subnet_group.lab_subnet_group.name
  vpc_security_group_ids  = [aws_security_group.default.id]
  skip_final_snapshot     = true
  publicly_accessible     = false
  deletion_protection     = false

  tags = { Name = "lab-db" }
}

resource "random_password" "db_admin" {
  length  = 16
  special = true
}
```

### 4.6 Secrets Manager – Store RDS Admin Password

```hcl
resource "aws_secretsmanager_secret" "rds_admin" {
  name        = "rds-admin-secret"
  description = "RDS admin credentials for lab-db"
  tags = { Environment = "lab" }
}

resource "aws_secretsmanager_secret_version" "rds_admin_version" {
  secret_id = aws_secretsmanager_secret.rds_admin.id
  secret_string = jsonencode({
    username = "admin"
    password = random_password.db_admin.result
    engine   = "postgres"
    host     = aws_db_instance.lab_pg.address
    port     = 5432
    dbname   = "postgres"
  })
}
```

### 4.7 IAM Role for Lambda (Least‑Privilege)

```hcl
resource "aws_iam_role" "lambda_ir_role" {
  name = "lambda-ir-role"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Action    = "sts:AssumeRole"
      Effect    = "Allow"
      Principal = { Service = "lambda.amazonaws.com" }
    }]
  })
}

resource "aws_iam_policy" "lambda_ir_policy" {
  name        = "lambda-ir-policy"
  description = "Permissions required for automated incident response"

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect   = "Allow"
        Action   = [
          "ec2:ModifyInstanceAttribute",
          "ec2:DescribeInstances",
          "ec2:DescribeSecurityGroups",
          "ec2:AuthorizeSecurityGroupIngress",
          "ec2:RevokeSecurityGroupIngress",
          "ec2:CreateTags"
        ]
        Resource = "*"
      },
      {
        Effect   = "Allow"
        Action   = [
          "rds:ModifyDBInstance",
          "rds:DescribeDBInstances",
          "rds:GenerateAuthenticationToken"
        ]
        Resource = "*"
      },
      {
        Effect   = "Allow"
        Action   = [
          "secretsmanager:GetSecretValue",
          "secretsmanager:PutSecretValue",
          "secretsmanager:UpdateSecretVersionStage"
        ]
        Resource = aws_secretsmanager_secret.rds_admin.arn
      },
      {
        Effect   = "Allow"
        Action   = [
          "logs:CreateLogGroup",
          "logs:CreateLogStream",
          "logs:PutLogEvents"
        ]
        Resource = "arn:aws:logs:${var.aws_region}:${data.aws_caller_identity.current.account_id}:log-group:/aws/lambda/*"
      },
      {
        Effect   = "Allow"
        Action   = ["sns:Publish"]
        Resource = aws_sns_topic.soc_alert.arn
      }
    ]
  })
}

resource "aws_iam_role_policy_attachment" "lambda_attach" {
  role       = aws_iam_role.lambda_ir_role.name
  policy_arn = aws_iam_policy.lambda_ir_policy.arn
}
```

Helper data source for account ID:

```hcl
data "aws_caller_identity" "current" {}
```

### 4.8 SNS Topic (SOC Alert)

```hcl
resource "aws_sns_topic" "soc_alert" {
  name = "soc-alert-topic"
  tags = { Environment = "lab" }
}
```

### 4.9 EventBridge Rule (GuardDuty → Lambda)

```hcl
resource "aws_cloudwatch_event_rule" "guardduty_to_lambda" {
  name        = "guardduty-to-lambda"
  description = "Trigger Lambda on GuardDuty high‑severity findings"
  event_pattern = jsonencode({
    source = ["aws.guardduty"]
    detail-type = ["GuardDuty Finding"]
    detail = {
      severity = [{ numeric = [7, 8, 9, 10] }]
    }
  })
}
```

### 4.10 Lambda Function (Python)

Create the directory `terraform/lambda/` and add the following files.

#### `handler.py`

```python
import json
import os
import boto3
import logging
from botocore.exceptions import ClientError

# Configure logger
logger = logging.getLogger()
logger.setLevel(logging.INFO)

# Boto3 clients – will use the Lambda execution role's permissions
ec2 = boto3.client('ec2')
rds = boto3.client('rds')
secrets = boto3.client('secretsmanager')
sns = boto3.client('sns')

# Environment variables (set via Terraform)
SNS_TOPIC_ARN = os.getenv('SNS_TOPIC_ARN')
QUARANTINE_SG_ID = os.getenv('QUARANTINE_SG_ID')
RDS_SECRET_ARN = os.getenv('RDS_SECRET_ARN')
REGION = os.getenv('AWS_REGION', 'us-east-1')

def lambda_handler(event, context):
    logger.info("Received GuardDuty event: %s", json.dumps(event))

    # Extract instance ID from the GuardDuty finding (example payload)
    try:
        finding = event['detail']
        instance_id = finding['resource']['instanceDetails']['instanceId']
        logger.info("Target EC2 instance: %s", instance_id)
    except KeyError as e:
        logger.error("Unable to parse instance ID: %s", e)
        return {"statusCode": 400, "body": "Invalid GuardDuty payload"}

    # 1️⃣ Isolate the EC2 instance
    isolate_instance(instance_id)

    # 2️⃣ Rotate RDS credentials
    rotate_rds_credentials()

    # 3️⃣ Notify SOC via SNS
    notify_soc(instance_id, finding)

    return {"statusCode": 200, "body": "Remediation completed"}

def isolate_instance(instance_id):
    """Replace the instance's SG with the quarantine SG."""
    try:
        # Retrieve current SGs (for audit)
        resp = ec2.describe_instances(InstanceIds=[instance_id])
        current_sgs = resp['Reservations'][0]['Instances'][0]['SecurityGroups']
        logger.info("Current SGs: %s", [sg['GroupId'] for sg in current_sgs])

        # Apply quarantine SG
        ec2.modify_instance_attribute(
            InstanceId=instance_id,
            Groups=[QUARANTINE_SG_ID]
        )
        logger.info("Instance %s moved to quarantine SG %s", instance_id, QUARANTINE_SG_ID)
    except ClientError as e:
        logger.error("Failed to isolate instance: %s", e)
        raise

def rotate_rds_credentials():
    """Generate a new password, update Secrets Manager, and apply to RDS."""
    try:
        # Pull current secret
        secret_val = secrets.get_secret_value(SecretId=RDS_SECRET_ARN)
        secret_dict = json.loads(secret_val['SecretString'])
        old_password = secret_dict['password']
        logger.info("Current DB password retrieved (masked)")

        # Generate a new random password
        new_password = boto3.client('secretsmanager').get_random_password(
            PasswordLength=20,
            ExcludeCharacters='\'"\\/@'  # avoid characters that break connection strings
        )['RandomPassword']

        # Update secret
        secrets.put_secret_value(
            SecretId=RDS_SECRET_ARN,
            SecretString=json.dumps({
                **secret_dict,
                "password": new_password
            })
        )
        logger.info("Secret %s updated with new password", RDS_SECRET_ARN)

        # Apply new password to RDS instance
        rds.modify_db_instance(
            DBInstanceIdentifier=secret_dict['host'].split('.')[0],
            MasterUserPassword=new_password,
            ApplyImmediately=True
        )
        logger.info("RDS instance %s password rotated", secret_dict['host'])
    except ClientError as e:
        logger.error("RDS rotation failed: %s", e)
        raise

def notify_soc(instance_id, finding):
    """Publish a concise JSON payload to SNS."""
    payload = {
        "incident_type": "GuardDutyHighSeverity",
        "instance_id": instance_id,
        "severity": finding.get('severity', 'unknown'),
        "description": finding.get('description', ''),
        "timestamp": finding.get('service', {}).get('eventFirstSeen', ''),
        "region": REGION
    }
    try:
        response = sns.publish(
            TopicArn=SNS_TOPIC_ARN,
            Message=json.dumps(payload),
            Subject="Automated Incident Response – GuardDuty"
        )
        logger.info("SOC notification sent, MessageId: %s", response['MessageId'])
    except ClientError as e:
        logger.error("Failed to publish to SNS: %s", e)
        raise
```

#### `requirements.txt`

```
boto3>=1.34.0
```

### 4.11 Packaging Lambda with Terraform

Add the following to `terraform/main.tf` (after the IAM role definition):

```hcl
# Archive the Lambda code
data "archive_file" "lambda_zip" {
  type        = "zip"
  source_dir  = "${path.module}/lambda"
  output_path = "${path.module}/lambda.zip"
}

resource "aws_lambda_function" "incident_response" {
  function_name = "incident-response-lambda"
  role          = aws_iam_role.lambda_ir_role.arn
  handler       = "handler.lambda_handler"
  runtime       = "python3.11"
  timeout       = 120
  memory_size   = 256

  filename         = data.archive_file.lambda_zip.output_path
  source_code_hash = data.archive_file.lambda_zip.output_base64sha256

  environment {
    variables = {
      SNS_TOPIC_ARN   = aws_sns_topic.soc_alert.arn
      QUARANTINE_SG_ID = aws_security_group.quarantine_sg.id
      RDS_SECRET_ARN   = aws_secretsmanager_secret.rds_admin.arn
      AWS_REGION       = var.aws_region
    }
  }

  tags = { Name = "incident-response-lambda" }
}
```

### 4.12 Wiring EventBridge → Lambda

```hcl
resource "aws_cloudwatch_event_target" "lambda_target" {
  rule      = aws_cloudwatch_event_rule.guardduty_to_lambda.name
  arn       = aws_lambda_function.incident_response.arn
  input_path = "$.detail"
}

# Grant EventBridge permission to invoke Lambda
resource "aws_lambda_permission" "allow_eventbridge" {
  statement_id  = "AllowEventBridgeInvoke"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.incident_response.function_name
  principal     = "events.amazonaws.com"
  source_arn    = aws_cloudwatch_event_rule.guardduty_to_lambda.arn
}
```

### 4.13 Optional – CI/CD Pipeline (GitHub Actions)

Create `.github/workflows/ci-cd.yml`:

```yaml
name: CI/CD – Terraform Apply

on:
  push:
    branches: [ main ]
  pull_request:
    branches: [ main ]

jobs:
  terraform:
    runs-on: ubuntu-latest
    permissions:
      contents: read
      id-token: write   # for OIDC auth to AWS
    steps:
      - name: Checkout repository
        uses: actions/checkout@v4

      - name: Setup Terraform
        uses: hashicorp/setup-terraform@v2
        with:
          terraform_version: "1.6.6"

      - name: Configure AWS credentials (OIDC)
        uses: aws-actions/configure-aws-credentials@v4
        with:
          role-to-assume: arn:aws:iam::${{ secrets.AWS_ACCOUNT_ID }}:role/github-actions-terraform
          aws-region: us-east-1

      - name: Terraform Init
        run: terraform -chdir=terraform init -backend-config="path=terraform.tfstate"

      - name: Terraform Validate
        run: terraform -chdir=terraform validate

      - name: Terraform Plan
        id: plan
        run: terraform -chdir=terraform plan -out=tfplan

      - name: Terraform Apply (auto‑approve)
        if: github.ref == 'refs/heads/main'
        run: terraform -chdir=terraform apply -auto-approve tfplan
```

> **Security note:** The OIDC role `github-actions-terraform` must have **read‑only** permissions on the Terraform state bucket and **write** permissions on the resources defined above.

### 4.14 Deploy the Lab

```bash
# 1️⃣ Clone the repo (replace with your own URL)
git clone https://github.com/YOUR_GITHUB_REPO/devsecops-lab.git
cd devsecops-lab

# 2️⃣ Initialise Terraform (local backend)
terraform -chdir=terraform init

# 3️⃣ Validate the configuration
terraform -chdir=terraform validate

# 4️⃣ Generate an execution plan (review before apply)
terraform -chdir=terraform plan -out=lab.plan

# 5️⃣ Apply the plan (auto‑approve for demo)
terraform -chdir=terraform apply -auto-approve lab.plan
```

> **Expected output snippet** (truncated):
```
aws_vpc.lab_vpc: Creating...
aws_vpc.lab_vpc: Creation complete after 2s [id=vpc-0a1b2c3d4e5f6g7h8]
aws_subnet.public: Creating...
aws_subnet.private: Creating...
...
aws_lambda_function.incident_response: Creation complete after 3s [id=incident-response-lambda]
aws_cloudwatch_event_rule.guardduty_to_lambda: Creation complete after 1s [id=guardduty-to-lambda]
Apply complete! Resources: 20 added, 0 changed, 0 destroyed.
```

---

## 5. Verification & Troubleshooting Commands

### 5.1 Verify GuardDuty is Enabled

```bash
aws guardduty list-detectors --region us-east-1
```

**Expected output:**
```json
{
  "DetectorIds": ["12abc34d567e8f9012g3h4i5j6k7l8m9"]
}
```

If the list is empty, enable GuardDuty:

```bash
aws guardduty create-detector --enable --region us-east-1
```

### 5.2 Simulate a GuardDuty Finding (Test Event)

AWS provides a **sample event** you can push directly to EventBridge:

```bash
aws events put-events --entries file://sample-guardduty-event.json
```

`sample-guardduty-event.json` (place in repo root):

```json
[
  {
    "Source": "aws.guardduty",
    "DetailType": "GuardDuty Finding",
    "Detail": {
      "schemaVersion": "2.0",
      "accountId": "123456789012",
      "region": "us-east-1",
      "id": "sample-finding-001",
      "type": "Recon:EC2/Portscan",
      "severity": 8,
      "resource": {
        "instanceDetails": {
          "instanceId": "i-0abcd1234efgh5678",
          "instanceType": "t3.micro",
          "launchTime": "2026-12-01T12:34:56Z",
          "availabilityZone": "us-east-1a"
        }
      },
      "service": {
        "eventFirstSeen": "2026-12-07T10:00:00Z",
        "eventLastSeen": "2026-12-07T10:05:00Z"
      },
      "description": "Port scanning activity detected."
    }
  }
]
```

> **Replace** `i-0abcd1234efgh5678` with the actual EC2 instance ID created by Terraform (`terraform output compromised_instance_id`).

### 5.3 Check Lambda Execution Logs

```bash
aws logs describe-log-groups --log-group-name-prefix /aws/lambda/incident-response
aws logs tail /aws/lambda/incident-response --since 5m
```

**Sample log excerpt:**
```
START RequestId: 9c8d7e6f-1234-5678-9abc-def012345678 Version: $LATEST
2026-12-07T10:01:12.345Z	INFO	Received GuardDuty event: {"detail":{...}}
2026-12-07T10:01:12.456Z	INFO	Target EC2 instance: i-0abcd1234efgh5678
2026-12-07T10:01:13.001Z	INFO	Instance i-0abcd1234efgh5678 moved to quarantine SG sg-0quarantine1234
2026-12-07T10:01:14.210Z	INFO	Secret rds-admin-secret updated with new password
2026-12-07T10:01:15.678Z	INFO	SOC notification sent, MessageId: a1b2c3d4-5678-90ab-cdef-1234567890ab
END RequestId: 9c8d7e6f-1234-5678-9abc-def012345678
REPORT Duration: 1245.67 ms	Billed Duration: 1300 ms	Memory Size: 256 MB	Max Memory Used: 78 MB
```

### 5.4 Verify EC2 Security Group Change

```bash
aws ec2 describe-instances --instance-ids i-0abcd1234efgh5678 \
  --query 'Reservations[0].Instances[0].SecurityGroups[*].GroupId' --output text
```

**Expected output:** `sg-0quarantine1234`

### 5.5 Verify RDS Credential Rotation

```bash
aws secretsmanager get-secret-value --secret-id rds-admin-secret \
  --query SecretString --output text | jq -r .password
```

The returned password should **not** match the original one generated by Terraform (you can compare with the Terraform output `terraform output db_admin_password`).

### 5.6 Verify SNS → PagerDuty Integration

If you have configured a PagerDuty **Events API V2** integration URL as an HTTPS subscription on the SNS topic, you can inspect the delivery status:

```bash
aws sns get-topic-attributes --topic-arn arn:aws:sns:us-east-1:123456789012:soc-alert-topic \
  --query 'Attributes.SubscriptionArn' --output text
```

Then query CloudWatch Logs for the SNS delivery logs (SNS logs must be enabled in the account). Alternatively, check the PagerDuty incident list for a newly created incident titled **“Automated Incident Response – GuardDuty”**.

### 5.7 Common Troubleshooting Checklist

| Symptom | Likely Cause | Fix |
|---------|--------------|-----|
| Lambda times out (Duration > 120 s) | RDS `ModifyDBInstance` is waiting for a reboot. | Set `ApplyImmediately = false` for production; for lab, increase Lambda timeout to 300 s. |
| `AccessDeniedException` in logs | IAM role missing a permission. | Re‑run `terraform apply` after adding the missing action to `lambda_ir_policy`. |
| No SNS message received | SNS topic not subscribed or subscription endpoint mis‑configured. | Verify SNS subscription status via `aws sns list-subscriptions-by-topic`. |
| EC2 SG not changed | Instance ID mismatch (e.g., using a stale ID). | Use `terraform output compromised_instance_id` to fetch the current ID. |
| Secrets Manager returns `ResourceNotFoundException` | Secret ARN typo in Lambda env vars. | Confirm `RDS_SECRET_ARN` matches the ARN printed by `terraform output rds_admin_secret_arn`. |

---

## 6. Security Hardening & Production Best Practices

### 6.1 IAM – Principle of Least Privilege (PoLP)

| Role | Current Scope | Recommended Tightening |
|------|---------------|------------------------|
| `lambda-ir-role` | `*` on EC2, RDS, Secrets Manager | Scope resources by ARN (e.g., limit EC2 actions to the specific instance ID and quarantine SG). |
| `github-actions-terraform` | Full admin on the lab account | Restrict to `terraform:*` on the specific resource prefixes (`arn:aws:ec2:us-east-1:123456789012:instance/*`). |
| `sns-pagerduty-integration` | `sns:Publish` on all topics | Restrict to `arn:aws:sns:us-east-1:123456789012:soc-alert-topic`. |

**Implementation tip:** Use Terraform `aws_iam_policy_document` data sources to generate fine‑grained policies and attach them via `aws_iam_role_policy`.

### 6.2 Network Segmentation

- **Place the Lambda in a private subnet** with a **VPC endpoint** for Secrets Manager and RDS. This eliminates internet egress and reduces attack surface.
- **Enable VPC Flow Logs** on `lab-vpc` and ship them to an S3 bucket with immutable Object Lock for compliance.

```hcl
resource "aws_vpc_endpoint" "secrets_manager" {
  vpc_id            = aws_vpc.lab_vpc.id
  service_name      = "com.amazonaws.${var.aws_region}.secretsmanager"
  subnet_ids        = [aws_subnet.private.id]
  private_dns_enabled = true
}
```

### 6.3 Secrets Management Enhancements

1. **Enable rotation** on the `rds-admin-secret` with a Lambda rotation function (AWS provides a blueprint). This adds an extra layer of defense if the Lambda in this lab fails.
2. **Use KMS CMK** with a dedicated key policy that only the `lambda-ir-role` can decrypt. Example:

```hcl
resource "aws_kms_key" "lab_key" {
  description = "CMK for lab secrets"
  policy = jsonencode({
    Version = "2012-10-17",
    Statement = [{
      Sid       = "AllowLambdaUse",
      Effect    = "Allow",
      Principal = { AWS = aws_iam_role.lambda_ir_role.arn },
      Action    = ["kms:Decrypt", "kms:GenerateDataKey"],
      Resource  = "*"
    }]
  })
}
```

Then reference the key in the secret:

```hcl
resource "aws_secretsmanager_secret" "rds_admin" {
  name        = "rds-admin-secret"
  kms_key_id  = aws_kms_key.lab_key.id
}
```

### 6.4 Logging, Auditing, and Alerting

| Component | Recommended Settings |
|-----------|----------------------|
| **CloudWatch Logs** | Enable **log retention** of 90 days (`aws_cloudwatch_log_group` with `retention_in_days`). |
| **GuardDuty** | Turn on **S3 protection**, **EKS protection**, and **malware scanning** for broader coverage. |
| **EventBridge** | Add a **dead‑letter queue (DLQ)** (SQS) to capture failed Lambda invocations. |
| **SNS** | Enable **HTTPS subscription** with **TLS 1.2** enforcement. |
| **PagerDuty** | Use **service escalation policies** that route high‑severity incidents to on‑call engineers within 5 minutes. |

### 6.5 Deployment Pipeline Security

1. **Signed commits** – enforce GPG‑signed commits in the GitHub repository to guarantee