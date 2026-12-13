---
title: "AWS Lab: Deploying a Serverless REST API using Lambda, API Gateway, and DynamoDB"
date: "2026-12-13"
draft: false
tags: ["AWS Solutions Architect", "Beginner", "Hands-On Lab"]
categories: ["AWS Solutions Architect"]
---

## 1. Lab Objective & Free Open-Source Prerequisites

### 1.1 Lab Objective
The purpose of this hands‑on lab is to guide you through the end‑to‑end creation of a **production‑grade serverless REST API** that:

1. **Exposes CRUD endpoints** (`GET`, `POST`, `PUT`, `DELETE`) for an `Orders` resource.
2. **Executes business logic** in an AWS Lambda function written in **Node.js 20.x**.
3. **Persists data** in a **DynamoDB** table with **on‑demand capacity** and **encryption at rest**.
4. **Routes traffic** through **Amazon API Gateway (REST)** with **custom domain**, **CORS**, **request validation**, **usage plans**, and **WAF** integration.
5. **Implements CI/CD** using **AWS SAM** (Serverless Application Model) and **GitHub Actions** (free tier) to demonstrate repeatable, automated deployments.
6. **Applies security hardening**: least‑privilege IAM roles, resource‑based policies, VPC‑endpoint for DynamoDB, and **AWS Secrets Manager** for environment variables.

By the end of the lab you will have a **fully functional, version‑controlled, and auditable** serverless service that can be promoted from a sandbox account to a production account with minimal changes.

### 1.2 Free Open‑Source Prerequisites
| Tool | Minimum Version | Installation Command (Linux/macOS) | Why It’s Needed |
|------|-----------------|-------------------------------------|-----------------|
| **AWS CLI** | 2.13.0+ | `curl "https://awscli.amazonaws.com/awscli-exe-linux-x86_64.zip" -o "awscliv2.zip" && unzip awscliv2.zip && sudo ./aws/install` | Direct interaction with AWS services, credential configuration, and scripting. |
| **AWS SAM CLI** | 1.84.0+ | `brew install aws/tap/aws-sam-cli` (macOS) or follow the Linux installer script from the AWS docs. | Build, test, and package serverless applications locally. |
| **Node.js** | 20.x LTS | `curl -fsSL https://deb.nodesource.com/setup_20.x | sudo -E bash - && sudo apt-get install -y nodejs` | Runtime for Lambda function code and local testing. |
| **Docker** | 24.x | Follow Docker’s official install script for your OS. | Required for SAM’s `--use-container` builds and local Lambda emulation. |
| **Git** | 2.40+ | `sudo apt-get install -y git` | Version control and GitHub Actions integration. |
| **jq** | 1.6+ | `sudo apt-get install -y jq` | JSON parsing for verification scripts. |
| **Python 3.11** | 3.11+ | `sudo apt-get install -y python3 python3-pip` | SAM CLI dependencies and optional test harnesses. |
| **Visual Studio Code** (optional) | latest | Download from Microsoft website. | Rich editing, SAM debugging extensions, and integrated terminal. |

> **Note:** All tools listed above are **free** and open‑source (or provided at no cost by AWS). The lab runs entirely within the **AWS Free Tier** (Lambda 1M requests/month, API Gateway 1M calls/month, DynamoDB 25 GB‑month storage, and 25 GB of data transfer out). Ensure you are using an AWS account that is **eligible for the Free Tier** to avoid unexpected charges.

---

## 2. Enterprise Architecture Topology

The following diagram visualises the logical flow of a request from a consumer (e.g., a web or mobile client) to the data layer, including the security controls that make the architecture production‑ready.

```mermaid
graph TD
    Client["Client (Browser / Mobile)"]
    DNS["Route53 Hosted Zone"]
    CustomDomain["API Custom Domain (example.api.mycompany.com)"]
    APIGW["API Gateway (REST)"]
    WAF["AWS WAF (Managed Rules)"]
    UsagePlan["API Gateway Usage Plan"]
    Lambda["Lambda Function (Node.js)"]
    VPC["VPC (Optional – for private DynamoDB endpoint)"]
    DynamoEndpoint["DynamoDB VPC Endpoint"]
    Dynamo["DynamoDB Table (Orders)"]
    SecretsMgr["Secrets Manager (Env Variables)"]
    CloudWatch["CloudWatch Logs & Metrics"]
    XRay["AWS X‑Ray (Tracing)"]
    IAMRole["IAM Role (Lambda Execution)"]
    IAMPolicy["IAM Policy (Least‑Privilege)"]
    
    Client --> DNS
    DNS --> CustomDomain
    CustomDomain --> WAF
    WAF --> APIGW
    APIGW --> UsagePlan
    UsagePlan --> Lambda
    Lambda --> IAMRole
    IAMRole --> IAMPolicy
    IAMPolicy --> Dynamo
    Lambda --> SecretsMgr
    Lambda --> CloudWatch
    Lambda --> XRay
    Dynamo --> DynamoEndpoint
    DynamoEndpoint --> VPC
```

**Key Architectural Decisions**

| Component | Production‑grade Reason |
|-----------|--------------------------|
| **Custom Domain + Route53** | Provides a stable, corporate‑branded endpoint and enables TLS termination via ACM. |
| **AWS WAF** | Shields the API from OWASP Top‑10 attacks, bots, and IP‑based threats. |
| **Usage Plan + API Keys** | Enforces throttling, quota, and per‑client billing. |
| **Lambda Execution Role** | Scoped to only `dynamodb:PutItem`, `dynamodb:GetItem`, `dynamodb:UpdateItem`, `dynamodb:DeleteItem`, `secretsmanager:GetSecretValue`, and `xray:PutTraceSegments`. |
| **DynamoDB VPC Endpoint** | Guarantees that traffic to the data store never traverses the public internet, reducing latency and attack surface. |
| **Secrets Manager** | Stores database‑level encryption keys, third‑party API tokens, or any runtime secret without hard‑coding them. |
| **CloudWatch + X‑Ray** | Provides observability, latency tracking, and distributed tracing for rapid incident response. |

---

## 3. Addressing & Resource Inventory Table

| Resource | Logical Name | AWS Region | Identifier (ARN/ID) | Purpose |
|----------|--------------|------------|----------------------|---------|
| **S3 Bucket** | `lab-artifacts-bucket` | us-east-1 | `arn:aws:s3:::lab-artifacts-bucket` | Stores SAM packaged artifacts (Lambda zip, Swagger). |
| **IAM Role** | `LambdaOrdersExecutionRole` | us-east-1 | `arn:aws:iam::123456789012:role/LambdaOrdersExecutionRole` | Execution role for Lambda with least‑privilege policies. |
| **IAM Policy** | `LambdaOrdersPolicy` | us-east-1 | `arn:aws:iam::123456789012:policy/LambdaOrdersPolicy` | Inline policy attached to the role. |
| **Lambda Function** | `OrdersHandler` | us-east-1 | `arn:aws:lambda:us-east-1:123456789012:function:OrdersHandler` | Business logic for CRUD operations. |
| **API Gateway** | `OrdersAPI` | us-east-1 | `arn:aws:apigateway:us-east-1::/restapis/abcd1234` | REST API front‑end. |
| **Custom Domain** | `api.mycompany.com` | us-east-1 | `arn:aws:apigateway:us-east-1::/domainnames/api.mycompany.com` | Friendly URL for consumers. |
| **ACM Certificate** | `api.mycompany.com` | us-east-1 | `arn:aws:acm:us-east-1:123456789012:certificate/xxxx-xxxx-xxxx` | TLS termination. |
| **DynamoDB Table** | `Orders` | us-east-1 | `arn:aws:dynamodb:us-east-1:123456789012:table/Orders` | Persistent storage for order records. |
| **DynamoDB VPC Endpoint** | `DDBEndpoint` | us-east-1 | `vpce-0abcd1234efgh5678` | Private connectivity to DynamoDB. |
| **Secrets Manager** | `OrdersAppSecret` | us-east-1 | `arn:aws:secretsmanager:us-east-1:123456789012:secret:OrdersAppSecret-abc123` | Holds environment variables (e.g., encryption key). |
| **WAF WebACL** | `OrdersAPIWebACL` | us-east-1 | `arn:aws:wafv2:us-east-1:123456789012:regional/webacl/OrdersAPIWebACL/abcd1234-ef56-7890-abcd-1234567890ab` | Protects API from common web attacks. |
| **CloudWatch Log Group** | `/aws/lambda/OrdersHandler` | us-east-1 | `arn:aws:logs:us-east-1:123456789012:log-group:/aws/lambda/OrdersHandler:*` | Centralised logging. |
| **X‑Ray Daemon** | `AWSXRayDaemon` | us-east-1 | Managed by Lambda runtime | Distributed tracing. |
| **Route53 Hosted Zone** | `mycompany.com` | us-east-1 | `Z3ABCDEFGHIJKL` | DNS management for custom domain. |

> **Tip:** Replace the placeholder `123456789012` with your own AWS account ID throughout the lab. All resources are created in **us-east-1** to stay within the Free Tier, but you can change the region by updating the `samconfig.toml` file.

---

## 4. Step‑by‑Step Configuration

> **All commands are copy‑paste ready.** They assume you have already configured the AWS CLI with `aws configure` (access key, secret key, default region `us-east-1`, and output format `json`).  
> **All resources are created using AWS SAM** (which internally uses CloudFormation). This ensures repeatability and version control.

### 4.1 Repository Bootstrap

```bash
# 1️⃣ Create a new directory for the lab and initialise a git repo
mkdir serverless-orders-lab && cd serverless-orders-lab
git init

# 2️⃣ Initialise a SAM application (Node.js runtime)
sam init --runtime nodejs20.x --name orders-api --app-template hello-world

# 3️⃣ Remove the default hello‑world function – we will replace it
rm -rf orders-api/src
rm -f orders-api/template.yaml
```

### 4.2 Project Structure

Create the following folder layout:

```bash
mkdir -p src tests
touch src/app.js src/package.json src/handler.js
touch tests/app.test.js
```

**`src/package.json`** (minimal dependencies)

```json
{
  "name": "orders-api",
  "version": "1.0.0",
  "description": "Serverless CRUD API for Orders",
  "main": "handler.js",
  "scripts": {
    "test": "jest",
    "lint": "eslint ."
  },
  "dependencies": {
    "aws-sdk": "^2.1470.0",
    "uuid": "^9.0.1"
  },
  "devDependencies": {
    "jest": "^29.7.0",
    "eslint": "^8.57.0"
  }
}
```

**`src/handler.js`** – core Lambda logic (Node.js 20.x)

```js
// src/handler.js
const { DynamoDBClient, PutItemCommand, GetItemCommand, UpdateItemCommand, DeleteItemCommand } = require("@aws-sdk/client-dynamodb");
const { v4: uuidv4 } = require("uuid");

// Table name is injected via environment variable (secure)
const TABLE_NAME = process.env.ORDERS_TABLE;

// Initialise DynamoDB client – will automatically use VPC endpoint if present
const ddb = new DynamoDBClient({});

/**
 * Helper to build HTTP responses compatible with API Gateway proxy integration.
 */
const buildResponse = (statusCode, body) => ({
  statusCode,
  headers: {
    "Content-Type": "application/json",
    "Access-Control-Allow-Origin": "*", // Adjust for production CORS
    "Access-Control-Allow-Methods": "GET,POST,PUT,DELETE,OPTIONS"
  },
  body: JSON.stringify(body)
});

/**
 * CREATE – POST /orders
 */
exports.createOrder = async (event) => {
  const payload = JSON.parse(event.body);
  const orderId = uuidv4();

  const params = {
    TableName: TABLE_NAME,
    Item: {
      orderId: { S: orderId },
      customerId: { S: payload.customerId },
      amount: { N: payload.amount.toString() },
      status: { S: "PENDING" },
      createdAt: { S: new Date().toISOString() }
    }
  };

  try {
    await ddb.send(new PutItemCommand(params));
    return buildResponse(201, { orderId, message: "Order created" });
  } catch (err) {
    console.error("DynamoDB PutItem error:", err);
    return buildResponse(500, { error: "Could not create order" });
  }
};

/**
 * READ – GET /orders/{orderId}
 */
exports.getOrder = async (event) => {
  const orderId = event.pathParameters.orderId;

  const params = {
    TableName: TABLE_NAME,
    Key: { orderId: { S: orderId } }
  };

  try {
    const data = await ddb.send(new GetItemCommand(params));
    if (!data.Item) {
      return buildResponse(404, { error: "Order not found" });
    }
    // Convert DynamoDB attribute map to plain JSON
    const order = {
      orderId: data.Item.orderId.S,
      customerId: data.Item.customerId.S,
      amount: Number(data.Item.amount.N),
      status: data.Item.status.S,
      createdAt: data.Item.createdAt.S
    };
    return buildResponse(200, order);
  } catch (err) {
    console.error("DynamoDB GetItem error:", err);
    return buildResponse(500, { error: "Could not retrieve order" });
  }
};

/**
 * UPDATE – PUT /orders/{orderId}
 */
exports.updateOrder = async (event) => {
  const orderId = event.pathParameters.orderId;
  const payload = JSON.parse(event.body);

  const params = {
    TableName: TABLE_NAME,
    Key: { orderId: { S: orderId } },
    UpdateExpression: "SET #s = :status, amount = :amt",
    ExpressionAttributeNames: { "#s": "status" },
    ExpressionAttributeValues: {
      ":status": { S: payload.status },
      ":amt": { N: payload.amount.toString() }
    },
    ReturnValues: "ALL_NEW"
  };

  try {
    const result = await ddb.send(new UpdateItemCommand(params));
    const updated = {
      orderId: result.Attributes.orderId.S,
      status: result.Attributes.status.S,
      amount: Number(result.Attributes.amount.N)
    };
    return buildResponse(200, updated);
  } catch (err) {
    console.error("DynamoDB UpdateItem error:", err);
    return buildResponse(500, { error: "Could not update order" });
  }
};

/**
 * DELETE – DELETE /orders/{orderId}
 */
exports.deleteOrder = async (event) => {
  const orderId = event.pathParameters.orderId;

  const params = {
    TableName: TABLE_NAME,
    Key: { orderId: { S: orderId } }
  };

  try {
    await ddb.send(new DeleteItemCommand(params));
    return buildResponse(204, null);
  } catch (err) {
    console.error("DynamoDB DeleteItem error:", err);
    return buildResponse(500, { error: "Could not delete order" });
  }
};
```

### 4.3 SAM Template (`template.yaml`)

```yaml
AWSTemplateFormatVersion: '2010-09-09'
Transform: AWS::Serverless-2016-10-31
Description: >
  Serverless Orders API – production‑grade example using Lambda, API Gateway, DynamoDB,
  Secrets Manager, and WAF.

Globals:
  Function:
    Runtime: nodejs20.x
    Timeout: 10
    MemorySize: 256
    Tracing: Active
    Environment:
      Variables:
        ORDERS_TABLE: !Ref OrdersTable
        # Secrets are fetched at runtime via Secrets Manager SDK; no env var for secret value.

Resources:

  # -------------------------------------------------
  # 1️⃣ DynamoDB Table (On‑Demand, Encryption at Rest)
  # -------------------------------------------------
  OrdersTable:
    Type: AWS::DynamoDB::Table
    Properties:
      TableName: Orders
      BillingMode: PAY_PER_REQUEST
      AttributeDefinitions:
        - AttributeName: orderId
          AttributeType: S
      KeySchema:
        - AttributeName: orderId
          KeyType: HASH
      SSESpecification:
        SSEEnabled: true

  # -------------------------------------------------
  # 2️⃣ IAM Role with Least‑Privilege Policy
  # -------------------------------------------------
  LambdaOrdersExecutionRole:
    Type: AWS::IAM::Role
    Properties:
      RoleName: LambdaOrdersExecutionRole
      AssumeRolePolicyDocument:
        Version: '2012-10-17'
        Statement:
          - Effect: Allow
            Principal:
              Service: lambda.amazonaws.com
            Action: sts:AssumeRole
      ManagedPolicyArns:
        - arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole
      Policies:
        - PolicyName: LambdaOrdersPolicy
          PolicyDocument:
            Version: '2012-10-17'
            Statement:
              - Effect: Allow
                Action:
                  - dynamodb:PutItem
                  - dynamodb:GetItem
                  - dynamodb:UpdateItem
                  - dynamodb:DeleteItem
                Resource: !GetAtt OrdersTable.Arn
              - Effect: Allow
                Action:
                  - secretsmanager:GetSecretValue
                Resource: !Ref OrdersAppSecret
              - Effect: Allow
                Action:
                  - xray:PutTraceSegments
                  - xray:PutTelemetryRecords
                Resource: "*"

  # -------------------------------------------------
  # 3️⃣ Secrets Manager (holds optional encryption key)
  # -------------------------------------------------
  OrdersAppSecret:
    Type: AWS::SecretsManager::Secret
    Properties:
      Name: OrdersAppSecret
      Description: Holds encryption key for order payloads (example)
      SecretString: '{"encryptionKey":"${AWS::NoValue}"}' # Placeholder; you can rotate later.

  # -------------------------------------------------
  # 4️⃣ Lambda Function (single handler with multiple entry points)
  # -------------------------------------------------
  OrdersHandler:
    Type: AWS::Serverless::Function
    Properties:
      FunctionName: OrdersHandler
      CodeUri: src/
      Handler: handler.createOrder   # Default entry point; overridden per route
      Role: !GetAtt LambdaOrdersExecutionRole.Arn
      Environment:
        Variables:
          ORDERS_TABLE: !Ref OrdersTable
      Events:
        CreateOrder:
          Type: Api
          Properties:
            Path: /orders
            Method: post
            RestApiId: !Ref OrdersApi
            RequestModel:
              Model: OrderCreateModel
            RequestValidatorId: !Ref RequestValidator
        GetOrder:
          Type: Api
          Properties:
            Path: /orders/{orderId}
            Method: get
            RestApiId: !Ref OrdersApi
            RequestModel:
              Model: OrderGetModel
            RequestValidatorId: !Ref RequestValidator
        UpdateOrder:
          Type: Api
          Properties:
            Path: /orders/{orderId}
            Method: put
            RestApiId: !Ref OrdersApi
            RequestModel:
              Model: OrderUpdateModel
            RequestValidatorId: !Ref RequestValidator
        DeleteOrder:
          Type: Api
          Properties:
            Path: /orders/{orderId}
            Method: delete
            RestApiId: !Ref OrdersApi

  # -------------------------------------------------
  # 5️⃣ API Gateway (REST) with Custom Domain, WAF, Usage Plan
  # -------------------------------------------------
  OrdersApi:
    Type: AWS::Serverless::Api
    Properties:
      Name: OrdersAPI
      StageName: prod
      EndpointConfiguration: REGIONAL
      DefinitionBody:
        swagger: "2.0"
        info:
          title: "Orders API"
          version: "1.0"
        schemes:
          - https
        paths:
          /orders:
            post:
              x-amazon-apigateway-integration:
                uri: !Sub arn:aws:apigateway:${AWS::Region}:lambda:path/2015-03-31/functions/${OrdersHandler.Arn}/invocations
                httpMethod: POST
                type: aws_proxy
          /orders/{orderId}:
            get:
              x-amazon-apigateway-integration:
                uri: !Sub arn:aws:apigateway:${AWS::Region}:lambda:path/2015-03-31/functions/${OrdersHandler.Arn}/invocations
                httpMethod: POST
                type: aws_proxy
            put:
              x-amazon-apigateway-integration:
                uri: !Sub arn:aws:apigateway:${AWS::Region}:lambda:path/2015-03-31/functions/${OrdersHandler.Arn}/invocations
                httpMethod: POST
                type: aws_proxy
            delete:
              x-amazon-apigateway-integration:
                uri: !Sub arn:aws:apigateway:${AWS::Region}:lambda:path/2015-03-31/functions/${OrdersHandler.Arn}/invocations
                httpMethod: POST
                type: aws_proxy
      MethodSettings:
        - ResourcePath: "/*"
          HttpMethod: "*"
          LoggingLevel: INFO
          DataTraceEnabled: true
          MetricsEnabled: true

  # -------------------------------------------------
  # 6️⃣ Request Models & Validator (to enforce JSON schema)
  # -------------------------------------------------
  OrderCreateModel:
    Type: AWS::ApiGateway::Model
    Properties:
      RestApiId: !Ref OrdersApi
      Name: OrderCreateModel
      ContentType: application/json
      Schema:
        type: object
        required: [customerId, amount]
        properties:
          customerId:
            type: string
          amount:
            type: number

  OrderGetModel:
    Type: AWS::ApiGateway::Model
    Properties:
      RestApiId: !Ref OrdersApi
      Name: OrderGetModel
      ContentType: application/json
      Schema:
        type: object

  OrderUpdateModel:
    Type: AWS::ApiGateway::Model
    Properties:
      RestApiId: !Ref OrdersApi
      Name: OrderUpdateModel
      ContentType: application/json
      Schema:
        type: object
        required: [status, amount]
        properties:
          status:
            type: string
            enum: [PENDING, PROCESSING, COMPLETED, CANCELED]
          amount:
            type: number

  RequestValidator:
    Type: AWS::ApiGateway::RequestValidator
    Properties:
      RestApiId: !Ref OrdersApi
      Name: BodyValidator
      ValidateRequestBody: true
      ValidateRequestParameters: false

  # -------------------------------------------------
  # 7️⃣ Custom Domain & ACM Certificate
  # -------------------------------------------------
  ApiCertificate:
    Type: AWS::CertificateManager::Certificate
    Properties:
      DomainName: api.mycompany.com
      ValidationMethod: DNS
      DomainValidationOptions:
        - DomainName: api.mycompany.com
          HostedZoneId: Z3ABCDEFGHIJKL   # Replace with your hosted zone ID

  ApiCustomDomain:
    Type: AWS::ApiGateway::DomainName
    Properties:
      DomainName: api.mycompany.com
      RegionalCertificateArn: !Ref ApiCertificate
      EndpointConfiguration:
        Types:
          - REGIONAL

  BasePathMapping:
    Type: AWS::ApiGateway::BasePathMapping
    Properties:
      DomainName: !Ref ApiCustomDomain
      RestApiId: !Ref OrdersApi
      Stage: prod

  # -------------------------------------------------
  # 8️⃣ WAF WebACL (Managed Rule Group)
  # -------------------------------------------------
  OrdersAPIWebACL:
    Type: AWS::WAFv2::WebACL
    Properties:
      Name: OrdersAPIWebACL
      Scope: REGIONAL
      DefaultAction:
        Allow: {}
      VisibilityConfig:
        SampledRequestsEnabled: true
        CloudWatchMetricsEnabled: true
        MetricName: OrdersAPIWebACL
      Rules:
        - Name: AWSManagedRulesCommonRuleSet
          Priority: 0
          OverrideAction:
            None: {}
          Statement:
            ManagedRuleGroupStatement:
              VendorName: AWS
              Name: AWSManagedRulesCommonRuleSet
          VisibilityConfig:
            SampledRequestsEnabled: true
            CloudWatchMetricsEnabled: true
            MetricName: AWSManagedRulesCommonRuleSet

  WAFAssociation:
    Type: AWS::WAFv2::WebACLAssociation
    Properties:
      ResourceArn: !Sub arn:aws:apigateway:${AWS::Region}::/restapis/${OrdersApi}/stages/prod
      WebACLArn: !Ref OrdersAPIWebACL

  # -------------------------------------------------
  # 9️⃣ Usage Plan + API Key (Throttling & Quota)
  # -------------------------------------------------
  OrdersAPIKey:
    Type: AWS::ApiGateway::ApiKey
    Properties:
      Name: OrdersAPIKey
      Enabled: true
      StageKeys:
        - RestApiId: !Ref OrdersApi
          StageName: prod

  OrdersUsagePlan:
    Type: AWS::ApiGateway::UsagePlan
    Properties:
      UsagePlanName: OrdersUsagePlan
      Description: "Rate limit 1000 req/min, quota 100k per month"
      ApiStages:
        - ApiId: !Ref OrdersApi
          Stage: prod
      Throttle:
        RateLimit: 1000
        BurstLimit: 2000
      Quota:
        Limit: 100000
        Period: MONTH

  UsagePlanKey:
    Type: AWS::ApiGateway::UsagePlanKey
    Properties:
      KeyId: !Ref OrdersAPIKey
      KeyType: API_KEY
      UsagePlanId: !Ref OrdersUsagePlan

Outputs:
  ApiEndpoint:
    Description: "Invoke URL for Orders API"
    Value: !Sub https://${ApiCustomDomain.DomainName}/prod
  OrdersTableName:
    Description: "DynamoDB table name"
    Value: !Ref OrdersTable
  LambdaFunctionArn:
    Description: "ARN of the Orders Lambda"
    Value: !GetAtt OrdersHandler.Arn
```

### 4.4 Build, Package, and Deploy

```bash
# 1️⃣ Install Node dependencies locally (Docker will be used for Lambda layers)
cd src
npm install
cd ..

# 2️⃣ Validate SAM template (linting)
sam validate

# 3️⃣ Build the application (transpiles, resolves dependencies)
sam build --use-container

# 4️⃣ Package artifacts to S3 (SAM creates a bucket if you don't specify one)
aws s3api create-bucket --bucket lab-artifacts-bucket --region us-east-1 --create-bucket-configuration LocationConstraint=us-east-1

sam package \
  --output-template-file packaged.yaml \
  --s3-bucket lab-artifacts-bucket

# 5️⃣ Deploy (creates a CloudFormation change set and executes it)
sam deploy \
  --template-file packaged.yaml \
  --stack-name orders-api-prod \
  --capabilities CAPABILITY_IAM CAPABILITY_AUTO_EXPAND \
  --region us-east-1 \
  --no-fail-on-empty-changeset \
  --parameter-overrides \
    Environment=prod

# 6️⃣ Capture the API endpoint for later use
API_ENDPOINT=$(aws cloudformation describe-stacks \
  --stack-name orders-api-prod \
  --query "Stacks[0].Outputs[?OutputKey=='ApiEndpoint'].OutputValue" \
  --output text)

echo "✅ API deployed at: $API_ENDPOINT"
```

> **Explanation of flags**  
> - `--use-container` ensures the build runs inside an Amazon Linux container, matching the Lambda runtime.  
> - `CAPABILITY_AUTO_EXPAND` is required because the SAM template uses **AWS::Serverless::Api** which expands into nested stacks.  
> - `--no-fail-on-empty-changeset` prevents the CLI from exiting with an error when no resources need updating (useful for iterative testing).

### 4.5 Adding a VPC Endpoint for DynamoDB (Optional but recommended)

If your organization mandates **private connectivity**, create a VPC endpoint and attach it to the Lambda’s VPC configuration.

```bash
# 1️⃣ Create a minimal VPC (Free Tier eligible)
VPC_ID=$(aws ec2 create-vpc --cidr-block 10.0.0.0/16 --query 'Vpc.VpcId' --output text)
aws ec2 create-tags --resources $VPC_ID --tags Key=Name,Value=OrdersLabVPC

# 2️⃣ Subnet (public for NAT, private for Lambda)
SUBNET_ID=$(aws ec2 create-subnet --vpc-id $VPC_ID --cidr-block 10.0.1.0/24 --query 'Subnet.SubnetId' --output text)
aws ec2 modify-subnet-attribute --subnet-id $SUBNET_ID --map-public-ip-on-launch

# 3️⃣ Internet Gateway & Route Table (required for NAT)
IGW_ID=$(aws ec2 create-internet-gateway --query 'InternetGateway.InternetGatewayId' --output text)
aws ec2 attach-internet-gateway --vpc-id $VPC_ID --internet-gateway-id $IGW_ID
RTB_ID=$(aws ec2 create-route-table --vpc-id $VPC_ID --query 'RouteTable.RouteTableId' --output text)
aws ec2 create-route --route-table-id $RTB_ID --destination-cidr-block 0.0.0.0/0 --gateway-id $IGW_ID
aws ec2 associate-route-table --subnet-id $SUBNET_ID --route-table-id $RTB_ID

# 4️⃣ Create DynamoDB VPC Endpoint (gateway type)
aws ec2 create-vpc-endpoint \
  --vpc-id $VPC_ID \
  --service-name com.amazonaws.us-east-1.dynamodb \
  --route-table-ids $RTB_ID \
  --endpoint-type Gateway

# 5️⃣ Update Lambda configuration to use the VPC
aws lambda update-function-configuration \
  --function-name OrdersHandler \
  --vpc-config SubnetIds=$SUBNET_ID,SecurityGroupIds=$(aws ec2 create-security-group --group-name LambdaSG --description "Lambda SG" --vpc-id $VPC_ID --query 'GroupId' --output text)
```

> **Security Note:** The VPC endpoint automatically enforces **AWS PrivateLink**; no internet traffic is required for DynamoDB calls. Ensure the Lambda security group allows outbound HTTPS (port 443) to the endpoint.

### 4.6 CI/CD with GitHub Actions (Optional)

Create `.github/workflows/deploy.yml`:

```yaml
name: Deploy Serverless Orders API

on:
  push:
    branches: [ main ]

jobs:
  build-deploy:
    runs-on: ubuntu-latest
    permissions:
      id-token: write
      contents: read

    steps:
      - name: Checkout repository
        uses: actions/checkout@v4

      - name: Configure AWS credentials (OIDC)
        uses: aws-actions/configure-aws-credentials@v4
        with:
          role-to-assume: arn:aws:iam::123456789012:role/GitHubActionsDeployRole
          aws-region: us-east-1

      - name: Install Node & SAM
        run: |
          curl -fsSL https://deb.nodesource.com/setup_20.x | sudo -E bash -
          sudo apt-get install -y nodejs
          curl -Lo samcli.zip https://github.com/aws/aws-sam-cli/releases/latest/download/aws-sam-cli-linux-x86_64.zip
          unzip samcli.zip -d sam-installation
          sudo ./sam-installation/install

      - name: Install dependencies
        working-directory: src
        run: npm ci

      - name: Build SAM application
        run: sam build --use-container

      - name: Package SAM artifacts
        run: |
          aws s3api create-bucket --bucket lab-artifacts-bucket --region us-east-1 --create-bucket-configuration LocationConstraint=us-east-1
          sam package --output-template-file packaged.yaml --s3-bucket lab-artifacts-bucket

      - name: Deploy to AWS
        run: |
          sam deploy \
            --template-file packaged.yaml \
            --stack-name orders-api-prod \
            --capabilities CAPABILITY_IAM CAPABILITY_AUTO_EXPAND \
            --region us-east-1 \
            --no-fail-on-empty-changeset
```

*The workflow uses **OIDC federation** to avoid storing static AWS keys in GitHub. Create an IAM role `GitHubActionsDeployRole` with the same permissions as the user that performed the manual `sam deploy`.*

---

## 5. Verification & Troubleshooting Commands

### 5.1 Basic Health Check

```bash
curl -s -o /dev/null -w "%{http_code}" $API_ENDPOINT/orders
# Expected output: 404 (no orders yet) – indicates API is reachable.
```

### 5.2 Create an Order (POST)

```bash
CREATE_RESPONSE=$(curl -s -X POST "$API_ENDPOINT/orders" \
  -H "Content-Type: application/json" \
  -d '{"customerId":"CUST123","amount":199.99}')

echo $CREATE_RESPONSE | jq .
# Expected JSON:
# {
#   "orderId": "a1b2c3d4-5678-90ab-cdef-1234567890ab",
#   "message": "Order created"
# }
```

### 5.3 Retrieve the Order (GET)

```bash
ORDER_ID=$(echo $CREATE_RESPONSE | jq -r .orderId)

GET_RESPONSE=$(curl -s -X GET "$API_ENDPOINT/orders/$ORDER_ID")
echo $GET_RESPONSE | jq .
# Expected JSON:
# {
#   "orderId": "a1b2c3d4-5678-90ab-cdef-1234567890ab",
#   "customerId": "CUST123",
#   "amount": 199.99,
#   "status": "PENDING",
#   "createdAt": "2026-12-13T14:22:31.123Z"
# }
```

### 5.4 Update the Order (PUT)

```bash
UPDATE_RESPONSE=$(curl -s -X PUT "$API_ENDPOINT/orders/$ORDER_ID" \
  -H "Content-Type: application/json" \
  -d '{"status":"PROCESSING","amount":209.99}')
echo $UPDATE_RESPONSE | jq .
# Expected JSON:
# {
#   "orderId": "a1b2c3d4-5678-90ab-cdef-1234567890ab",
#   "status": "PROCESSING",
#   "amount": 209.99
# }
```

### 5.5 Delete the Order (DELETE)

```bash
curl -s -o /dev/null -w "%{http_code}" -X DELETE "$API_ENDPOINT/orders/$ORDER_ID"
# Expected output: 204 (No Content)
```

###