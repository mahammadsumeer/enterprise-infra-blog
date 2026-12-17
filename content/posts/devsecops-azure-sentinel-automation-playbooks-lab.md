---
title: "DevSecOps Lab: Automating Threat Response with Azure Sentinel Playbooks and Logic Apps"
date: "2026-12-17"
draft: false
tags: ["DevSecOps", "Expert", "Hands-On Lab"]
categories: ["DevSecOps"]
---

## 1. Lab Objective & Free Open-Source Prerequisites

### 1.1 Objective  

The purpose of this lab is to build a **production‑grade, end‑to‑end automated threat‑response pipeline** using **Azure Sentinel**, **Azure Logic Apps**, and **Azure Functions**. Participants will:

1. **Ingest security events** from a simulated workload (Linux VM with Syslog, Windows VM with Windows Event Forwarding, and an Azure Kubernetes Service (AKS) cluster).  
2. **Detect a malicious indicator** (e.g., a brute‑force login attempt) using Sentinel built‑in analytics rules.  
3. **Trigger a Sentinel Playbook** (Logic App) that automatically:
   - Isolates the compromised VM via Network Security Group (NSG) rule changes.  
   - Notifies the security team through Microsoft Teams and email.  
   - Executes a custom Azure Function to collect forensic artifacts (memory dump, process list).  
4. **Persist evidence** to an immutable Azure Storage account with soft‑delete enabled.  

By the end of the lab, you will have a repeatable IaC (Infrastructure‑as‑Code) deployment that can be promoted to production environments, complete with monitoring, alerting, and hardening guidelines.

### 1.2 Free / Open‑Source Prerequisites  

| Component | Free Tier / OSS Equivalent | Reason for Inclusion |
|-----------|---------------------------|----------------------|
| **Azure Subscription** | **Free Azure account** (12‑month free services + $200 credit) | Provides all Azure services used in the lab. |
| **Azure CLI** | Open‑source, cross‑platform (`az`) | Automates resource provisioning. |
| **PowerShell 7+** | Open‑source, cross‑platform (`pwsh`) | For some Sentinel‑specific cmdlets. |
| **Terraform** | Open‑source IaC tool | Optional alternative to ARM/CLI for reproducibility. |
| **Git** | Open‑source version control | Store IaC templates and playbook code. |
| **Docker Desktop** | Free Community Edition | Runs a local container that simulates malicious traffic. |
| **Kubernetes CLI (kubectl)** | Open‑source | Interacts with AKS cluster. |
| **Microsoft Teams (Free)** | Free tier | Receives incident notifications. |
| **Visual Studio Code + Azure Extensions** | Free | Authoring Logic Apps, Functions, and ARM templates. |
| **jq** | Open‑source JSON processor | Helpful for parsing CLI output. |

> **Note:** All services used (Sentinel, Logic Apps, Functions, Storage, NSG) have a **free tier** or are covered by the Azure free credit. No paid licenses are required for the lab.

---

## 2. Enterprise Architecture Topology  

The diagram below captures the logical flow of data and control between components. All node labels are wrapped in double quotes as required by the **CRITICAL MERMAID RULE**.

```mermaid
graph TD
    subgraph "On‑Prem / Edge"
        VM1["Linux VM (Ubuntu) – Syslog"] -->|Forward| LA["Log Analytics Workspace"]
        VM2["Windows VM (Server 2022) – WinEvent"] -->|Forward| LA
        AKS["AKS Cluster – Fluent Bit"] -->|Forward| LA
    end

    subgraph "Azure Core"
        LA["Log Analytics Workspace"] -->|Analytics Rules| SNT["Azure Sentinel"]
        SNT -->|Trigger| PLB["Playbook (Logic App)"]
        PLB -->|NSG Update| NSG["Network Security Group"]
        PLB -->|Notify| Teams["Microsoft Teams Channel"]
        PLB -->|Notify| Email["Security Team Email"]
        PLB -->|Invoke| FUNC["Azure Function – Forensics"]
        FUNC -->|Write| STORAGE["Azure Storage (Immutable)"]
    end

    subgraph "Monitoring"
        SNT -->|Dashboard| DASH["Sentinel Dashboard"]
        PLB -->|Run History| LOG["Logic App Run History"]
    end
```

### 2.1 Data Flow Summary  

1. **Log Ingestion** – Syslog, Windows Event Forwarding, and Fluent Bit forward telemetry to a **Log Analytics Workspace (LA)**.  
2. **Analytics** – Sentinel runs a built‑in analytics rule that detects a brute‑force pattern.  
3. **Playbook Execution** – Sentinel triggers the **Logic App (PLB)**.  
4. **Containment** – The Logic App updates the **NSG** to block inbound traffic from the offending IP.  
5. **Notification** – Teams and email alerts are sent.  
6. **Forensics** – The Logic App calls an **Azure Function (FUNC)** that gathers a memory dump and process list from the compromised VM, storing the artifacts in an **immutable Azure Storage account (STORAGE)**.  
7. **Visibility** – Sentinel dashboards and Logic App run history provide operational visibility.

---

## 3. Addressing & Resource Inventory Table  

| # | Resource Type | Azure Resource Name | Region | CIDR / IP Address | Purpose |
|---|---------------|---------------------|--------|-------------------|---------|
| 1 | Resource Group | `rg-devsecops-lab` | `EastUS` | N/A | Logical container for all lab resources. |
| 2 | Log Analytics Workspace | `law-devsecops` | `EastUS` | N/A | Central log store for Sentinel. |
| 3 | Azure Sentinel | `sentinel-devsecops` (workspace‑level) | `EastUS` | N/A | Threat detection & orchestration. |
| 4 | Virtual Network | `vnet-devsecops` | `EastUS` | `10.1.0.0/16` | Isolates lab VMs and AKS. |
| 5 | Subnet – Compute | `snet-compute` | `EastUS` | `10.1.1.0/24` | Hosts Linux & Windows VMs. |
| 6 | Subnet – AKS | `snet-aks` | `EastUS` | `10.1.2.0/24` | Hosts AKS node pool. |
| 7 | Network Security Group | `nsg-devsecops` | `EastUS` | N/A | Baseline allow‑ssh / rdp; later updated by playbook. |
| 8 | Linux VM | `vm-linux-syslog` | `EastUS` | `10.1.1.4` | Generates synthetic brute‑force logs. |
| 9 | Windows VM | `vm-windows-event` | `EastUS` | `10.1.1.5` | Generates Windows security events. |
|10 | AKS Cluster | `aks-devsecops` | `EastUS` | `10.1.2.0/24` (pod CIDR `10.2.0.0/16`) | Simulated container workload. |
|11 | Logic App (Playbook) | `logicapp-threat-response` | `EastUS` | N/A | Automated containment & notification. |
|12 | Azure Function | `func-forensics` | `EastUS` | N/A | Collects forensic artifacts. |
|13 | Storage Account | `stdevsecopsforensics` | `EastUS` | N/A | Immutable blob container for evidence. |
|14 | Teams Channel | `Security Ops` (Free) | N/A | N/A | Receives incident alerts. |
|15 | Azure Key Vault | `kv-devsecops` | `EastUS` | N/A | Stores Service Principal credentials for Function. |

---

## 4. Step‑By‑Step Configuration  

> **Tip:** All commands are copy‑paste ready. Replace placeholder values (e.g., `<YOUR_EMAIL>`) where indicated.

### 4.1 Prerequisite: Install Azure CLI & Authenticate  

```bash
# Install Azure CLI (Linux/macOS)
curl -sL https://aka.ms/InstallAzureCLIDeb | sudo bash

# Verify version (>= 2.50.0)
az version

# Login (interactive)
az login

# Set default subscription (optional)
az account set --subscription "<YOUR_SUBSCRIPTION_ID>"
```

### 4.2 Create Resource Group & Core Networking  

```bash
# Variables
RG="rg-devsecops-lab"
LOCATION="eastus"
VNET="vnet-devsecops"
VNET_PREFIX="10.1.0.0/16"
SNET_COMPUTE="snet-compute"
SNET_COMPUTE_PREFIX="10.1.1.0/24"
SNET_AKS="snet-aks"
SNET_AKS_PREFIX="10.1.2.0/24"
NSG="nsg-devsecops"

# Create RG
az group create --name $RG --location $LOCATION

# Create VNet
az network vnet create \
  --resource-group $RG \
  --name $VNET \
  --address-prefix $VNET_PREFIX \
  --subnet-name $SNET_COMPUTE \
  --subnet-prefix $SNET_COMPUTE_PREFIX

# Add AKS subnet
az network vnet subnet create \
  --resource-group $RG \
  --vnet-name $VNET \
  --name $SNET_AKS \
  --address-prefix $SNET_AKS_PREFIX

# Create NSG with baseline rules (allow SSH/RDP, deny all else)
az network nsg create \
  --resource-group $RG \
  --name $NSG

az network nsg rule create \
  --resource-group $RG \
  --nsg-name $NSG \
  --name Allow-SSH \
  --protocol Tcp \
  --direction Inbound \
  --priority 1000 \
  --source-address-prefixes "*" \
  --source-port-ranges "*" \
  --destination-address-prefixes "*" \
  --destination-port-ranges 22 \
  --access Allow

az network nsg rule create \
  --resource-group $RG \
  --nsg-name $NSG \
  --name Allow-RDP \
  --protocol Tcp \
  --direction Inbound \
  --priority 1010 \
  --source-address-prefixes "*" \
  --source-port-ranges "*" \
  --destination-address-prefixes "*" \
  --destination-port-ranges 3389 \
  --access Allow

# Associate NSG to compute subnet
az network vnet subnet update \
  --resource-group $RG \
  --vnet-name $VNET \
  --name $SNET_COMPUTE \
  --network-security-group $NSG
```

### 4.3 Deploy Log Analytics Workspace & Enable Sentinel  

```bash
LAW="law-devsecops"
SENTINEL_NAME="sentinel-devsecops"

# Create Log Analytics Workspace
az monitor log-analytics workspace create \
  --resource-group $RG \
  --workspace-name $LAW \
  --location $LOCATION \
  --sku PerGB2018 \
  --retention-time 30

# Enable Azure Sentinel on the workspace
az sentinel create \
  --resource-group $RG \
  --workspace-name $LAW \
  --name $SENTINEL_NAME
```

### 4.4 Provision Linux & Windows VMs  

```bash
# Common VM parameters
VM_SIZE="Standard_B2s"
IMAGE_UBUNTU="UbuntuLTS"
IMAGE_WIN="Win2022Datacenter"

# Linux VM (Syslog)
az vm create \
  --resource-group $RG \
  --name vm-linux-syslog \
  --image $IMAGE_UBUNTU \
  --size $VM_SIZE \
  --admin-username azureuser \
  --generate-ssh-keys \
  --vnet-name $VNET \
  --subnet $SNET_COMPUTE \
  --nsg $NSG \
  --public-ip-address "" \
  --no-wait

# Windows VM (WinEvent)
az vm create \
  --resource-group $RG \
  --name vm-windows-event \
  --image $IMAGE_WIN \
  --size $VM_SIZE \
  --admin-username azureadmin \
  --admin-password "P@ssw0rd!2026" \
  --vnet-name $VNET \
  --subnet $SNET_COMPUTE \
  --nsg $NSG \
  --public-ip-address "" \
  --no-wait
```

#### 4.4.1 Install & Configure Syslog Forwarder (Linux)

```bash
# SSH into Linux VM (replace with your private key path)
ssh azureuser@10.1.1.4

# Install rsyslog (already present) and configure forwarding
sudo tee /etc/rsyslog.d/99-azure.conf > /dev/null <<'EOF'
*.* @@$(az monitor log-analytics workspace get-shared-keys \
    --resource-group $RG \
    --workspace-name $LAW \
    --query primarySharedKey -o tsv).ods.opinsights.azure.com:514
EOF

# Restart rsyslog
sudo systemctl restart rsyslog
exit
```

#### 4.4.2 Configure Windows Event Forwarding (WEF)

```powershell
# RDP into Windows VM
Enter-PSSession -ComputerName 10.1.1.5 -Credential (Get-Credential)

# Install Azure Monitor Agent (AMA)
Invoke-WebRequest -Uri "https://aka.ms/InstallAzureMonitorAgent" -OutFile "InstallAMA.ps1"
powershell -ExecutionPolicy Bypass -File .\InstallAMA.ps1 -WorkspaceId $(az monitor log-analytics workspace show \
    --resource-group $RG \
    --workspace-name $LAW \
    --query customerId -o tsv) `
    -SharedKey $(az monitor log-analytics workspace get-shared-keys \
    --resource-group $RG \
    --workspace-name $LAW \
    --query primarySharedKey -o tsv)

# Verify agent status
Get-Service -Name "AzureMonitorAgent"
Exit-PSSession
```

### 4.5 Deploy AKS Cluster (Fluent Bit → Log Analytics)

```bash
AKS="aks-devsecops"
AKS_NODE_COUNT=2

az aks create \
  --resource-group $RG \
  --name $AKS \
  --node-count $AKS_NODE_COUNT \
  --node-vm-size "Standard_B2s" \
  --network-plugin azure \
  --vnet-subnet-id $(az network vnet subnet show \
      --resource-group $RG \
      --vnet-name $VNET \
      --name $SNET_AKS \
      --query id -o tsv) \
  --service-cidr "10.3.0.0/16" \
  --dns-service-ip "10.3.0.10" \
  --docker-bridge-address "172.17.0.1/16" \
  --enable-addons monitoring \
  --workspace-resource-id $(az monitor log-analytics workspace show \
      --resource-group $RG \
      --workspace-name $LAW \
      --query id -o tsv) \
  --generate-ssh-keys

# Get credentials for kubectl
az aks get-credentials --resource-group $RG --name $AKS

# Deploy Fluent Bit DaemonSet (Azure Monitor output)
kubectl apply -f https://raw.githubusercontent.com/Azure/azure-monitor-containers/master/fluent-bit/fluent-bit.yaml
```

### 4.6 Create Azure Storage Account (Immutable Blob Container)

```bash
STORAGE="stdevsecopsforensics"
CONTAINER="evidence"

# Create storage account with hierarchical namespace (optional) and soft delete
az storage account create \
  --name $STORAGE \
  --resource-group $RG \
  --location $LOCATION \
  --sku Standard_GRS \
  --kind BlobStorage \
  --allow-blob-public-access false \
  --default-action Deny

# Enable blob soft delete (30 days)
az storage blob service-properties delete-policy update \
  --account-name $STORAGE \
  --enable true \
  --days-retained 30

# Create container
az storage container create \
  --account-name $STORAGE \
  --name $CONTAINER \
  --public-access off
```

### 4.7 Deploy Azure Function (Python) for Forensics  

> The function will SSH into the compromised VM, run `ps aux` and `sudo dd if=/dev/mem of=/tmp/memdump.bin bs=1M count=10`, then upload both files to the immutable storage container.

#### 4.7.1 Create Function App Service Plan & Storage  

```bash
FUNCAPP="func-forensics"
PLAN="plan-forensics"

# Create a consumption plan (serverless)
az functionapp plan create \
  --resource-group $RG \
  --name $PLAN \
  --location $LOCATION \
  --number-of-workers 1 \
  --sku Y1 \
  --is-linux

# Create Function App (Python 3.10)
az functionapp create \
  --resource-group $RG \
  --name $FUNCAPP \
  --storage-account $STORAGE \
  --plan $PLAN \
  --runtime python \
  --runtime-version 3.10 \
  --functions-version 4 \
  --os-type Linux
```

#### 4.7.2 Deploy Code (inline for brevity)

```bash
# Create a temporary folder
mkdir -p func_code && cd func_code

# requirements.txt
cat > requirements.txt <<'EOF'
azure-functions
paramiko
EOF

# __init__.py (function entry point)
cat > __init__.py <<'EOF'
import logging
import os
import json
import paramiko
import azure.functions as func
from azure.storage.blob import BlobServiceClient

def main(req: func.HttpRequest) -> func.HttpResponse:
    logging.info('Forensics Function triggered.')

    try:
        body = req.get_json()
        target_ip = body.get('target_ip')
        username = body.get('username')
        ssh_key = body.get('ssh_private_key')
    except Exception as e:
        logging.error(f'Invalid payload: {e}')
        return func.HttpResponse('Bad Request', status_code=400)

    # SSH to target
    ssh = paramiko.SSHClient()
    ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    pkey = paramiko.RSAKey.from_private_key_file(ssh_key)
    ssh.connect(hostname=target_ip, username=username, pkey=pkey, timeout=10)

    # Collect process list
    stdin, stdout, stderr = ssh.exec_command('ps aux')
    proc_output = stdout.read()

    # Collect memory dump (10 MB for demo)
    dump_cmd = 'sudo dd if=/dev/mem of=/tmp/memdump.bin bs=1M count=10'
    ssh.exec_command(dump_cmd)
    # Wait a few seconds for dump to complete
    ssh.exec_command('sleep 5')
    sftp = ssh.open_sftp()
    sftp.get('/tmp/memdump.bin', '/tmp/memdump.bin')
    sftp.get('/tmp/memdump.bin', '/tmp/memdump.bin')  # duplicate to ensure download
    sftp.close()
    ssh.close()

    # Upload to storage
    conn_str = os.getenv('AzureWebJobsStorage')
    blob_service = BlobServiceClient.from_connection_string(conn_str)
    container_client = blob_service.get_container_client('evidence')

    # Upload process list
    container_client.upload_blob(
        name=f'{target_ip}_processes.txt',
        data=proc_output,
        overwrite=True
    )

    # Upload memory dump
    with open('/tmp/memdump.bin', 'rb') as f:
        container_client.upload_blob(
            name=f'{target_ip}_memdump.bin',
            data=f,
            overwrite=True
        )

    return func.HttpResponse('Forensics collected', status_code=200)
EOF

# Deploy via zip deployment
zip -r ../func_package.zip .
cd ..
az functionapp deployment source config-zip \
  --resource-group $RG \
  --name $FUNCAPP \
  --src func_package.zip
```

> **Important:** Store the SSH private key used by the function in **Azure Key Vault** and reference it via a managed identity (see Section 6).

### 4.8 Create Logic App Playbook  

1. **Open Azure Portal → Logic Apps Designer** and create a new **Standard Logic App** named `logicapp-threat-response`.  
2. **Add Trigger:** *When a response to an Azure Sentinel alert is triggered* (Connector: Azure Sentinel).  
   - **Workspace:** `law-devsecops`  
   - **Alert Rule ID:** Use the built‑in rule `BruteForce - Multiple failed sign‑in attempts` (or create a custom rule).  

3. **Add Action – Update NSG Rule (Block IP):**  

   - **Connector:** Azure Resource Manager (ARM)  
   - **Action:** *Create or Update Network Security Group Rule*  
   - **Parameters:**  

     | Parameter | Value |
     |-----------|-------|
     | Subscription ID | `{{subscription().subscriptionId}}` |
     | Resource Group | `rg-devsecops-lab` |
     | NSG Name | `nsg-devsecops` |
     | Rule Name | `Block-{{triggerBody().AlertName}}-{{utcNow('yyyyMMddHHmmss')}}` |
     | Priority | `2000` |
     | Direction | `Inbound` |
     | Access | `Deny` |
     | Protocol | `*` |
     | Source Port Ranges | `*` |
     | Destination Port Ranges | `*` |
     | Source Address Prefixes | `{{triggerBody().Entities[0].Address}}` (assumes first entity is attacker IP) |
     | Destination Address Prefixes | `*` |

4. **Add Action – Send Teams Notification:**  

   - **Connector:** Microsoft Teams  
   - **Action:** *Post a message (V3)*  
   - **Team:** `Security Ops` (create a free Team beforehand)  
   - **Channel:** `Incidents`  
   - **Message:**  

     ```markdown
     **⚠️ Sentinel Alert:** {{triggerBody().AlertName}}  
     **Severity:** {{triggerBody().Severity}}  
     **Attacker IP:** {{triggerBody().Entities[0].Address}}  
     **Action:** NSG rule added to block IP.  
     **Timestamp:** {{utcNow()}}
     ```

5. **Add Action – Send Email (SMTP or Office 365):**  

   - **Connector:** Office 365 Outlook (or SMTP)  
   - **To:** `<YOUR_EMAIL>`  
   - **Subject:** `Sentinel Alert – {{triggerBody().AlertName}}`  
   - **Body:** Same markdown as Teams.

6. **Add Action – Invoke Azure Function:**  

   - **Connector:** Azure Functions  
   - **Function:** `func-forensics` (HTTP trigger)  
   - **Method:** `POST`  
   - **Headers:** `Content-Type: application/json`  
   - **Body:**  

     ```json
     {
       "target_ip": "{{triggerBody().Entities[0].Address}}",
       "username": "azureuser",
       "ssh_private_key": "@{triggerBody().CustomDetails['ssh_key_secret']}"
     }
     ```

   - **Note:** The `ssh_key_secret` is retrieved from Key Vault (see Section 6).  

7. **Save** the Logic App. The **Run History** pane will now show executions whenever the analytics rule fires.

### 4.9 Create Sentinel Analytics Rule (if not using built‑in)

```bash
# Example KQL query for brute‑force detection
KQL_QUERY="SecurityEvent
| where EventID == 4625
| summarize FailedAttempts=count() by Account, IPAddress, bin(TimeGenerated,5m)
| where FailedAttempts > 5"

# Create custom rule via Azure CLI
az sentinel alert-rule create \
  --resource-group $RG \
  --workspace-name $LAW \
  --rule-name "BruteForce-Detect" \
  --display-name "Brute Force Login Detection" \
  --severity "High" \
  --query $KQL_QUERY \
  --query-frequency "5m" \
  --query-period "15m" \
  --trigger-threshold 1 \
  --trigger-operator "GreaterThan" \
  --enabled true
```

### 4.10 Assign Managed Identities & Permissions  

```bash
# Enable system-assigned identity on Logic App
az logicapp identity assign \
  --resource-group $RG \
  --name logicapp-threat-response

# Enable system-assigned identity on Function App
az functionapp identity assign \
  --resource-group $RG \
  --name $FUNCAPP

# Create Key Vault and store SSH private key
KV="kv-devsecops"
az keyvault create \
  --name $KV \
  --resource-group $RG \
  --location $LOCATION \
  --enable-soft-delete true \
  --enable-purge-protection true

# Assume you have a local private key file `id_rsa`
az keyvault secret set \
  --vault-name $KV \
  --name "ssh-key-private" \
  --file "./id_rsa"

# Grant Logic App identity read access to the secret
LOGIC_ID=$(az logicapp show -g $RG -n logicapp-threat-response --query identity.principalId -o tsv)
az keyvault set-policy \
  --name $KV \
  --object-id $LOGIC_ID \
  --secret-permissions get

# Grant Function identity read access (for future expansion)
FUNC_ID=$(az functionapp show -g $RG -n $FUNCAPP --query identity.principalId -o tsv)
az keyvault set-policy \
  --name $KV \
  --object-id $FUNC_ID \
  --secret-permissions get

# Grant Logic App identity NSG write permission (Network Contributor)
az role assignment create \
  --assignee $LOGIC_ID \
  --role "Network Contributor" \
  --scope $(az network nsg show -g $RG -n $NSG --query id -o tsv)

# Grant Function identity Storage Blob Data Contributor
az role assignment create \
  --assignee $FUNC_ID \
  --role "Storage Blob Data Contributor" \
  --scope $(az storage account show -g $RG -n $STORAGE --query id -o tsv)
```

### 4.11 Simulate a Brute‑Force Attack  

```bash
# Use Docker to generate failed SSH attempts against the Linux VM
docker run --rm -it alpine sh -c "\
apk add --no-cache openssh-client && \
for i in \$(seq 1 10); do \
  ssh -o StrictHostKeyChecking=no -i /root/.ssh/id_rsa azureuser@10.1.1.4 false || true; \
done"
```

> The above will generate 10 failed login attempts, which the Sentinel analytics rule will pick up within 5‑15 minutes.

---

## 5. Verification & Troubleshooting Commands  

### 5.1 Verify Log Ingestion  

```bash
# Query recent Syslog entries from Linux VM
az monitor log-analytics query \
  --workspace $LAW \
  --query "Syslog | where Computer == 'vm-linux-syslog' | limit 5" \
  -o table
```

**Expected output (excerpt):**

```
TimeGenerated               Computer          Facility   Severity   Message
--------------------------  ----------------  ---------  ---------  ---------------------------------
2026-12-17T12:34:02Z        vm-linux-syslog   authpriv   err        Failed password for invalid user...
```

### 5.2 Verify Sentinel Alert Generation  

```bash
az sentinel alert list \
  --resource-group $RG \
  --workspace-name $LAW \
  --query "[?AlertName=='BruteForce-Detect'] | sort_by(@, &AlertCreationTime) | [-1]" \
  -o json
```

**Expected JSON snippet:**

```json
{
  "AlertName": "BruteForce-Detect",
  "Severity": "High",
  "AlertCreationTime": "2026-12-17T12:40:15Z",
  "Entities": [
    {
      "Address": "10.1.1.4",
      "Type": "Ip"
    }
  ],
  ...
}
```

### 5.3 Verify Playbook Execution  

```bash
# List Logic App runs in the last hour
az logic workflow run list \
  --resource-group $RG \
  --name logicapp-threat-response \
  --query "[?startTime > '`date -u -d '-1 hour' +%Y-%m-%dT%H:%M:%SZ'`]" \
  -o table
```

**Expected columns:** `name`, `status`, `startTime`, `endTime`.

A successful run will show `Succeeded`.

### 5.4 Verify NSG Rule Injection  

```bash
az network nsg rule list \
  --resource-group $RG \
  --nsg-name $NSG \
  --query "[?contains(name, 'Block')]" \
  -o table
```

**Expected output:** a rule named something like `Block-BruteForce-Detect-20261217124030` with `Access: Deny` and the attacker IP in `SourceAddressPrefix`.

### 5.5 Verify Azure Function Execution  

```bash
# Get recent Function invocations (via Application Insights)
az monitor app-insights query \
  --app $FUNCAPP \
  --analytics-query "requests | where url contains '/api/HttpTrigger' | order by timestamp desc | limit 5" \
  -o table
```

**Expected fields:** `timestamp`, `url`, `resultCode` (`200`), `duration`.

### 5.6 Verify Evidence in Immutable Storage  

```bash
az storage blob list \
  --account-name $STORAGE \
  --container-name $CONTAINER \
  --output table
```

**Expected output:** two blobs – `10.1.1.4_processes.txt` and `10.1.1.4_memdump.bin`.

### 5.7 Common Troubleshooting Checklist  

| Symptom | Likely Cause | Diagnostic Command | Fix |
|---------|--------------|---------------------|-----|
| No logs appear in Log Analytics | Agent mis‑configured or firewall blocks outbound 443 | `az vm run-command invoke -g $RG -n vm-linux-syslog --command-id RunShellScript --scripts "curl -v https://$LAW.ods.opinsights.azure.com"` | Ensure outbound connectivity to `*.ods.opinsights.azure.com` on port 443. |
| Sentinel rule never fires | KQL query too restrictive | `az monitor log-analytics query -w $LAW -q "SecurityEvent | limit 10"` | Adjust `EventID` or time window. |
| NSG rule not created | Logic App lacks `Network Contributor` role | `az role assignment list --assignee $LOGIC_ID --query "[?roleDefinitionName=='Network Contributor']"` | Re‑assign role at NSG scope. |
| Function cannot SSH | Private key not accessible or missing sudo rights | Check Function App logs (`az functionapp log tail`) | Store key in Key Vault, grant `get` permission, and ensure VM allows key auth. |
| Blob upload fails | Storage account firewall blocks Function | `az storage account network-rule list -g $RG -n $STORAGE` | Add Function App outbound IPs to allowed list or disable firewall for demo. |

---

## 6. Security Hardening & Production Best Practices  

### 6.1 Identity & Access Management  

| Recommendation | Implementation |
|----------------|----------------|
| **Use Managed Identities exclusively** – No secrets in code. | All Azure resources (Logic App, Function, Key Vault) are configured with system‑assigned identities. |
| **Least‑Privilege RBAC** – Assign only required built‑in roles (`Network Contributor`, `Storage Blob Data Contributor`, `Log Analytics Reader`). | Use Azure Policy to enforce role scopes. |
| **Key Vault Soft‑Delete & Purge‑Protection** – Prevent accidental secret loss. | Enabled during KV creation (`--enable-soft-delete true --enable-purge-protection true`). |
| **Rotate SSH Keys** – Rotate every 30 days, store previous key for forensic continuity. | Automate rotation via Azure Automation runbooks. |
| **Conditional Access** – Require MFA for any interactive Azure portal access. | Enforced via Azure AD Conditional Access policies. |

### 6.2 Network Segmentation  

1. **Separate Subnets** – Compute, AKS, and management subnets are isolated.  
2. **NSG Baseline** – Only required ports (22, 3389) are allowed inbound; all else denied.  
3. **Outbound Restrictions** – Enable **Service Tags** (`AzureMonitor`, `AzureActiveDirectory`) only.  

```bash
az network nsg rule create \
  --resource-group $RG \
  --nsg-name $NSG \
  --name Allow-AzureMonitor \
  --priority 1020 \
  --direction Outbound \
  --access Allow \
  --protocol Tcp \
  --destination-address-prefixes AzureMonitor \
  --destination-port-ranges 443
```

### 6.3 Logging, Monitoring & Auditing  

| Component | Log Destination | Retention |
|-----------|----------------|-----------|
| **Azure Activity Log** | Log Analytics (same workspace) | 365 days |
| **Logic App Run History** | Log Analytics (via Diagnostic Settings) | 180 days |
| **Function App** | Application Insights | 90 days |
| **NSG Flow Logs** | Storage account (immutable) | 30 days |
| **Key Vault Access Logs** | Log Analytics | 365 days |

```bash
# Enable Diagnostic Settings for Logic App
az monitor diagnostic-settings create \
  --resource $LOGIC_APP_ID \
  --name "LogicAppDiag" \
  --workspace $LAW \
  --logs '[{"category":"WorkflowRuntime","enabled":true}]' \
  --metrics '[{"category":"AllMetrics","enabled":true}]'
```

### 6.4 Immutable Evidence Store  

- **Soft Delete** (30 days) ensures that even if a malicious insider deletes a blob, it can be recovered.  
- **Legal Hold** can be enabled for high‑value incidents:  

```bash
az storage blob legal-hold set \
  --account-name $STORAGE \
  --container-name $CONTAINER \
  --blob-name "10.1.1.4_memdump.bin" \
  --tag "incident-20261217"
```

### 6.5 CI/CD Integration  

- Store all ARM/CLI scripts in a **GitHub repository**.  
- Use **GitHub Actions** to run `az deployment group create` on each commit to `main`.  
- Enforce **branch protection** and **code scanning** (Microsoft Defender for Cloud) before merge.

```yaml
# .github/workflows/deploy.yml (excerpt)
name: Deploy Lab
on:
  push:
    branches: [ main ]
jobs:
  deploy:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v3
      - uses: azure/login@v1
        with:
          creds: ${{ secrets.AZURE_CREDENTIALS }}
      - name: Deploy Infrastructure
        run: |
          az deployment group create \
            --resource-group ${{ env.RG }} \
            --template-file infra/main.bicep \
            --parameters @infra/parameters.json
```

### 6.6 Cost Management  

| Service | Approx. Monthly Cost (Free Tier) | Cost‑Saving Tip |
|---------|----------------------------------|-----------------|
| Log Analytics | Free 5 GB per month; beyond $2.76/GB |