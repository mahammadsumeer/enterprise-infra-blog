---
title: "Azure Lab: Deploying Windows and Linux VMs via Azure CLI with Managed Disks"
date: "2026-12-04"
draft: false
tags: ["Azure Administrator", "Beginner", "Hands-On Lab"]
categories: ["Azure Administrator"]
---

## 1. Lab Objective & Free Open-Source Prerequisites

### 1.1 Lab Objective
The purpose of this hands‑on lab is to walk a junior‑to‑mid‑level Azure Administrator through the **end‑to‑end provisioning of a Windows Server 2022 VM and an Ubuntu 22.04 LTS VM** using **Azure CLI (az)**. Both VMs will be backed by **managed disks**, placed in a **single virtual network (VNet)** with **subnets**, and protected by **Network Security Groups (NSGs)**.  

By the end of the lab you will be able to:

1. Create a resource group, VNet, subnets, and NSGs via Azure CLI.
2. Deploy a Windows VM and a Linux VM with managed OS and data disks.
3. Configure Azure AD‑based login for the Linux VM and just‑in‑time (JIT) access for the Windows VM.
4. Validate connectivity, inspect the Azure resources, and troubleshoot common failures.
5. Apply production‑grade hardening: Disk Encryption, Azure Policy, Azure Monitor diagnostics, and backup.

### 1.2 Free Open‑Source Prerequisites
| Item | Description | Free Tier / Open‑Source Availability |
|------|-------------|--------------------------------------|
| **Azure CLI** | Cross‑platform command‑line tool for Azure. | Free, available via `apt`, `brew`, `pip`, or Windows MSI. |
| **Azure Cloud Shell** | Browser‑based Bash/PowerShell with Azure CLI pre‑installed. | Free, no local install required. |
| **Git** | Version control for storing lab scripts. | Free, open‑source. |
| **Visual Studio Code (VS Code)** | Optional IDE with Azure extensions. | Free, open‑source. |
| **jq** | JSON processor for parsing CLI output. | Free, open‑source (install via package manager). |
| **OpenSSH** | SSH client for Linux VM access. | Built‑in on macOS/Linux, optional on Windows (via Windows Subsystem for Linux or native client). |
| **PowerShell 7+** | Optional for Windows VM remote PowerShell. | Free, open‑source. |
| **Azure Free Account** | 12‑month free services + $200 credit. | Free tier includes VMs, storage, networking (subject to quotas). |

> **Note:** All commands below assume you are logged in to Azure (`az login`) and have selected the appropriate subscription (`az account set -s <subscription-id>`). If you are using Cloud Shell, the login step is already satisfied.

---

## 2. Enterprise Architecture Topology

The following diagram models a **single‑region, hub‑spoke** style network that is typical for small‑to‑medium enterprises (SMEs). The lab implements only the **spoke** (the VNet that hosts the VMs) but includes a **hub** firewall (Azure Firewall) to illustrate future expansion.

```mermaid
graph TD
    A["Hub Resource Group (RG-Hub)"] --> B["Virtual Network (VNet-Hub)"]
    B --> C["Azure Firewall (FW)"]
    D["Spoke Resource Group (RG-Spoke)"] --> E["Virtual Network (VNet-Spoke)"]
    E --> F["Subnet (Subnet-VMs)"]
    F --> G["VM (Windows Server 2022)"]
    F --> H["VM (Ubuntu 22.04 LTS)"]
    G --> I["NSG (NSG-Win)"]
    H --> J["NSG (NSG-Linux)"]
    I --> K["Managed OS Disk (Win-OS)"]
    I --> L["Managed Data Disk (Win-Data)"]
    J --> M["Managed OS Disk (Linux-OS)"]
    J --> N["Managed Data Disk (Linux-Data)"]
    C --> O["Public IP (FW-PIP)"]
    G --> P["Public IP (Win-PIP)"]
    H --> Q["Public IP (Linux-PIP)"]
    style A fill:#f9f,stroke:#333,stroke-width:2px
    style D fill:#bbf,stroke:#333,stroke-width:2px
    style C fill:#ff9,stroke:#333,stroke-width:2px
    style G fill:#cfc,stroke:#333,stroke-width:2px
    style H fill:#cfc,stroke:#333,stroke-width:2px
```

> **Key Points**  
* **Managed Disks** are used for both OS and data volumes – they provide high availability and automatic backup integration.  
* **NSGs** are attached at the subnet level (default deny inbound) and also at the NIC level for granular control.  
* **Public IPs** are allocated only for management (RDP/SSH) and are restricted via NSG rules. In production you would typically place VMs behind a bastion host or Azure Bastion.

---

## 3. Addressing & Resource Inventory Table

| Resource | Azure Name (CLI) | Type | Region | CIDR / SKU | Remarks |
|----------|------------------|------|--------|------------|---------|
| Resource Group (Lab) | `rg-azlab-01` | Resource Group | `eastus` | N/A | Holds all lab resources. |
| Virtual Network | `vnet-azlab-spoke` | VNet | `eastus` | `10.0.0.0/16` | Single VNet for the lab. |
| Subnet (VMs) | `snet-vms` | Subnet | `eastus` | `10.0.1.0/24` | Hosts both VMs. |
| NSG (Windows) | `nsg-win` | Network Security Group | `eastus` | N/A | Allows RDP from your public IP only. |
| NSG (Linux) | `nsg-linux` | Network Security Group | `eastus` | N/A | Allows SSH from your public IP only. |
| Public IP (Windows) | `pip-win` | Public IP | `eastus` | Standard SKU | Static allocation for RDP. |
| Public IP (Linux) | `pip-linux` | Public IP | `eastus` | Standard SKU | Static allocation for SSH. |
| Windows VM | `vm-win-01` | Virtual Machine | `eastus` | Standard_D2s_v3 | 2 vCPU, 8 GiB RAM. |
| Linux VM | `vm-linux-01` | Virtual Machine | `eastus` | Standard_B2ms | 2 vCPU, 4 GiB RAM. |
| Managed OS Disk (Windows) | Auto‑generated | Managed Disk | `eastus` | `Premium_LRS` | 128 GiB. |
| Managed OS Disk (Linux) | Auto‑generated | Managed Disk | `eastus` | `StandardSSD_LRS` | 30 GiB. |
| Data Disk (Windows) | `disk-win-data` | Managed Disk | `eastus` | `Premium_LRS` | 256 GiB, mounted as `D:`. |
| Data Disk (Linux) | `disk-linux-data` | Managed Disk | `eastus` | `StandardSSD_LRS` | 128 GiB, mounted at `/data`. |
| Azure Monitor Log Analytics Workspace | `law-azlab` | Log Analytics | `eastus` | N/A | For diagnostics collection. |
| Azure Backup Vault | `backup-azlab` | Recovery Services Vault | `eastus` | N/A | Optional backup target. |

> **Tip:** Replace any name that conflicts with existing resources in your subscription. Azure enforces global uniqueness for public IP names and storage account names, but not for resource groups or VMs.

---

## 4. Step‑By‑Step Configuration

> **All commands are copy‑paste ready.** Inline comments (`#`) explain each flag.  
> **Run the commands in a Bash shell** (Cloud Shell, WSL, macOS Terminal, or Linux).  
> **If you prefer PowerShell**, replace `az` syntax accordingly – the underlying Azure REST calls are identical.

### 4.1 Define Variables (One‑Time)

```bash
# -------------------------------------------------
# Core variables – edit only if you need a custom name
# -------------------------------------------------
RG="rg-azlab-01"
LOCATION="eastus"

VNET="vnet-azlab-spoke"
VNET_CIDR="10.0.0.0/16"

SUBNET="snet-vms"
SUBNET_CIDR="10.0.1.0/24"

# Public IPs (static, Standard SKU)
PIP_WIN="pip-win"
PIP_LINUX="pip-linux"

# NSG names
NSG_WIN="nsg-win"
NSG_LINUX="nsg-linux"

# VM names
VM_WIN="vm-win-01"
VM_LINUX="vm-linux-01"

# Disk names
DISK_WIN_DATA="disk-win-data"
DISK_LINUX_DATA="disk-linux-data"

# Admin credentials (use strong passwords or Azure AD)
WIN_ADMIN_USER="azureadmin"
WIN_ADMIN_PASS="P@ssw0rd!2026"   # Change immediately after first login
LINUX_ADMIN_USER="azureuser"
# SSH key will be generated automatically if not present
```

### 4.2 Create Resource Group

```bash
az group create \
  --name "$RG" \
  --location "$LOCATION" \
  --output table
```

**Expected output (truncated):**

```
Name    Location    Status
------  ----------  -------
rg-azlab-01  eastus   Succeeded
```

### 4.3 Create Virtual Network & Subnet

```bash
# VNet
az network vnet create \
  --resource-group "$RG" \
  --name "$VNET" \
  --address-prefix "$VNET_CIDR" \
  --subnet-name "$SUBNET" \
  --subnet-prefix "$SUBNET_CIDR" \
  --output table
```

**Output snippet:**

```
Name          ResourceGroup    Location    AddressSpace    Subnets
------------  ---------------  ----------  --------------  -----------------
vnet-azlab-spoke  rg-azlab-01   eastus      10.0.0.0/16     snet-vms
```

### 4.4 Create Network Security Groups (NSGs)

#### 4.4.1 Windows NSG – RDP only from your public IP

First, capture your public IP (replace `YOUR_IP` placeholder if you run locally).

```bash
MY_IP=$(curl -s https://ifconfig.me)
echo "Detected public IP: $MY_IP"
```

Create NSG and rule:

```bash
az network nsg create \
  --resource-group "$RG" \
  --name "$NSG_WIN" \
  --location "$LOCATION" \
  --output table

az network nsg rule create \
  --resource-group "$RG" \
  --nsg-name "$NSG_WIN" \
  --name "Allow-RDP-From-MyIP" \
  --priority 1000 \
  --protocol Tcp \
  --direction Inbound \
  --source-address-prefixes "$MY_IP/32" \
  --source-port-ranges "*" \
  --destination-address-prefixes "*" \
  --destination-port-ranges 3389 \
  --access Allow \
  --output table
```

#### 4.4.2 Linux NSG – SSH only from your public IP

```bash
az network nsg create \
  --resource-group "$RG" \
  --name "$NSG_LINUX" \
  --location "$LOCATION" \
  --output table

az network nsg rule create \
  --resource-group "$RG" \
  --nsg-name "$NSG_LINUX" \
  --name "Allow-SSH-From-MyIP" \
  --priority 1000 \
  --protocol Tcp \
  --direction Inbound \
  --source-address-prefixes "$MY_IP/32" \
  --source-port-ranges "*" \
  --destination-address-prefixes "*" \
  --destination-port-ranges 22 \
  --access Allow \
  --output table
```

### 4.5 Allocate Public IP Addresses (Standard SKU)

```bash
# Windows VM Public IP
az network public-ip create \
  --resource-group "$RG" \
  --name "$PIP_WIN" \
  --sku Standard \
  --allocation-method Static \
  --output table

# Linux VM Public IP
az network public-ip create \
  --resource-group "$RG" \
  --name "$PIP_LINUX" \
  --sku Standard \
  --allocation-method Static \
  --output table
```

### 4.6 Create Managed Data Disks (Pre‑Provisioned)

> Pre‑creating disks allows you to attach them at VM creation time, guaranteeing the exact size and SKU you need.

```bash
# Windows data disk – Premium SSD, 256 GiB
az disk create \
  --resource-group "$RG" \
  --name "$DISK_WIN_DATA" \
  --size-gb 256 \
  --sku Premium_LRS \
  --output table

# Linux data disk – Standard SSD, 128 GiB
az disk create \
  --resource-group "$RG" \
  --name "$DISK_LINUX_DATA" \
  --size-gb 128 \
  --sku StandardSSD_LRS \
  --output table
```

### 4.7 Deploy the Windows Server VM

```bash
az vm create \
  --resource-group "$RG" \
  --name "$VM_WIN" \
  --location "$LOCATION" \
  --size Standard_D2s_v3 \
  --image MicrosoftWindowsServer:WindowsServer:2022-datacenter:latest \
  --admin-username "$WIN_ADMIN_USER" \
  --admin-password "$WIN_ADMIN_PASS" \
  --os-disk-name "${VM_WIN}_osdisk" \
  --os-disk-sku Premium_LRS \
  --data-disk-sizes-gb 256 \
  --data-disk-caching ReadWrite \
  --public-ip-address "$PIP_WIN" \
  --nsg "$NSG_WIN" \
  --vnet-name "$VNET" \
  --subnet "$SUBNET" \
  --output table
```

**Explanation of key flags:**

* `--image` pulls the latest Windows Server 2022 image from the Microsoft marketplace.  
* `--os-disk-sku Premium_LRS` ensures the OS disk is a premium SSD for optimal I/O.  
* `--data-disk-sizes-gb` creates a **new** managed data disk on the fly (alternative is to attach the pre‑created `$DISK_WIN_DATA`).  
* `--nsg` attaches the previously built NSG to the NIC.  
* `--public-ip-address` binds the static public IP.

> **Optional:** If you prefer to attach the pre‑created data disk instead of using `--data-disk-sizes-gb`, you can add `--attach-data-disks "$DISK_WIN_DATA"` after the OS disk creation.

### 4.8 Deploy the Ubuntu Linux VM (with SSH key generation)

```bash
# Ensure an SSH key pair exists; generate if missing
SSH_KEY_PATH="${HOME}/.ssh/id_rsa_azlab"
if [[ ! -f "${SSH_KEY_PATH}" ]]; then
  ssh-keygen -t rsa -b 4096 -f "$SSH_KEY_PATH" -N "" -C "azlab-$(date +%s)"
fi

az vm create \
  --resource-group "$RG" \
  --name "$VM_LINUX" \
  --location "$LOCATION" \
  --size Standard_B2ms \
  --image Canonical:UbuntuServer:22.04-LTS:latest \
  --admin-username "$LINUX_ADMIN_USER" \
  --ssh-key-values "${SSH_KEY_PATH}.pub" \
  --os-disk-name "${VM_LINUX}_osdisk" \
  --os-disk-sku StandardSSD_LRS \
  --attach-data-disks "$DISK_LINUX_DATA" \
  --public-ip-address "$PIP_LINUX" \
  --nsg "$NSG_LINUX" \
  --vnet-name "$VNET" \
  --subnet "$SUBNET" \
  --output table
```

**Key points:**

* `--ssh-key-values` points to the public key; Azure injects it into the VM’s `~/.ssh/authorized_keys`.  
* `--attach-data-disks` attaches the pre‑created managed data disk.  
* The Linux VM uses **Standard SSD** for the OS disk – a cost‑effective tier for dev workloads.

### 4.9 Tag All Resources for Governance

```bash
az tag create --name "Env" --value "Lab"
az tag create --name "Owner" --value "$(az account show --query user.name -o tsv)"

# Apply tags to the resource group (propagates to child resources)
az group update \
  --name "$RG" \
  --set tags.Env="Lab" tags.Owner="$(az account show --query user.name -o tsv)" \
  --output none
```

### 4.10 Enable Azure Monitor Diagnostics (Log Analytics)

```bash
# Create Log Analytics workspace
LAW="law-azlab"
az monitor log-analytics workspace create \
  --resource-group "$RG" \
  --workspace-name "$LAW" \
  --location "$LOCATION" \
  --sku PerGB2018 \
  --retention-time 30 \
  --output table

# Get workspace ID for later use
LAW_ID=$(az monitor log-analytics workspace show \
  --resource-group "$RG" \
  --workspace-name "$LAW" \
  --query id -o tsv)

# Enable diagnostics for both VMs
for VM in "$VM_WIN" "$VM_LINUX"; do
  az vm diagnostics set \
    --resource-group "$RG" \
    --vm-name "$VM" \
    --settings '{"storageAccount": null}' \
    --protected-settings "{\"workspaceId\":\"$LAW_ID\"}" \
    --output none
done
```

### 4.11 Configure Azure Backup (Optional but recommended)

```bash
# Create Recovery Services vault
VAULT="backup-azlab"
az backup vault create \
  --resource-group "$RG" \
  --name "$VAULT" \
  --location "$LOCATION" \
  --sku Standard \
  --output table

# Register the VMs with the vault
for VM in "$VM_WIN" "$VM_LINUX"; do
  az backup protection enable-for-vm \
    --resource-group "$RG" \
    --vault-name "$VAULT" \
    --vm "$VM" \
    --policy-name "DefaultPolicy" \
    --output table
done
```

### 4.12 Enable Just‑In‑Time (JIT) Access for Windows VM (Azure Security Center)

```bash
# JIT requires the VM to be part of a Log Analytics workspace (already done)
az security jit-policy create \
  --resource-group "$RG" \
  --name "jit-${VM_WIN}" \
  --location "$LOCATION" \
  --virtual-machine "$VM_WIN" \
  --ports 3389 \
  --max-request-duration "PT3H" \
  --output table
```

> **Result:** The Windows VM will have its RDP port closed by default. When you need to connect, you request JIT access via the Azure portal or CLI (`az security jit-policy request`). The NSG rule is automatically opened for the requested time window.

### 4.13 Enable Azure AD Login for Linux VM (Azure AD SSH)

```bash
# Prerequisite: Azure AD tenant must have Azure AD login enabled for Linux (preview as of 2026)
# Register the extension
az vm extension set \
  --publisher Microsoft.Azure.ActiveDirectory \
  --name AADLoginForLinux \
  --resource-group "$RG" \
  --vm-name "$VM_LINUX" \
  --version 1.0 \
  --output table
```

Now you can SSH using your Azure AD credentials:

```bash
ssh "${LINUX_ADMIN_USER}@$(az network public-ip show -g $RG -n $PIP_LINUX --query ipAddress -o tsv)" -o PreferredAuthentications=publickey
```

> **Tip:** If you have Multi‑Factor Authentication (MFA) enabled, you will be prompted for a device code flow.

---

## 5. Verification & Troubleshooting Commands

### 5.1 Verify Resource Provisioning

```bash
# List VMs in the resource group
az vm list -g "$RG" -d --output table
```

**Expected columns:** `Name`, `ResourceGroup`, `Location`, `Zones`, `VMSize`, `OSDiskSizeGb`, `PowerState`, `PublicIps`.

```bash
# Show NSG rules for Windows
az network nsg rule list \
  --resource-group "$RG" \
  --nsg-name "$NSG_WIN" \
  --output table
```

```bash
# Show attached disks for each VM
az vm show -g "$RG" -n "$VM_WIN" --query "storageProfile.dataDisks[].{Name:name,SizeGB:diskSizeGb}" -o table
az vm show -g "$RG" -n "$VM_LINUX" --query "storageProfile.dataDisks[].{Name:name,SizeGB:diskSizeGb}" -o table
```

### 5.2 Connectivity Tests

#### 5.2.1 Ping the private IPs (requires a jump host or Azure Bastion)

```bash
# Get private IPs
WIN_PRIV_IP=$(az vm show -g "$RG" -n "$VM_WIN" --query "privateIps" -o tsv)
LINUX_PRIV_IP=$(az vm show -g "$RG" -n "$VM_LINUX" --query "privateIps" -o tsv)

# From a VM inside the same VNet (or using Azure Bastion)
ping -c 4 $WIN_PRIV_IP
ping -c 4 $LINUX_PRIV_IP
```

#### 5.2.2 RDP to Windows

```bash
# Use mstsc on Windows or Remmina on Linux
mstsc /v:$(az network public-ip show -g $RG -n $PIP_WIN --query ipAddress -o tsv)
```

**Expected result:** Login screen appears; use `azureadmin` and the password you set.

#### 5.2.3 SSH to Linux

```bash
ssh -i "$SSH_KEY_PATH" "${LINUX_ADMIN_USER}@$(az network public-ip show -g $RG -n $PIP_LINUX --query ipAddress -o tsv)"
```

**Expected output:** Welcome message from Ubuntu, e.g.:

```
Welcome to Ubuntu 22.04.3 LTS (GNU/Linux 5.15.0-1052-azure x86_64)
...
azureuser@vm-linux-01:~$
```

### 5.3 Common Failure Scenarios & Fixes

| Symptom | Likely Cause | Diagnostic Command | Fix |
|---------|--------------|--------------------|-----|
| **RDP connection timed out** | NSG missing inbound rule or public IP not associated. | `az network nsg show -g $RG -n $NSG_WIN --query "securityRules[?name=='Allow-RDP-From-MyIP']"` | Ensure rule exists and priority < 4096. Re‑associate NSG: `az network nic update -g $RG --name ${VM_WIN}NIC --network-security-group $NSG_WIN`. |
| **SSH returns “Permission denied (publickey)”** | Wrong SSH key, or key not uploaded to VM. | `az vm show -g $RG -n $VM_LINUX --query "osProfile.linuxConfiguration.ssh.publicKeys"` | Re‑run `az vm extension set` for `AADLoginForLinux` or re‑create VM with correct `--ssh-key-values`. |
| **VM fails to start (ProvisioningState = Failed)** | Disk SKU mismatch or quota exceeded. | `az vm show -g $RG -n $VM_WIN --query "provisioningState"` | Check subscription quota: `az vm list-usage -l $LOCATION`. Reduce size or request quota increase. |
| **JIT request denied** | JIT policy not applied or time window too short. | `az security jit-policy show -g $RG -n "jit-${VM_WIN}"` | Verify policy is enabled and request via portal or CLI: `az security jit-policy request -g $RG -n "jit-${VM_WIN}" --port 3389 --duration PT2H`. |
| **Log Analytics not receiving data** | Diagnostic extension mis‑configured. | `az monitor diagnostic-settings list -g $RG --resource $VM_WIN` | Re‑apply diagnostics with correct workspace ID. |

### 5.4 Clean‑Up Commands (Optional)

```bash
# Delete the entire lab resource group (all resources are removed)
az group delete -n "$RG" --yes --no-wait
```

> **Caution:** This operation is irreversible. Ensure you have no production resources in the same group.

---

## 6. Security Hardening & Production Best Practices

While the lab uses permissive defaults for learning, a production deployment must address **defense‑in‑depth**, **compliance**, and **operational resilience**. Below is a checklist with concrete Azure CLI commands you can incorporate into a CI/CD pipeline (e.g., Azure DevOps, GitHub Actions).

### 6.1 Network Hardening

| Hardening Action | CLI Implementation | Rationale |
|------------------|--------------------|-----------|
| **Restrict NSG to specific source IP ranges** (instead of `*`) | Replace `$MY_IP/32` with corporate CIDR, e.g., `10.10.0.0/16`. | Limits exposure to known networks. |
| **Enable DDoS Protection (Standard)** | `az network ddos-protection create -g $RG -n ddos-${VNET} --location $LOCATION --enable true` | Provides automatic mitigation for volumetric attacks. |
| **Deploy Azure Firewall or Azure Bastion** | `az network firewall create -g $RG -n fw-${VNET} -l $LOCATION` and configure route tables. | Centralizes outbound inspection and eliminates public IPs on VMs. |
| **Use Service Tags for Azure Services** | NSG rule: `--destination-address-prefixes "VirtualNetwork"` or `"AzureLoadBalancer"` | Simplifies rule maintenance when Azure IP ranges change. |

### 6.2 Identity & Access Management (IAM)

| Action | CLI | Why |
|--------|-----|-----|
| **Assign Least‑Privilege RBAC** | `az role assignment create --assignee <user-or-sp> --role "Virtual Machine Contributor" --scope /subscriptions/<sub>/resourceGroups/$RG` | Users only get permissions they need. |
| **Enable Azure AD Join for Windows VM** | `az vm extension set --publisher Microsoft.Azure.ActiveDirectory --name AADLoginForWindows --vm-name $VM_WIN --resource-group $RG` | Allows Azure AD credentials for RDP, eliminating local passwords. |
| **Enforce MFA for privileged accounts** | Configure Conditional Access policies in Azure AD portal. | Reduces risk of credential theft. |
| **Use Managed Identities for VM‑to‑Azure interactions** | `az vm identity assign -g $RG -n $VM_WIN --role "Reader" --scope /subscriptions/<sub>/resourceGroups/$RG` | Eliminates secret storage for service‑to‑service calls. |

### 6.3 Disk & Data Protection

| Feature | CLI | Description |
|---------|-----|-------------|
| **Enable Azure Disk Encryption (ADE) with Customer‑Managed Keys (CMK)** | ```az vm encryption enable -g $RG -n $VM_WIN --disk-encryption-keyvault <kv-name> --key-encryption-key <key-url>``` | Protects data at rest with your own keys stored in Azure Key Vault. |
| **Enable Azure Backup (already done)** | `az backup protection enable-for-vm` | Provides point‑in‑time recovery and long‑term retention. |
| **Configure Soft Delete for Disks** | `az disk update -g $RG -n $DISK_WIN_DATA --set deleteOption=Detach` | Prevents accidental deletion; disks are retained for 14 days. |
| **Enable Encryption‑At‑Host** (Premium SSD only) | `az vm update -g $RG -n $VM_WIN --set securityProfile.encryptionAtHost=true` | Adds a hardware‑level encryption layer. |

### 6.4 Monitoring, Logging, & Alerting

| Component | CLI | Best‑Practice |
|-----------|-----|---------------|
| **Azure Monitor Metrics** | `az monitor metrics alert create -g $RG -n "CPUHigh" --scopes $(az vm show -g $RG -n $VM_WIN --query id -o tsv) --condition "max Percentage CPU > 80"` | Alert on high CPU to trigger auto‑scale or investigation. |
| **Log Analytics Queries** | `az monitor log-analytics query -w $LAW --analytics-query "Heartbeat | summarize Count=count() by Computer"` | Verify agents are sending telemetry. |
| **Azure Security Center Recommendations** | `az security task list -g $RG --output table` | Periodically remediate findings (e.g., missing patches). |
| **Activity Log Alerts** | `az monitor activity-log alert create -g $RG -n "VMDeleteAlert" --condition "operationName == 'Microsoft.Compute/virtualMachines/delete'"` | Detect unexpected deletions. |

### 6.5 Governance & Compliance

| Policy | CLI | Description |
|--------|-----|-------------|
| **Enforce Managed Disks Only** | `az policy definition create --name "require-managed-disks" --rules '{"if":{"field":"type","equals":"Microsoft.Compute/virtualMachines"},"then":{"effect":"auditIfNotExists","details":{"type":"Microsoft.Compute/disks","existenceCondition":{"field":"Microsoft.Compute/disks/sku.name","equals":"Premium_LRS"}}}}'` | Audits VMs that use unmanaged disks. |
| **Tag Enforcement** | `az policy definition create --name "require-tags" --rules '{"if":{"field":"tags","exists":"false"},"then":{"effect":"deny"}}'` | Prevents creation of untagged resources. |
| **Location Restriction** | `az policy definition create --name "allowed-locations" --rules '{"if":{"field":"location","notIn":["eastus","westus2"]},"then":{"effect":"deny"}}'` | Guarantees resources stay within approved regions. |
| **Deploy Azure Policy Initiative** | `az policy set-definition create --name "enterprise-governance" --definitions @policy1.json @policy2.json` | Bundles multiple policies for a single assignment. |

### 6.6 Automation & Infrastructure‑as‑Code (IaC)

* **Store the entire lab script** in a Git repository.  
* Use **Azure CLI in GitHub Actions** or **Azure DevOps Pipelines** to enforce **continuous compliance**.  
* Example GitHub Action snippet:

```yaml
name: Deploy Azure Lab
on:
  push:
    branches: [ main ]
jobs:
  deploy:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v3
      - name: Azure Login
        uses: azure/login@v1
        with:
          creds: ${{ secrets.AZURE_CREDENTIALS }}
      - name: Run Lab Script
        run: |
          chmod +x ./lab-deploy.sh
          ./lab-deploy.sh
```

* **Terraform** can be layered on top of the CLI for state management, but the CLI remains a powerful, scriptable tool for quick labs.

### 6.7 Cost Management

| Recommendation | CLI | Impact |
|----------------|-----|--------|
| **Enable Azure Cost Management alerts** | `az consumption budget create -g $RG -n "LabBudget" --amount 50 --time-grain Monthly --category Cost` | Notifies when spend exceeds $50/month (adjust as needed). |
| **Use Spot VMs for non‑critical workloads** | `az vm create ... --priority Spot --eviction-policy Deallocate` | Reduces compute cost by up to 90 % for dev/test VMs. |
| **Shutdown VMs outside business hours** | `az vm deallocate -g $RG -n $VM_WIN` (schedule via Azure Automation). | Saves compute charges while preserving disks. |

---

### 6.8 Summary Checklist (Copy‑Paste)

```bash
# 1️⃣ Network
az network nsg rule update -g $RG -n $NSG_WIN --priority 1000 --source-address-prefixes "10.10.0.0/16"
az network nsg rule update -g $RG -n $NSG_LINUX --priority 1000 --source-address-prefixes "10.10.0.0/16"

# 2️⃣ Identity
az role assignment create --assignee <objectId> --role "Virtual Machine Contributor" --scope /subscriptions/<sub>/resourceGroups/$RG
az vm extension set --publisher Microsoft.Azure.ActiveDirectory --name AADLoginForWindows --vm-name $VM_WIN -g $RG

# 3️⃣ Disk Encryption
az keyvault create -g $RG -n kv-azlab -l $LOCATION
az keyvault key create -vault-name kv-azlab -n disk-key -p RSA-HSM
KEY_URL=$(az keyvault key show -vault-name kv-azlab -n disk-key --query key.kid -o tsv)
az vm encryption enable -g $RG -n $VM_WIN --disk-encryption-keyvault kv-azlab --key-encryption-key $KEY_URL

# 4️⃣ Monitoring
az monitor metrics alert create -g $RG -n "CPUHighWin" --scopes $(az vm show -g $RG -n $VM_WIN --query id -o tsv) --condition "max Percentage CPU > 80"

# 5️⃣ Governance
az policy assignment create --policy "/providers/Microsoft.Authorization/policyDefinitions/require-tag" --scope "/subscriptions/<sub>/resourceGroups/$RG" --params '{"tagName":{"value":"Owner"}}'

# 6️⃣ Cost
az consumption budget create -g $RG -n "LabBudget" --amount 30 --time-grain Monthly --category Cost
```

---

## 🎉 Lab Completion

You have now:

* Built a **fully functional, network‑isolated environment** with both Windows and Linux workloads.  
* Applied **managed disks**, **NSGs**, **public IPs**, and **resource tagging**.  
* Integrated **monitoring, backup, and security** features that mirror a production Azure landing zone.  
* Demonstrated **verification** steps and **troubleshooting** techniques.  
* Outlined a **hardening roadmap** that can be codified into CI/CD pipelines for repeatable, compliant deployments.

Feel free to experiment further:

* Add an **Azure Bastion** host and retire the public IPs.  
* Deploy an **Azure Kubernetes Service (AKS)** cluster into the same VNet.  
* Implement **Azure Policy Guest Configuration** to enforce OS‑level baselines.  

Happy cloud building! 🚀