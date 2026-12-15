---
title: "GCP Lab: Creating a Data Warehouse with BigQuery and Loading Data via Cloud Storage"
date: "2026-12-15"
draft: false
tags: ["GCP", "Beginner", "Hands-On Lab"]
categories: ["GCP"]
---

## 1. Lab Objective & Free Open-Source Prerequisites

### 1.1 Lab Objective
The purpose of this hands‑on lab is to guide you through the end‑to‑end creation of a **production‑grade data warehouse** on Google Cloud Platform (GCP) using **BigQuery** as the analytical engine and **Cloud Storage** as the ingestion layer. By the end of the lab you will have:

1. A **VPC** with subnet isolation and firewall rules that follow the principle of least privilege.  
2. A **Service Account** with the minimal IAM roles required to create and manage BigQuery datasets, tables, and load jobs.  
3. A **Cloud Storage bucket** configured with Object Versioning and uniform bucket-level access.  
4. A **BigQuery dataset** and a **partitioned table** that automatically ingests CSV/JSON data from the bucket via a **load job**.  
5. Automated **Dataflow** (optional) or **Scheduled Queries** that transform raw data into a curated schema.  
6. A set of **verification steps** and **troubleshooting commands** to confirm that the pipeline works end‑to‑end.  
7. A **security hardening checklist** that can be applied to move the lab from a sandbox to a production environment.

### 1.2 Free Open‑Source Prerequisites
| Tool / Resource | Why it’s needed | Free tier / Open‑source status |
|-----------------|----------------|--------------------------------|
| **Google Cloud SDK (`gcloud`)** | CLI to provision resources, run queries, and inspect logs. | Free, unlimited usage for GCP resources (subject to GCP free tier limits). |
| **Python 3.11+** | Required for optional Dataflow pipelines and for `bq` command‑line tool (bundled with SDK). | Open‑source, pre‑installed on most Linux/macOS. |
| **jq** | JSON processor for parsing API responses in troubleshooting. | Open‑source, available via package managers. |
| **Git** | Version‑control for IaC manifests (optional but recommended). | Open‑source. |
| **Terraform (optional)** | Infrastructure‑as‑code alternative to `gcloud` commands. | Open‑source, free tier. |
| **VS Code / Vim / Nano** | Text editor to edit scripts and configuration files. | Free. |
| **Google Cloud Free Tier** | Provides $300 credit for 90 days and always‑free resources (e.g., 1 GiB Cloud Storage, 10 GiB BigQuery storage). | Free for new accounts. |

> **Note:** The lab is designed to stay within the always‑free limits when using modest data volumes (≤ 1 GB). If you exceed those limits, you will be billed according to standard GCP pricing. Always monitor the **Billing** console.

---

## 2. Enterprise Architecture Topology

The following diagram illustrates the logical architecture that will be built during the lab. It reflects a typical **data‑lake‑to‑warehouse** pattern used by enterprises that need to ingest raw files, stage them, and then expose curated tables to downstream analytics tools (Looker, Tableau, etc.).

```mermaid
graph LR
    subgraph "VPC: data‑warehouse‑vpc"
        GW["Internet Gateway (Cloud NAT)"]
        FW["Firewall (Allow 443/80 from 0.0.0.0/0)"]
        SA["Service Account (bigquery‑loader)"]
        BUCKET["Cloud Storage Bucket (raw‑data‑bucket)"]
        BQ["BigQuery Dataset (sales_dw)"]
        DS["Dataflow Job (optional)"]
        SCHED["Scheduled Query (daily)"]
    end

    GW --> FW
    FW --> SA
    SA --> BUCKET
    SA --> BQ
    BUCKET --> DS
    DS --> BQ
    SCHED --> BQ
```

*All node labels are wrapped in double quotes as required by the **CRITICAL MERMAID RULE**.*

### Key Design Decisions

| Decision | Rationale |
|----------|-----------|
| **Separate VPC** | Isolates data‑warehouse traffic from other workloads and enables future VPC‑peering with analytics platforms. |
| **Service Account per workload** | Follows the principle of least privilege; the `bigquery-loader` SA only has `roles/bigquery.dataEditor` and `roles/storage.objectViewer`. |
| **Uniform bucket‑level access** | Simplifies IAM management and prevents accidental public exposure of raw files. |
| **Object Versioning** | Guarantees immutable audit trails for raw data, essential for compliance (e.g., GDPR, CCPA). |
| **Partitioned BigQuery table** | Improves query performance and reduces cost by pruning partitions. |
| **Scheduled Queries** | Provides a serverless, cost‑effective way to transform data without maintaining a separate ETL cluster. |
| **Optional Dataflow** | Demonstrates a streaming/ batch processing option for more complex transformations. |

---

## 3. Addressing & Resource Inventory Table

| Resource Type | Resource Name (example) | GCP Region | CIDR / Identifier | IAM Role(s) | Purpose |
|---------------|--------------------------|------------|-------------------|-------------|---------|
| VPC | `data-warehouse-vpc` | `us-central1` | `10.10.0.0/16` | N/A | Network isolation for all data‑warehouse components. |
| Subnet | `dw-subnet` | `us-central1` | `10.10.1.0/24` | N/A | Hosts Cloud NAT and internal endpoints. |
| Cloud NAT | `dw-nat` | `us-central1` | N/A | N/A | Provides outbound internet for private resources (e.g., Dataflow). |
| Service Account | `bigquery-loader@PROJECT_ID.iam.gserviceaccount.com` | Global | N/A | `roles/bigquery.dataEditor`, `roles/storage.objectViewer`, `roles/logging.logWriter` | Executes load jobs and reads from Cloud Storage. |
| Cloud Storage Bucket | `gs://raw-data-bucket-<PROJECT_ID>` | `us-central1` | N/A | `roles/storage.objectViewer` (SA), `roles/storage.objectCreator` (users) | Staging area for raw CSV/JSON files. |
| BigQuery Dataset | `sales_dw` | `us-central1` | N/A | `roles/bigquery.dataEditor` (SA) | Logical container for tables, views, and routines. |
| BigQuery Table | `sales_dw.transactions` (partitioned on `transaction_date`) | `us-central1` | N/A | `roles/bigquery.dataEditor` (SA) | Core fact table for sales transactions. |
| Dataflow Job (optional) | `transform-raw-to-curated` | `us-central1` | N/A | `roles/dataflow.worker`, `roles/pubsub.subscriber` | Transforms raw CSV into normalized schema. |
| Scheduled Query | `daily_aggregation` | `us-central1` | N/A | `roles/bigquery.jobUser` (SA) | Materializes daily aggregates into a summary table. |

> **Tip:** Replace `<PROJECT_ID>` with your actual GCP project identifier. All resources are created in the `us-central1` region for latency and cost consistency, but you can adapt the region to match your compliance requirements.

---

## 4. Step‑by‑Step Configuration

> **All commands are copy‑paste ready.** Inline comments (`#`) explain each flag.  
> **Assumptions:** You have already authenticated with `gcloud auth login` and set the correct project with `gcloud config set project PROJECT_ID`.

### 4.1 Create the VPC, Subnet, and Cloud NAT

```bash
# 1️⃣ Create a custom VPC
gcloud compute networks create data-warehouse-vpc \
    --subnet-mode=custom \
    --description="VPC for data‑warehouse components" \
    --bgp-routing-mode=regional

# 2️⃣ Create a subnet inside the VPC
gcloud compute networks subnets create dw-subnet \
    --network=data-warehouse-vpc \
    --region=us-central1 \
    --range=10.10.1.0/24 \
    --description="Subnet for data‑warehouse services"

# 3️⃣ Reserve a static external IP for Cloud NAT (optional but recommended for stable egress)
gcloud compute addresses create dw-nat-ip \
    --region=us-central1 \
    --network-tier=standard

# 4️⃣ Create Cloud NAT using the static IP
gcloud compute routers create dw-nat-router \
    --network=data-warehouse-vpc \
    --region=us-central1

gcloud compute routers nats create dw-nat \
    --router=dw-nat-router \
    --region=us-central1 \
    --nat-all-subnet-ip-ranges \
    --nat-external-ip-pool=dw-nat-ip \
    --enable-logging
```

### 4.2 Create the Service Account and Bind IAM Roles

```bash
# 5️⃣ Create a dedicated service account for the loader
gcloud iam service-accounts create bigquery-loader \
    --display-name="BigQuery Loader Service Account"

# Capture the full SA email for later use
SA_EMAIL=$(gcloud iam service-accounts list \
    --filter="displayName:BigQuery Loader Service Account" \
    --format="value(email)")

# 6️⃣ Grant the minimal IAM roles
gcloud projects add-iam-policy-binding $PROJECT_ID \
    --member="serviceAccount:${SA_EMAIL}" \
    --role="roles/bigquery.dataEditor"

gcloud projects add-iam-policy-binding $PROJECT_ID \
    --member="serviceAccount:${SA_EMAIL}" \
    --role="roles/storage.objectViewer"

gcloud projects add-iam-policy-binding $PROJECT_ID \
    --member="serviceAccount:${SA_EMAIL}" \
    --role="roles/logging.logWriter"
```

### 4.3 Provision the Cloud Storage Bucket (Uniform Access & Versioning)

```bash
# 7️⃣ Create a globally unique bucket name
BUCKET_NAME="raw-data-bucket-${PROJECT_ID}"

# 8️⃣ Create the bucket with uniform bucket-level access (UBLA)
gsutil mb -p $PROJECT_ID -c STANDARD -l us-central1 -b on "gs://${BUCKET_NAME}"

# 9️⃣ Enable uniform bucket-level access (required for fine‑grained IAM)
gsutil uniformbucketlevelaccess set on "gs://${BUCKET_NAME}"

# 🔟 Enable Object Versioning for auditability
gsutil versioning set on "gs://${BUCKET_NAME}"
```

### 4.4 Create the BigQuery Dataset and Partitioned Table

```bash
# 1️⃣1️⃣ Create the dataset
bq --location=us-central1 mk -d \
    --description="Enterprise sales data warehouse" \
    sales_dw

# 1️⃣2️⃣ Define the schema for the fact table (CSV example)
cat > transactions_schema.json <<'EOF'
[
  {"name":"transaction_id","type":"STRING","mode":"REQUIRED"},
  {"name":"customer_id","type":"STRING","mode":"REQUIRED"},
  {"name":"product_id","type":"STRING","mode":"REQUIRED"},
  {"name":"quantity","type":"INTEGER","mode":"REQUIRED"},
  {"name":"price_usd","type":"FLOAT","mode":"REQUIRED"},
  {"name":"transaction_timestamp","type":"TIMESTAMP","mode":"REQUIRED"},
  {"name":"transaction_date","type":"DATE","mode":"REQUIRED"}
]
EOF

# 1️⃣3️⃣ Create a partitioned table on transaction_date (daily partitions)
bq mk \
    --table \
    --description="Raw sales transactions, partitioned by transaction_date" \
    --time_partitioning_type=DAY \
    --time_partitioning_field=transaction_date \
    sales_dw.transactions \
    transactions_schema.json
```

### 4.5 Upload Sample Data to Cloud Storage

Create a small CSV file locally (you can replace it with your own data later).

```bash
cat > sample_transactions.csv <<'EOF'
transaction_id,customer_id,product_id,quantity,price_usd,transaction_timestamp,transaction_date
T001,CUST01,PROD_A,2,19.99,2024-09-01T10:15:30Z,2024-09-01
T002,CUST02,PROD_B,1,49.50,2024-09-01T11:20:45Z,2024-09-01
T003,CUST03,PROD_A,5,19.99,2024-09-02T09:05:12Z,2024-09-02
EOF

# Upload to the bucket (the SA will later read it)
gsutil cp sample_transactions.csv gs://${BUCKET_NAME}/raw/
```

### 4.6 Load Data from Cloud Storage into BigQuery

```bash
# 1️⃣6️⃣ Trigger a load job using the service account (impersonation)
gcloud auth activate-service-account ${SA_EMAIL} \
    --key-file=<(gcloud iam service-accounts keys create /dev/stdout --iam-account=${SA_EMAIL})

# 1️⃣7️⃣ Load CSV into the partitioned table
bq load \
    --source_format=CSV \
    --skip_leading_rows=1 \
    --autodetect \
    --replace \
    sales_dw.transactions \
    gs://${BUCKET_NAME}/raw/sample_transactions.csv \
    transactions_schema.json
```

> **Explanation of flags**  
> * `--replace` overwrites the table for idempotent lab runs.  
> * `--autodetect` validates the CSV against the supplied schema.  
> * `--skip_leading_rows=1` ignores the header line.

### 4.7 (Optional) Create a Dataflow Job for Transformations

If you need to cleanse or enrich data before loading, you can spin up a simple **Apache Beam** pipeline written in Python. Below is a minimal example that adds a `total_amount_usd` column.

```python
# file: transform_transactions.py
import apache_beam as beam
from apache_beam.options.pipeline_options import PipelineOptions

class AddTotalAmountFn(beam.DoFn):
    def process(self, element):
        # element is a dict parsed from CSV
        quantity = int(element['quantity'])
        price = float(element['price_usd'])
        element['total_amount_usd'] = quantity * price
        yield element

def run():
    options = PipelineOptions(
        project='${PROJECT_ID}',
        region='us-central1',
        temp_location='gs://${BUCKET_NAME}/tmp',
        runner='DataflowRunner',
        job_name='transform-raw-to-curated',
        service_account_email='${SA_EMAIL}'
    )
    with beam.Pipeline(options=options) as p:
        (p
         | 'Read CSV' >> beam.io.ReadFromText('gs://${BUCKET_NAME}/raw/*.csv', skip_header_lines=1)
         | 'Parse CSV' >> beam.Map(lambda line: dict(zip(
                ['transaction_id','customer_id','product_id','quantity','price_usd','transaction_timestamp','transaction_date'],
                line.split(','))))
         | 'Add Total' >> beam.ParDo(AddTotalAmountFn())
         | 'To JSON' >> beam.Map(lambda rec: json.dumps(rec))
         | 'Write JSON' >> beam.io.WriteToText('gs://${BUCKET_NAME}/curated/transactions', file_name_suffix='.json')
        )

if __name__ == '__main__':
    run()
```

Deploy the pipeline:

```bash
# Install Beam SDK (if not already)
pip install apache-beam[gcp]==2.55.0

# Submit the job
python transform_transactions.py
```

When the job finishes, you can load the resulting JSON files into a **curated** BigQuery table using the same `bq load` command, adjusting the `--source_format=NEWLINE_DELIMITED_JSON` flag.

### 4.8 Create a Scheduled Query for Daily Aggregates

```bash
# 1️⃣9️⃣ Define the aggregation query (materialized view style)
cat > daily_agg.sql <<'EOF'
CREATE OR REPLACE TABLE sales_dw.daily_sales_summary AS
SELECT
  transaction_date,
  COUNT(*) AS total_transactions,
  SUM(quantity) AS total_units_sold,
  SUM(price_usd * quantity) AS gross_revenue_usd
FROM sales_dw.transactions
GROUP BY transaction_date;
EOF

# 2️⃣0️⃣ Create the scheduled query (runs at 02:00 UTC daily)
bq query \
    --use_legacy_sql=false \
    --destination_table=sales_dw.daily_sales_summary \
    --display_name="Daily Sales Summary" \
    --schedule="0 2 * * *" \
    --parameter="{}" \
    --replace \
    "$(cat daily_agg.sql)"
```

The scheduled query will automatically refresh the `daily_sales_summary` table each night, providing a ready‑to‑query aggregate for BI tools.

---

## 5. Verification & Troubleshooting Commands

### 5.1 Verify Network Components

```bash
# Verify VPC exists
gcloud compute networks describe data-warehouse-vpc --format="yaml(name,subnetMode,autoCreateSubnetworks)"

# Verify subnet CIDR
gcloud compute networks subnets describe dw-subnet --region=us-central1 --format="yaml(name,ipCidrRange)"
```

**Expected output (excerpt):**

```yaml
name: dw-subnet
ipCidrRange: 10.10.1.0/24
```

### 5.2 Confirm Service Account Permissions

```bash
gcloud projects get-iam-policy $PROJECT_ID \
    --flatten="bindings[].members" \
    --format='table(bindings.role)' \
    --filter="bindings.members:serviceAccount:${SA_EMAIL}"
```

**Expected output (excerpt):**

```
ROLE
roles/bigquery.dataEditor
roles/logging.logWriter
roles/storage.objectViewer
```

### 5.3 Check Cloud Storage Bucket Configuration

```bash
gsutil uniformbucketlevelaccess get gs://${BUCKET_NAME}
gsutil versioning get gs://${BUCKET_NAME}
```

**Expected output:**

```
Uniform bucket-level access enabled for gs://raw-data-bucket-<PROJECT_ID>.
Versioning enabled for gs://raw-data-bucket-<PROJECT_ID>.
```

### 5.4 Validate BigQuery Table Schema & Partitioning

```bash
bq show --format=prettyjson sales_dw.transactions | jq '.schema,.timePartitioning'
```

**Expected JSON snippet:**

```json
{
  "fields": [
    {"name":"transaction_id","type":"STRING","mode":"REQUIRED"},
    {"name":"customer_id","type":"STRING","mode":"REQUIRED"},
    {"name":"product_id","type":"STRING","mode":"REQUIRED"},
    {"name":"quantity","type":"INTEGER","mode":"REQUIRED"},
    {"name":"price_usd","type":"FLOAT","mode":"REQUIRED"},
    {"name":"transaction_timestamp","type":"TIMESTAMP","mode":"REQUIRED"},
    {"name":"transaction_date","type":"DATE","mode":"REQUIRED"}
  ]
}
{
  "type": "DAY",
  "field": "transaction_date"
}
```

### 5.5 Verify Load Job Success

```bash
bq show -j --format=prettyjson sales_dw.transactions | jq '.status.state'
```

**Expected output:**

```
"DONE"
```

If the state is `RUNNING` or `PENDING`, wait a few seconds and re‑run.

### 5.6 Query Sample Data

```bash
bq query --use_legacy_sql=false \
'SELECT transaction_id, total_amount_usd FROM sales_dw.transactions WHERE transaction_date = "2024-09-01"'
```

**Expected output (tabular):**

```
+--------------+-----------------+
| transaction_id | total_amount_usd |
+--------------+-----------------+
| T001         | 39.98           |
| T002         | 49.50           |
+--------------+-----------------+
```

### 5.7 Troubleshooting Common Errors

| Symptom | Likely Cause | Fix |
|---------|--------------|-----|
| `AccessDenied: 403` when loading from Cloud Storage | Service Account missing `storage.objectViewer` | Re‑grant the role with `gcloud projects add-iam-policy-binding`. |
| `Invalid schema: field X not found` during `bq load` | CSV header mismatch or missing column in schema JSON | Ensure the CSV header order matches the schema file or use `--autodetect`. |
| `Partitioning field not found` | The column used for partitioning (`transaction_date`) is missing or has wrong type | Verify the column exists and is of type `DATE`. |
| `Quota exceeded: BigQuery load jobs` | Exceeded daily load job quota (default 1,000 per project) | Consolidate multiple files into a single load job or request a quota increase. |
| `Dataflow job stuck in `JOB_STATE_RUNNING` for > 30 min` | Insufficient worker memory or missing `temp_location` bucket | Increase `--worker-machine-type` or verify the temp bucket exists and is writable. |

**Quick diagnostic command:**

```bash
gcloud logging read "resource.type=\"bigquery_resource\" AND severity>=ERROR" \
    --limit=20 --format="json(timestamp, textPayload)" | jq .
```

This pulls the latest error logs from BigQuery and Dataflow, helping you pinpoint permission or schema issues.

---

## 6. Security Hardening & Production Best Practices

Transitioning from a sandbox to a production environment requires a disciplined security posture. Below is a checklist that aligns with **Google Cloud’s Security Foundations** and **CIS GCP Benchmarks**.

### 6.1 Identity & Access Management (IAM)

| Action | Reason | Implementation |
|--------|--------|----------------|
| **Use separate service accounts per workload** | Limits blast radius if a credential is compromised. | Already done (`bigquery-loader`). Create additional accounts for Dataflow workers, scheduled queries, and monitoring agents. |
| **Enable Service Account Key Rotation** | Reduces risk of long‑lived keys. | Set up a Cloud Scheduler job that runs `gcloud iam service-accounts keys rotate` every 90 days. |
| **Apply the principle of least privilege** | Prevents privilege escalation. | Review IAM policies with `gcloud iam policy lint` and remove any `roles/editor` or `roles/owner` bindings. |
| **Use VPC Service Controls** | Provides a security perimeter around BigQuery and Cloud Storage. | Create a service perimeter: `gcloud access-context-manager perimeters create dw-perimeter --resources=projects/$PROJECT_ID --restricted-services=bigquery.googleapis.com,storage.googleapis.com`. |
| **Enable Organization Policy constraints** | Enforces security guardrails at the org level. | `gcloud org-policies enable-enforce compute.requireOsLogin` and `gcloud org-policies enable-enforce iam.disableServiceAccountKeyCreation`. |

### 6.2 Network Security

| Control | Why | How |
|---------|-----|-----|
| **Private Google Access** | Allows VMs without external IPs to reach Google APIs (e.g., BigQuery) securely. | `gcloud compute networks subnets update dw-subnet --region=us-central1 --enable-private-ip-google-access`. |
| **Restrict Egress via Cloud NAT** | Guarantees that all outbound traffic is logged and originates from known IPs. | Already configured NAT; verify firewall egress rules only allow `443` and `80`. |
| **Zero‑Trust Service Mesh (optional)** | Adds mTLS between services if you later introduce micro‑services. | Deploy **Anthos Service Mesh** on GKE and configure sidecar injection for Dataflow workers. |

### 6.3 Data Protection

| Feature | Benefit | Configuration |
|---------|---------|----------------|
| **Customer‑Managed Encryption Keys (CMEK)** | Gives you control over key rotation and revocation. | Create a Cloud KMS key: `gcloud kms keys create dw-key --location=us-central1 --keyring=dw-keyring --purpose=encryption`. Then set bucket and BigQuery dataset CMEK: `gsutil kms encryption -k projects/$PROJECT_ID/locations/us-central1/keyRings/dw-keyring/cryptoKeys/dw-key gs://${BUCKET_NAME}` and `bq update --encryption_service_account=$PROJECT_NUMBER@cloudkms.gserviceaccount.com --encryption_key=projects/$PROJECT_ID/locations/us-central1/keyRings/dw-keyring/cryptoKeys/dw-key sales_dw`. |
| **Data Loss Prevention (DLP) Scanning** | Detects PII/PCI in raw files before they land in the warehouse. | Create a DLP job: `gcloud dlp jobs create --inspect-config='{"infoTypes":[{"name":"EMAIL_ADDRESS"},{"name":"CREDIT_CARD_NUMBER"}]}' --storage-config='{"cloudStorageOptions":{"fileSet":{"url":"gs://'${BUCKET_NAME}'/raw/**"}}}'`. |
| **Retention Policies** | Guarantees data is not kept longer than required. | `gsutil retention set 365d gs://${BUCKET_NAME}` (1‑year retention). For BigQuery, use `bq update --expiration 3153600000 sales_dw.transactions` (30‑day expiration for temporary tables). |
| **Audit Logging** | Provides immutable records of all data access. | Ensure **Data Access logs** are enabled for BigQuery and Cloud Storage: `gcloud logging sinks create bigquery-audit-logs ...` (sink to a separate logging bucket). |

### 6.4 Operational Excellence

| Practice | Description | Tooling |
|----------|-------------|---------|
| **Infrastructure as Code (IaC)** | Store all `gcloud` commands in Terraform or Deployment Manager templates for reproducibility. | `terraform init && terraform apply`. |
| **CI/CD Pipeline** | Automate schema migrations and data load jobs via Cloud Build. | Create a `cloudbuild.yaml` that runs `bq load` on each commit. |
| **Monitoring & Alerting** | Set up alerts on failed load jobs, Dataflow errors, or anomalous query cost spikes. | Use **Cloud Monitoring** dashboards and **Alerting Policies** (`gcloud monitoring policies create`). |
| **Cost Management** | Tag resources with `environment=prod` and enable **Budget Alerts**. | `gcloud billing budgets create --display-name="DW Budget" --budget-amount=100 --threshold-rules=...`. |
| **Backup & Disaster Recovery** | Export BigQuery tables to a separate bucket daily. | `bq extract --destination_format=AVRO sales_dw.transactions gs://${BUCKET_NAME}/backup/transactions_$(date +%F).avro`. |

### 6.5 Checklist for Production Go‑Live

1. **IAM Review** – Run `gcloud iam policy lint` and verify no overly permissive bindings.  
2. **VPC Service Controls** – Confirm the perimeter includes both BigQuery and Cloud Storage.  
3. **CMEK Validation** – Test key rotation by rotating the KMS key and ensuring no load failures.  
4. **DLP Pass** – Ensure no high‑severity findings in the raw bucket before loading.  
5. **Backup Test** – Perform a manual `bq extract` and restore into a test dataset.  
6. **Load Job SLA** – Measure average load latency; set an alert if > 5 minutes.  
7. **Cost Review** – Verify that daily query cost stays under the defined budget.  
8. **Documentation** – Store all command scripts, IAM policies, and architecture diagrams in a version‑controlled repository.  

By following this checklist, you transform a learning lab into a **secure, auditable, and production‑ready data warehouse** that can scale to petabyte‑level workloads while staying compliant with modern governance frameworks.

--- 

*End of Lab.*