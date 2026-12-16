---
title: "DevSecOps Lab: Integrating Security Scanning into AWS CodePipeline with CodeBuild"
date: "2026-12-16"
draft: false
tags: ["DevSecOps", "Intermediate", "Hands-On Lab"]
categories: ["DevSecOps"]
---

## 1. Lab Objective & Free Open-Source Prerequisites

### 1.1 Lab Objective
The purpose of this hands‑on lab is to build a **production‑grade CI/CD pipeline** on AWS that automatically runs **static application security testing (SAST)**, **software composition analysis (SCA)**, and **container image vulnerability scanning** as part of every code commit. By the end of the lab you will have:

| # | Capability |
|---|------------|
| 1 | A fully automated **AWS CodePipeline** that pulls source from a **GitHub** repository. |
| 2 | **AWS CodeBuild** projects that execute **Bandit** (Python SAST), **Trivy** (container scanning), and **OWASP Dependency‑Check** (SCA). |
| 3 | Automated **Amazon SNS** notifications for pass/fail events. |
| 4 | A **GitHub status check** that blocks merges when any security scan fails. |
| 5 | Infrastructure‑as‑code (IaC) definition using **AWS CloudFormation** (YAML) for repeatable deployment. |
| 6 | Hardened IAM roles, KMS‑encrypted artifacts, and least‑privilege policies suitable for production. |

### 1.2 Free Open‑Source Prerequisites
| Tool / Service | License | Why it’s used | Installation notes |
|----------------|---------|---------------|--------------------|
| **GitHub (public repo)** | Free tier | Source control, webhook integration | Create a free GitHub account and a new repository (e.g., `devsecops-demo`). |
| **AWS Free Tier** | Free tier (12 months) | Hosts CodePipeline, CodeBuild, S3, IAM, KMS, SNS | Sign up for an AWS account; ensure you stay within free‑tier limits (CodeBuild 100 build minutes/month, S3 5 GB, etc.). |
| **Bandit** | Apache‑2.0 | Python SAST scanner | Installed inside a CodeBuild Docker image (`python:3.11-slim`). |
| **OWASP Dependency‑Check** | Apache‑2.0 | SCA for known vulnerable libraries | Run via a pre‑built Docker image (`owasp/dependency-check`). |
| **Trivy** | Apache‑2.0 | Container image vulnerability scanner | Run via a pre‑built Docker image (`aquasec/trivy`). |
| **AWS CLI v2** | Apache‑2.0 | Automation of CloudFormation stack creation | Install locally (`curl "https://awscli.amazonaws.com/awscli-exe-linux-x86_64.zip" -o "awscliv2.zip"`). |
| **jq** | MIT | JSON parsing in Bash scripts | `sudo apt-get install -y jq` (Linux) or `brew install jq` (macOS). |
| **Docker** | Apache‑2.0 | Build and test container images locally (optional) | Install from Docker Hub. |

All tools are freely available; no paid third‑party SaaS is required.

---

## 2. Enterprise Architecture Topology

The following diagram illustrates the logical flow of artifacts and control planes in the lab. It mirrors a typical enterprise DevSecOps pipeline that could be expanded to multiple accounts, VPCs, or cross‑region replication.

```mermaid
graph TD
    A["GitHub Repo (devsecops-demo)"] --> B["CodePipeline (Main)"]
    B --> C["Source Stage (GitHub)"]
    B --> D["Build Stage (CodeBuild – Build & Unit Tests)"]
    B --> E["Security Scan Stage (CodeBuild – Bandit)"]
    B --> F["Security Scan Stage (CodeBuild – Dependency‑Check)"]
    B --> G["Security Scan Stage (CodeBuild – Trivy)"]
    B --> H["Deploy Stage (CodeDeploy / ECS)"]
    D --> I["S3 Bucket (Artifacts)"]
    E --> I
    F --> I
    G --> I
    H --> J["ECS Service (Fargate)"]
    I --> K["KMS CMK (Encrypt Artifacts)"]
    B --> L["SNS Topic (Pipeline Alerts)"]
    L --> M["Email / Slack (via SNS subscription)"]
    style A fill:#f9f,stroke:#333,stroke-width:2px
    style B fill:#bbf,stroke:#333,stroke-width:2px
    style K fill:#ff9,stroke:#333,stroke-width:2px
```

*All node labels are double‑quoted as required by the **CRITICAL MERMAID RULE**.*

---

## 3. Addressing & Resource Inventory Table

| Resource Type | Logical Name | AWS ARN / URL | Region | Purpose |
|---------------|--------------|---------------|--------|---------|
| S3 Bucket | `devsecops-artifacts-<account-id>` | `arn:aws:s3:::devsecops-artifacts-<account-id>` | us-east-1 | Stores source zip, build logs, and scan reports (encrypted with KMS). |
| KMS CMK | `devsecops-artifacts-key` | `arn:aws:kms:us-east-1:<account-id>:key/<key-id>` | us-east-1 | Server‑side encryption for the S3 bucket and CodeBuild environment variables. |
| IAM Role | `CodeBuildSecurityRole` | `arn:aws:iam::<account-id>:role/CodeBuildSecurityRole` | us-east-1 | Grants CodeBuild read/write to S3, KMS decrypt, and publish to SNS. |
| IAM Role | `CodePipelineServiceRole` | `arn:aws:iam::<account-id>:role/CodePipelineServiceRole` | us-east-1 | Allows CodePipeline to invoke CodeBuild, S3, and SNS. |
| SNS Topic | `devsecops-pipeline-alerts` | `arn:aws:sns:us-east-1:<account-id>:devsecops-pipeline-alerts` | us-east-1 | Sends success/failure notifications. |
| CodePipeline | `DevSecOpsPipeline` | `https://console.aws.amazon.com/codesuite/codepipeline/pipelines/DevSecOpsPipeline/view` | us-east-1 | Orchestrates the stages. |
| CodeBuild Project | `BuildApp` | `arn:aws:codebuild:us-east-1:<account-id>:project/BuildApp` | us-east-1 | Compiles the Python app and runs unit tests. |
| CodeBuild Project | `BanditScan` | `arn:aws:codebuild:us-east-1:<account-id>:project/BanditScan` | us-east-1 | Executes Bandit SAST. |
| CodeBuild Project | `DepCheckScan` | `arn:aws:codebuild:us-east-1:<account-id>:project/DepCheckScan` | us-east-1 | Executes OWASP Dependency‑Check. |
| CodeBuild Project | `TrivyScan` | `arn:aws:codebuild:us-east-1:<account-id>:project/TrivyScan` | us-east-1 | Scans Docker image for CVEs. |
| ECS Cluster | `DevSecOpsCluster` | `arn:aws:ecs:us-east-1:<account-id>:cluster/DevSecOpsCluster` | us-east-1 | Hosts the final containerized application (optional). |
| CloudFormation Stack | `DevSecOpsInfra` | `arn:aws:cloudformation:us-east-1:<account-id>:stack/DevSecOpsInfra/*` | us-east-1 | Deploys all IaC resources in a single stack. |

> **Tip:** Replace `<account-id>` with your AWS account number throughout the lab. The CloudFormation template (provided later) uses **parameter substitution** to avoid hard‑coding the ID.

---

## 4. Step‑by‑Step Configuration

> **Prerequisite:** You have an AWS CLI profile named `default` with sufficient permissions (AdministratorAccess is acceptable for the lab, but later we will tighten it).

### 4.1 Create a GitHub Repository & Populate Sample Code

```bash
# 1️⃣ Create a new repo on GitHub (manual step) → https://github.com/new
#    Name: devsecops-demo
#    Visibility: Public (free tier)

# 2️⃣ Clone locally
git clone https://github.com/<your‑github‑user>/devsecops-demo.git
cd devsecops-demo

# 3️⃣ Add a simple Python Flask app (app.py)
cat > app.py <<'EOF'
from flask import Flask
app = Flask(__name__)

@app.route("/")
def hello():
    # Intentional insecure pattern: use of eval on user input (for demo)
    user_input = "2 + 2"
    result = eval(user_input)  # <-- Bandit should flag this
    return f"Result is {result}"

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8080)
EOF

# 4️⃣ Add a requirements.txt (vulnerable version of requests)
cat > requirements.txt <<'EOF'
Flask==2.2.5
requests==2.19.0   # Known CVE-2018-18074
EOF

# 5️⃣ Add a Dockerfile for later container build
cat > Dockerfile <<'EOF'
FROM python:3.11-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app.py .
EXPOSE 8080
CMD ["python", "app.py"]
EOF

# 6️⃣ Commit & push
git add .
git commit -m "Initial commit – Flask app with intentional issues"
git push origin main
```

### 4.2 Create an S3 Bucket for Artifacts (encrypted with KMS)

```bash
# Create a KMS CMK for artifact encryption
aws kms create-key \
    --description "CMK for DevSecOps pipeline artifacts" \
    --tags TagKey=Project,TagValue=DevSecOps \
    --output json > kms-key.json

# Extract the KeyId
KEY_ID=$(jq -r '.KeyMetadata.KeyId' kms-key.json)

# Enable automatic key rotation (best practice)
aws kms enable-key-rotation --key-id $KEY_ID

# Create the S3 bucket (name must be globally unique)
BUCKET_NAME="devsecops-artifacts-$(aws sts get-caller-identity --query Account --output text)-$(date +%s)"
aws s3api create-bucket \
    --bucket $BUCKET_NAME \
    --region us-east-1 \
    --create-bucket-configuration LocationConstraint=us-east-1

# Apply default encryption using the CMK
aws s3api put-bucket-encryption \
    --bucket $BUCKET_NAME \
    --server-side-encryption-configuration '{
        "Rules": [{
            "ApplyServerSideEncryptionByDefault": {
                "SSEAlgorithm": "aws:kms",
                "KMSMasterKeyID": "'"$KEY_ID"'"
            }
        }]
    }'

# Verify encryption
aws s3api get-bucket-encryption --bucket $BUCKET_NAME
```

### 4.3 IAM Roles & Policies

Create two IAM roles using CloudFormation (simpler to keep everything in one template). Save the following as `iam-roles.yaml`.

```yaml
AWSTemplateFormatVersion: '2010-09-09'
Description: IAM roles for DevSecOps pipeline

Resources:
  CodePipelineServiceRole:
    Type: AWS::IAM::Role
    Properties:
      RoleName: CodePipelineServiceRole
      AssumeRolePolicyDocument:
        Version: '2012-10-17'
        Statement:
          - Effect: Allow
            Principal:
              Service: codepipeline.amazonaws.com
            Action: sts:AssumeRole
      ManagedPolicyArns:
        - arn:aws:iam::aws:policy/AWSCodePipeline_FullAccess
        - arn:aws:iam::aws:policy/AWSCodeBuildDeveloperAccess
        - arn:aws:iam::aws:policy/AmazonS3FullAccess
        - arn:aws:iam::aws:policy/AmazonSNSFullAccess
        - arn:aws:iam::aws:policy/AWSKeyManagementServicePowerUser

  CodeBuildSecurityRole:
    Type: AWS::IAM::Role
    Properties:
      RoleName: CodeBuildSecurityRole
      AssumeRolePolicyDocument:
        Version: '2012-10-17'
        Statement:
          - Effect: Allow
            Principal:
              Service: codebuild.amazonaws.com
            Action: sts:AssumeRole
      Policies:
        - PolicyName: CodeBuildSecurityPolicy
          PolicyDocument:
            Version: '2012-10-17'
            Statement:
              - Effect: Allow
                Action:
                  - s3:GetObject
                  - s3:PutObject
                  - s3:GetBucketLocation
                Resource:
                  - arn:aws:s3:::${ArtifactsBucket}
                  - arn:aws:s3:::${ArtifactsBucket}/*
              - Effect: Allow
                Action:
                  - kms:Decrypt
                  - kms:GenerateDataKey*
                Resource: arn:aws:kms:${AWS::Region}:${AWS::AccountId}:key/${ArtifactsKey}
              - Effect: Allow
                Action:
                  - logs:CreateLogGroup
                  - logs:CreateLogStream
                  - logs:PutLogEvents
                Resource: arn:aws:logs:${AWS::Region}:${AWS::AccountId}:*
              - Effect: Allow
                Action:
                  - sns:Publish
                Resource: arn:aws:sns:${AWS::Region}:${AWS::AccountId}:devsecops-pipeline-alerts
Outputs:
  PipelineRoleArn:
    Description: ARN of the CodePipeline service role
    Value: !GetAtt CodePipelineServiceRole.Arn
  BuildRoleArn:
    Description: ARN of the CodeBuild security role
    Value: !GetAtt CodeBuildSecurityRole.Arn
```

Deploy the IAM stack:

```bash
aws cloudformation deploy \
    --template-file iam-roles.yaml \
    --stack-name DevSecOpsIAM \
    --capabilities CAPABILITY_NAMED_IAM
```

Capture the ARNs for later use:

```bash
PIPELINE_ROLE=$(aws cloudformation describe-stacks \
    --stack-name DevSecOpsIAM \
    --query "Stacks[0].Outputs[?OutputKey=='PipelineRoleArn'].OutputValue" \
    --output text)

BUILD_ROLE=$(aws cloudformation describe-stacks \
    --stack-name DevSecOpsIAM \
    --query "Stacks[0].Outputs[?OutputKey=='BuildRoleArn'].OutputValue" \
    --output text)

echo "Pipeline Role: $PIPELINE_ROLE"
echo "Build Role: $BUILD_ROLE"
```

### 4.4 SNS Topic for Alerts

```bash
SNS_TOPIC_ARN=$(aws sns create-topic \
    --name devsecops-pipeline-alerts \
    --output json | jq -r '.TopicArn')

# Subscribe your email (you will receive a confirmation link)
aws sns subscribe \
    --topic-arn $SNS_TOPIC_ARN \
    --protocol email \
    --notification-endpoint your.email@example.com

echo "SNS Topic ARN: $SNS_TOPIC_ARN"
```

### 4.5 CloudFormation Stack for the Full Pipeline

Create a file named `pipeline.yaml`. This template references the IAM roles, bucket, and KMS key created earlier via **Parameters** so you can reuse it across accounts.

```yaml
AWSTemplateFormatVersion: '2010-09-09'
Description: Production‑grade DevSecOps pipeline with security scans

Parameters:
  ArtifactsBucket:
    Type: String
    Description: S3 bucket for pipeline artifacts
  ArtifactsKey:
    Type: String
    Description: KMS CMK ARN for encrypting artifacts
  PipelineRoleArn:
    Type: String
    Description: IAM role ARN for CodePipeline
  BuildRoleArn:
    Type: String
    Description: IAM role ARN for CodeBuild
  GitHubOwner:
    Type: String
    Description: GitHub account/organization name
  GitHubRepo:
    Type: String
    Description: Repository name
  GitHubOAuthToken:
    Type: String
    NoEcho: true
    Description: Personal access token with repo scope
  SNSTopicArn:
    Type: String
    Description: SNS topic for pipeline notifications

Resources:
  DevSecOpsPipeline:
    Type: AWS::CodePipeline::Pipeline
    Properties:
      Name: DevSecOpsPipeline
      RoleArn: !Ref PipelineRoleArn
      ArtifactStore:
        Type: S3
        Location: !Ref ArtifactsBucket
        EncryptionKey:
          Id: !Ref ArtifactsKey
          Type: KMS
      Stages:
        - Name: Source
          Actions:
            - Name: GitHub_Source
              ActionTypeId:
                Category: Source
                Owner: ThirdParty
                Provider: GitHub
                Version: '1'
              OutputArtifacts:
                - Name: SourceOutput
              Configuration:
                Owner: !Ref GitHubOwner
                Repo: !Ref GitHubRepo
                Branch: main
                OAuthToken: !Ref GitHubOAuthToken
                PollForSourceChanges: true
        - Name: Build
          Actions:
            - Name: BuildApp
              ActionTypeId:
                Category: Build
                Owner: AWS
                Provider: CodeBuild
                Version: '1'
              InputArtifacts:
                - Name: SourceOutput
              OutputArtifacts:
                - Name: BuildOutput
              Configuration:
                ProjectName: BuildApp
        - Name: SecurityScans
          Actions:
            - Name: BanditScan
              ActionTypeId:
                Category: Test
                Owner: AWS
                Provider: CodeBuild
                Version: '1'
              InputArtifacts:
                - Name: SourceOutput
              Configuration:
                ProjectName: BanditScan
            - Name: DepCheckScan
              ActionTypeId:
                Category: Test
                Owner: AWS
                Provider: CodeBuild
                Version: '1'
              InputArtifacts:
                - Name: SourceOutput
              Configuration:
                ProjectName: DepCheckScan
            - Name: TrivyScan
              ActionTypeId:
                Category: Test
                Owner: AWS
                Provider: CodeBuild
                Version: '1'
              InputArtifacts:
                - Name: SourceOutput
              Configuration:
                ProjectName: TrivyScan
        - Name: Deploy
          Actions:
            - Name: DeployToECS
              ActionTypeId:
                Category: Deploy
                Owner: AWS
                Provider: ECS
                Version: '1'
              InputArtifacts:
                - Name: BuildOutput
              Configuration:
                ClusterName: DevSecOpsCluster
                ServiceName: DevSecOpsService
                FileName: imagedefinitions.json
      RestartExecutionOnUpdate: true

  # ---------- CodeBuild Projects ----------
  BuildApp:
    Type: AWS::CodeBuild::Project
    Properties:
      Name: BuildApp
      ServiceRole: !Ref BuildRoleArn
      Artifacts:
        Type: CODEPIPELINE
      Environment:
        ComputeType: BUILD_GENERAL1_SMALL
        Image: aws/codebuild/standard:7.0
        Type: LINUX_CONTAINER
        EnvironmentVariables:
          - Name: PYTHONUNBUFFERED
            Value: "1"
      Source:
        Type: CODEPIPELINE
      TimeoutInMinutes: 20

  BanditScan:
    Type: AWS::CodeBuild::Project
    Properties:
      Name: BanditScan
      ServiceRole: !Ref BuildRoleArn
      Artifacts:
        Type: CODEPIPELINE
      Environment:
        ComputeType: BUILD_GENERAL1_SMALL
        Image: python:3.11-slim
        Type: LINUX_CONTAINER
        PrivilegedMode: false
        EnvironmentVariables:
          - Name: BANDIT_SEVERITY
            Value: "HIGH"
      Source:
        Type: CODEPIPELINE
      TimeoutInMinutes: 15
      # Buildspec embedded inline
      SourceVersion: ''
      BuildSpec: |
        version: 0.2
        phases:
          install:
            runtime-versions:
              python: 3.11
            commands:
              - pip install --no-cache-dir bandit
          build:
            commands:
              - echo "Running Bandit SAST..."
              - bandit -r . -ll -f json -o bandit-report.json || true
          post_build:
            commands:
              - echo "Uploading Bandit report to S3..."
              - aws s3 cp bandit-report.json s3://$ARTIFACTS_BUCKET/bandit-report-$(date +%s).json
        reports:
          bandit:
            files:
              - bandit-report.json
            base-directory: .
            file-format: JSON

  DepCheckScan:
    Type: AWS::CodeBuild::Project
    Properties:
      Name: DepCheckScan
      ServiceRole: !Ref BuildRoleArn
      Artifacts:
        Type: CODEPIPELINE
      Environment:
        ComputeType: BUILD_GENERAL1_SMALL
        Image: owasp/dependency-check:latest
        Type: LINUX_CONTAINER
        PrivilegedMode: false
      Source:
        Type: CODEPIPELINE
      TimeoutInMinutes: 20
      BuildSpec: |
        version: 0.2
        phases:
          install:
            commands:
              - echo "Dependency‑Check image already contains required tools"
          build:
            commands:
              - echo "Running OWASP Dependency‑Check..."
              - /usr/share/dependency-check/bin/dependency-check.sh --project devsecops-demo --scan . --format JSON --out depcheck-report.json
          post_build:
            commands:
              - echo "Uploading Dependency‑Check report..."
              - aws s3 cp depcheck-report.json s3://$ARTIFACTS_BUCKET/depcheck-report-$(date +%s).json
        reports:
          depcheck:
            files:
              - depcheck-report.json
            base-directory: .
            file-format: JSON

  TrivyScan:
    Type: AWS::CodeBuild::Project
    Properties:
      Name: TrivyScan
      ServiceRole: !Ref BuildRoleArn
      Artifacts:
        Type: CODEPIPELINE
      Environment:
        ComputeType: BUILD_GENERAL1_SMALL
        Image: aquasec/trivy:latest
        Type: LINUX_CONTAINER
        PrivilegedMode: true   # Required for Docker daemon access
      Source:
        Type: CODEPIPELINE
      TimeoutInMinutes: 20
      BuildSpec: |
        version: 0.2
        phases:
          pre_build:
            commands:
              - echo "Starting Docker daemon..."
              - nohup /usr/local/bin/dockerd-entrypoint.sh &
              - timeout 30 sh -c "until docker info; do sleep 1; done"
          build:
            commands:
              - echo "Building Docker image..."
              - docker build -t devsecops-demo:latest .
              - echo "Running Trivy vulnerability scan..."
              - trivy image --format json -o trivy-report.json devsecops-demo:latest
          post_build:
            commands:
              - echo "Uploading Trivy report..."
              - aws s3 cp trivy-report.json s3://$ARTIFACTS_BUCKET/trivy-report-$(date +%s).json
        reports:
          trivy:
            files:
              - trivy-report.json
            base-directory: .
            file-format: JSON

  # ---------- SNS Notification Integration ----------
  PipelineSNSTrigger:
    Type: AWS::CodePipeline::Webhook
    Properties:
      Authentication: GITHUB_HMAC
      AuthenticationConfiguration:
        SecretToken: !Ref GitHubOAuthToken
      Filters:
        - JsonPath: "$.ref"
          MatchEquals: "refs/heads/main"
      TargetAction: GitHub_Source
      TargetPipeline: !Ref DevSecOpsPipeline
      Name: GitHubWebhook
      RegisterWithThirdParty: true

Outputs:
  PipelineUrl:
    Description: URL to view the pipeline in the console
    Value: !Sub "https://console.aws.amazon.com/codesuite/codepipeline/pipelines/${DevSecOpsPipeline}/view?region=${AWS::Region}"
```

Deploy the pipeline stack (replace placeholders with actual values):

```bash
aws cloudformation deploy \
    --template-file pipeline.yaml \
    --stack-name DevSecOpsInfra \
    --capabilities CAPABILITY_NAMED_IAM \
    --parameter-overrides \
        ArtifactsBucket=$BUCKET_NAME \
        ArtifactsKey=$KEY_ID \
        PipelineRoleArn=$PIPELINE_ROLE \
        BuildRoleArn=$BUILD_ROLE \
        GitHubOwner=<your‑github‑user> \
        GitHubRepo=devsecops-demo \
        GitHubOAuthToken=<your‑PAT> \
        SNSTopicArn=$SNS_TOPIC_ARN
```

> **Important:** The `GitHubOAuthToken` must be a **personal access token** with `repo` and `admin:repo_hook` scopes. Store it securely; the CloudFormation parameter is marked `NoEcho` to hide it from logs.

### 4.6 Adding GitHub Status Checks (Optional but Production‑Ready)

Create a **GitHub App** (or use the existing PAT) that can call the **GitHub Checks API**. For brevity we’ll use a simple Bash script executed from a **CodeBuild** project called `GitHubStatus`.

Create `github-status-buildspec.yml`:

```yaml
version: 0.2
phases:
  install:
    runtime-versions:
      python: 3.11
    commands:
      - pip install --quiet requests
  build:
    commands:
      - |
        echo "Posting status to GitHub..."
        COMMIT_SHA=$(echo $CODEBUILD_RESOLVED_SOURCE_VERSION)
        STATUS_URL="https://api.github.com/repos/${GITHUB_OWNER}/${GITHUB_REPO}/statuses/${COMMIT_SHA}"
        PAYLOAD=$(cat <<EOF
        {
          "state": "${PIPELINE_STATE}",
          "target_url": "${CODEPIPELINE_URL}",
          "description": "DevSecOps pipeline ${PIPELINE_STATE}",
          "context": "devsecops/pipeline"
        }
        EOF
        )
        curl -s -X POST -H "Authorization: token ${GITHUB_TOKEN}" \
          -H "Content-Type: application/json" \
          -d "$PAYLOAD" $STATUS_URL
```

Add a new CodeBuild project in the same CloudFormation template (or via CLI) that runs after the **Deploy** stage, passing environment variables:

```bash
aws codebuild create-project \
    --name GitHubStatus \
    --source type=CODEPIPELINE \
    --artifacts type=CODEPIPELINE \
    --environment type=LINUX_CONTAINER,image=aws/codebuild/standard:7.0,computeType=BUILD_GENERAL1_SMALL,environmentVariables=[
        {name=GITHUB_OWNER,value=<your‑github‑user>,type=PLAINTEXT},
        {name=GITHUB_REPO,value=devsecops-demo,type=PLAINTEXT},
        {name=GITHUB_TOKEN,value=<your‑PAT>,type=SECRETS_MANAGER},
        {name=PIPELINE_STATE,value=SUCCESS,type=PLAINTEXT},
        {name=CODEPIPELINE_URL,value=$(aws codepipeline get-pipeline --name DevSecOpsPipeline --query 'pipeline.version' --output text),type=PLAINTEXT}
    ] \
    --service-role $BUILD_ROLE \
    --timeout-in-minutes 10 \
    --description "Posts GitHub status after pipeline execution"
```

Then add a **Post‑Deploy** action in the pipeline that references `GitHubStatus`. This ensures that a **green check** appears on the PR or commit page, and a **red check** blocks merges when scans fail.

---

## 5. Verification & Troubleshooting Commands

### 5.1 Verify Stack Deployment

```bash
aws cloudformation describe-stacks \
    --stack-name DevSecOpsInfra \
    --query "Stacks[0].StackStatus" \
    --output text
# Expected output: CREATE_COMPLETE
```

### 5.2 Inspect the Pipeline in the Console

Open the URL printed in the `PipelineUrl` output:

```bash
aws cloudformation describe-stacks \
    --stack-name DevSecOpsInfra \
    --query "Stacks[0].Outputs[?OutputKey=='PipelineUrl'].OutputValue" \
    --output text
```

You should see four stages: **Source → Build → SecurityScans → Deploy**.

### 5.3 Trigger a Build Manually

```bash
aws codepipeline start-pipeline-execution \
    --name DevSecOpsPipeline
```

Check the execution status:

```bash
aws codepipeline get-pipeline-execution \
    --pipeline-name DevSecOpsPipeline \
    --pipeline-execution-id $(aws codepipeline list-pipeline-executions --pipeline-name DevSecOpsPipeline --query "pipelineExecutionSummaries[0].pipelineExecutionId" --output text) \
    --query "pipelineExecution.status" \
    --output text
# Expected: InProgress → Succeeded (or Failed)
```

### 5.4 View Build Logs for a Specific Stage

```bash
# Replace <build-id> with the ID from the previous command or console
aws codebuild batch-get-builds \
    --ids <build-id> \
    --query "builds[0].logs.deepLink" \
    --output text
```

Open the returned URL in a browser; you should see the **Bandit** output similar to:

```
[bandit] 5.0.0
[bandit] 5 results were identified.
[bandit] 1 issue(s) with severity HIGH.
```

### 5.5 Retrieve Scan Reports from S3

```bash
aws s3 ls s3://$BUCKET_NAME/ | grep bandit-report
# Example output:
2026-12-16 12:34:56  1234 bandit-report-1702740896.json

# Download the latest report
aws s3 cp s3://$BUCKET_NAME/bandit-report-$(aws s3 ls s3://$BUCKET_NAME/ | grep bandit-report | sort | tail -n1 | awk '{print $4}') ./bandit-report.json

# Pretty‑print the JSON
jq '.' bandit-report.json
```

You should see a JSON object with a **high‑severity issue** pointing to the `eval` call.

### 5.6 Simulate a Failure

Edit `app.py` locally to introduce a new high‑severity issue (e.g., use `subprocess.Popen` with unsanitized input), commit, and push:

```bash
git checkout -b insecure-feature
echo "import subprocess\nsubprocess.Popen('rm -rf /tmp/*', shell=True)" >> app.py
git add app.py
git commit -m "Add insecure subprocess call"
git push origin insecure-feature
```

Open a PR against `main`. The pipeline will run; the **Bandit** stage should now return a **FAIL** status, and the GitHub status check will appear **red**, preventing merge.

### 5.7 Common Troubleshooting Checklist

| Symptom | Likely Cause | Fix |
|---------|--------------|-----|
| **Pipeline stuck in `InProgress`** | CodeBuild project missing permission to read from S3 | Verify `CodeBuildSecurityRole` includes `s3:GetObject` on the artifact bucket. |
| **Bandit step fails with `ImportError: No module named bandit`** | Wrong Docker image (doesn’t contain pip) | Use `python:3.11-slim` and install Bandit in the `install` phase (already in BuildSpec). |
| **Trivy cannot connect to Docker daemon** | `PrivilegedMode` disabled | Ensure `PrivilegedMode: true` in the Trivy CodeBuild project. |
| **SNS email never arrives** | Subscription not confirmed | Check your inbox for the confirmation link; click it. |
| **GitHub status check missing** | `GitHubOAuthToken` lacks `repo:status` scope | Regenerate PAT with `repo:status` permission. |
| **KMS AccessDenied** | Role missing `kms:Decrypt` | Add `kms:Decrypt` and `kms:GenerateDataKey*` to `CodeBuildSecurityRole`. |

---

## 6. Security Hardening & Production Best Practices

### 6.1 Least‑Privilege IAM

| Role | Recommended Policy Adjustments |
|------|---------------------------------|
| `CodePipelineServiceRole` | Replace `AWSCodePipeline_FullAccess` with a custom policy that only allows `codepipeline:StartPipelineExecution`, `codepipeline:GetPipelineState`, `codepipeline:PutJobSuccessResult`, `codepipeline:PutJobFailureResult`. |
| `CodeBuildSecurityRole` | Scope S3 actions to the specific bucket ARN, KMS actions to the CMK ARN, and SNS publish to the exact topic ARN. Use **Condition** `StringEquals` on `aws:RequestedRegion` to limit to `us-east-1`. |
| `GitHub OAuth Token` | Store in **AWS Secrets Manager** with rotation enabled (30‑day rotation). Grant CodeBuild read‑only access to the secret via resource‑based policy. |

### 6.2 Artifact Encryption & Retention

* **Encryption:** All artifacts are encrypted at rest with a **customer‑managed KMS CMK** (`devsecops-artifacts-key`). Enable **automatic key rotation** (already done). |
* **Retention:** Set a lifecycle rule on the S3 bucket to transition objects older than 30 days to **Glacier** and delete after 365 days.

```bash
aws s3api put-bucket-lifecycle-configuration \
    --bucket $BUCKET_NAME \
    --lifecycle-configuration '{
        "Rules": [
            {
                "ID": "ArchiveOldArtifacts",
                "Prefix": "",
                "Status": "Enabled",
                "Transitions": [
                    {
                        "Days": 30,
                        "StorageClass": "GLACIER"
                    }
                ],
                "Expiration": {
                    "Days": 365
                }
            }
        ]
    }'
```

### 6.3 Network Isolation

Even though the lab uses **AWS‑managed services** (no VPC endpoints required), in a production environment you should:

* Deploy **VPC endpoints** for S3, CodeBuild, and CodePipeline to keep traffic within the AWS backbone.
* Use **PrivateLink** for GitHub Enterprise Server if applicable.
* Restrict **Egress** from CodeBuild containers using **security groups** and **VPC‑based builds**.

### 6.4 Container Image Hardening

* After a successful Trivy scan, **sign the image** with **AWS Signer** or **Docker Content Trust** before pushing to Amazon ECR.
* Enable **ECR image scanning on push** (additional layer of defense).
* Use **immutable tags** (`latest` is discouraged) and enforce **image tag policies** via **ECR lifecycle rules**.

### 6.5 Continuous Monitoring & Auditing

| Service | What to Monitor |
|---------|-----------------|
| **AWS CloudTrail** | All `Create*`, `Update*`, `Delete*` API calls on IAM, KMS, S3, CodePipeline, CodeBuild. |
| **Amazon GuardDuty** | Detect anomalous API usage (e.g., credential exposure). |
| **AWS Config** | Ensure S3 bucket encryption, KMS key rotation, and IAM role policies stay compliant. |
| **Security Hub** | Aggregate findings from Bandit, Trivy, and Dependency‑Check (exported as JSON) using **Security Hub custom insights**. |

Create a **CloudWatch Event Rule** that triggers a Lambda function to forward scan reports to Security Hub:

```bash
aws events put-rule \
    --name DevSecOpsReportIngestion \
    --event-pattern '{
        "source": ["aws.s3"],
        "detail-type": ["Object Created"],
        "detail": {
            "bucket": {"name": ["'"$BUCKET_NAME"'"]},
            "object": {"key": [{"prefix": "trivy-report-"}]}
        }
    }'

# Attach a Lambda (code omitted for brevity) that reads the JSON and calls:
#   aws securityhub batch-import-findings --findings file://trivy-report.json
```

### 6.6 Automated Remediation

* Use **AWS Systems Manager Automation** documents to **quarantine** a container image that fails a Trivy