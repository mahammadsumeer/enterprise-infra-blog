---
title: "Azure Lab: Automating Workflows with Logic Apps and Azure Functions"
date: "2026-12-14"
draft: false
tags: ["Azure Administrator", "Intermediate", "Hands-On Lab"]
categories: ["Azure Administrator"]
---

## 1. Lab Objective & Free Open-Source Prerequisites

### 1.1 Lab Objective
The purpose of this hands‑on lab is to build a **production‑grade, end‑to‑end automated workflow** that ingests data from an Azure Storage Queue, processes it with an **Azure Function (Node.js)**, and then routes the result to downstream systems using **Azure Logic Apps**. By the end of the lab you will have:

| # | Capability |
|---|------------|
| 1 | Provision a **Resource Group**, **Storage Account**, **Queue**, **Function App**, and **Logic App** using **Azure CLI** and **Bicep**. |
| 2 | Write a **serverless function** that validates JSON payloads, enriches them with a lookup table stored in Azure Table Storage, and publishes the enriched message to a second queue. |
| 3 | Design a **Logic App** that triggers on the second queue, calls an external REST API, stores the response in Azure Cosmos DB, and sends a Teams notification. |
| 4 | Implement **observability** (Azure Monitor, Application Insights) and **security hardening** (Managed Identities, Private Endpoints, RBAC). |
| 5 | Validate the entire pipeline with automated tests and troubleshoot common failure points. |

### 1.2 Free / Open‑Source Prerequisites
| Tool | License | Why it’s needed | Installation |
|------|---------|----------------|--------------|
| **Azure CLI (az)** | MIT | Declarative provisioning, scripting, and verification. | `curl -sL https://aka.ms/InstallAzureCLIDeb | sudo bash` (Linux) or use the MSI installer for Windows. |
| **Bicep CLI** | MIT | Native IaC language for Azure, compiles to ARM JSON. | `az bicep install` (requires Azure CLI ≥2.20). |
| **Node.js (v20 LTS)** | MIT | Runtime for Azure Functions (Node.js). | `curl -fsSL https://deb.nodesource.com/setup_20.x | sudo -E bash - && sudo apt-get install -y nodejs` |
| **Visual Studio Code + Azure Tools Extension** | MIT | Inline editing, debugging, and deployment of Functions/Logic Apps. | `snap install --classic code` then install “Azure Functions” and “Azure Logic Apps” extensions. |
| **jq** | MIT | JSON parsing in Bash scripts. | `sudo apt-get install -y jq` |
| **Git** | GPL‑2.0 | Source control for IaC and function code. | `sudo apt-get install -y git` |
| **Docker (optional)** | Apache 2.0 | Local testing of Function runtime containers. | Follow Docker CE install guide for your OS. |

> **Note:** All tools above are free to download and run on any OS (Linux, macOS, Windows). The Azure resources created in this lab are covered by the **Azure free tier** (12‑month free services + $200 credit). Ensure you stay within the free limits (e.g., Function Consumption plan, Standard Storage, Logic Apps Consumption tier).

---

## 2. Enterprise Architecture Topology

The diagram below reflects a **zero‑trust, hub‑spoke** topology typical for a mid‑size enterprise that wants to isolate workloads while still enabling seamless data flow between serverless components.

```mermaid
graph TD
    subgraph Hub["Hub Virtual Network (10.0.0.0/16)"]
        GW["VPN Gateway (Azure)"]
        FW["Azure Firewall"]
        DNS["Azure DNS Private Resolver"]
    end

    subgraph Spoke["Spoke VNet (10.1.0.0/16)"]
        SA["Storage Account (stlablogic)"]
        Q1["Queue: inbound-queue"]
        Q2["Queue: outbound-queue"]
        FT["Table Storage (Lookup)"]
        CF["Cosmos DB (SQL API)"]
        FN["Function App (func‑lab)"]
        LA["Logic App (logic‑lab)"]
        MI["Managed Identity (lab‑mi)"]
    end

    subgraph External["External Services"]
        API["Third‑Party REST API"]
        TEAMS["Microsoft Teams Webhook"]
    end

    GW --> FW
    FW --> DNS
    DNS --> SA
    DNS --> FN
    DNS --> LA
    SA --> Q1
    SA --> Q2
    SA --> FT
    FN --> Q1
    FN --> Q2
    FN --> MI["Managed Identity (lab‑mi)"]
    LA --> Q2
    LA --> API
    LA --> CF
    LA --> TEAMS
    MI --> SA
    MI --> CF
    MI --> Q2
```

**Key architectural notes**

| Component | Purpose | Security Controls |
|-----------|---------|-------------------|
| **Hub VNet** | Centralized egress/ingress point, shared services (DNS, Firewall). | Azure Firewall with Application Rules, NSG on Gateway subnet. |
| **Spoke VNet** | Isolated environment for serverless workloads. | NSG allowing only required ports (443) from Hub. |
| **Storage Account** | Holds queues, tables, and function code. | Private Endpoint, encryption at rest, soft delete. |
| **Function App** | Stateless processing of inbound messages. | **Managed Identity**, **VNet Integration**, **Application Insights**. |
| **Logic App** | Orchestrates downstream calls. | **Managed Identity**, **Private Endpoint** for Cosmos DB, **Integration Service Environment (ISE)** optional for higher isolation. |
| **Cosmos DB** | Persists enriched data. | **Private Endpoint**, **RBAC**, **Encryption at rest**, **Continuous backup**. |
| **Third‑Party API** | External enrichment service (simulated). | Calls over HTTPS, limited to specific IP ranges via Azure Firewall. |
| **Teams Webhook** | Notification channel. | Outbound only, restricted via firewall rule. |

---

## 3. Address & Resource Inventory Table

| Resource Type | Name (global unique) | Azure Region | SKU / Tier | Private Endpoint? | Managed Identity? |
|---------------|----------------------|--------------|------------|-------------------|-------------------|
| Resource Group | `rg-lab-logic` | `East US` | N/A | N/A | N/A |
| Storage Account | `stlablogic` | `East US` | Standard\_LRS | ✅ (subnet `spoke-storage`) | ✅ (`lab-mi`) |
| Queue (inbound) | `inbound-queue` | `stlablogic` | N/A | N/A | N/A |
| Queue (outbound) | `outbound-queue` | `stlablogic` | N/A | N/A | N/A |
| Table Storage | `lookup-table` | `stlablogic` | N/A | N/A | N/A |
| Function App | `func-lab` | `East US` | Consumption (Y1) | ✅ (subnet `spoke-func`) | ✅ (`lab-mi`) |
| Logic App | `logic-lab` | `East US` | Consumption | ✅ (subnet `spoke-logic`) | ✅ (`lab-mi`) |
| Cosmos DB (SQL) | `cosmos-lab` | `East US` | Serverless | ✅ (subnet `spoke-cosmos`) | ✅ (`lab-mi`) |
| Virtual Network (Hub) | `vnet-hub` | `East US` | /16 | N/A | N/A |
| Virtual Network (Spoke) | `vnet-spoke` | `East US` | /16 | N/A | N/A |
| Subnet (Function) | `subnet-func` | `vnet-spoke` | /24 | ✅ | ✅ |
| Subnet (Logic) | `subnet-logic` | `vnet-spoke` | /24 | ✅ | ✅ |
| Subnet (Storage) | `subnet-storage` | `vnet-spoke` | /24 | ✅ | ✅ |
| Subnet (Cosmos) | `subnet-cosmos` | `vnet-spoke` | /24 | ✅ | ✅ |
| Managed Identity | `lab-mi` | `East US` | N/A | N/A | N/A |
| Azure Firewall | `fw-hub` | `East US` | Standard | N/A | N/A |
| VPN Gateway | `gw-hub` | `East US` | Basic | N/A | N/A |

---

## 4. Step‑by‑Step Configuration

> **Tip:** All Bash snippets assume you are logged in (`az login`) and have set the default subscription (`az account set -s <SUB_ID>`). Replace placeholder values (`<...>`) with your own naming conventions.

### 4.1 Create Resource Group & Core Network

```bash
# Variables
RG="rg-lab-logic"
LOCATION="eastus"
VNET_HUB="vnet-hub"
VNET_SPOKE="vnet-spoke"
PREFIX_HUB="10.0.0.0/16"
PREFIX_SPOKE="10.1.0.0/16"

# Create RG
az group create --name $RG --location $LOCATION

# Hub VNet
az network vnet create \
  --resource-group $RG \
  --name $VNET_HUB \
  --address-prefix $PREFIX_HUB \
  --subnet-name "GatewaySubnet" \
  --subnet-prefix "10.0.0.0/24"

# Spoke VNet
az network vnet create \
  --resource-group $RG \
  --name $VNET_SPOKE \
  --address-prefix $PREFIX_SPOKE \
  --subnet-name "subnet-func" \
  --subnet-prefix "10.1.1.0/24" \
  --subnet-name "subnet-logic" \
  --subnet-prefix "10.1.2.0/24" \
  --subnet-name "subnet-storage" \
  --subnet-prefix "10.1.3.0/24" \
  --subnet-name "subnet-cosmos" \
  --subnet-prefix "10.1.4.0/24"
```

#### 4.1.1 Deploy Azure Firewall (Hub)

```bash
FW_NAME="fw-hub"
FW_SUBNET="AzureFirewallSubnet"
FW_SUBNET_PREFIX="10.0.1.0/24"

# Create firewall subnet
az network vnet subnet create \
  --resource-group $RG \
  --vnet-name $VNET_HUB \
  --name $FW_SUBNET \
  --address-prefix $FW_SUBNET_PREFIX

# Deploy firewall
az network firewall create \
  --resource-group $RG \
  --name $FW_NAME \
  --location $LOCATION

# Associate firewall with subnet
az network firewall ip-config create \
  --resource-group $RG \
  --firewall-name $FW_NAME \
  --name "fw-ipconfig" \
  --public-ip-address $(az network public-ip create \
      --resource-group $RG \
      --name "${FW_NAME}-pip" \
      --sku Standard \
      --query publicIp.ipAddress -o tsv) \
  --vnet-name $VNET_HUB
```

> **Firewall rule example** – allow outbound HTTPS to the third‑party API (IP range `203.0.113.0/24`).

```bash
az network firewall network-rule create \
  --resource-group $RG \
  --firewall-name $FW_NAME \
  --collection-name "Allow-External-API" \
  --name "Allow-API-HTTPS" \
  --protocols "TCP" \
  --source-addresses "*" \
  --destination-addresses "203.0.113.0/24" \
  --destination-ports "443" \
  --action "Allow" \
  --priority 100 \
  --rule-type "NetworkRule"
```

### 4.2 Deploy Storage Account with Private Endpoints

```bash
STORAGE_NAME="stlablogic"
STORAGE_SKU="Standard_LRS"

# Create storage account
az storage account create \
  --name $STORAGE_NAME \
  --resource-group $RG \
  --location $LOCATION \
  --sku $STORAGE_SKU \
  --kind StorageV2 \
  --allow-blob-public-access false \
  --default-action Deny \
  --https-only true

# Enable hierarchical namespace (optional for Data Lake Gen2)
# az storage account update --name $STORAGE_NAME --resource-group $RG --enable-hierarchical-namespace true

# Create queues
az storage queue create \
  --account-name $STORAGE_NAME \
  --name "inbound-queue"

az storage queue create \
  --account-name $STORAGE_NAME \
  --name "outbound-queue"

# Create table for lookup data
az storage table create \
  --account-name $STORAGE_NAME \
  --name "lookup-table"

# Private Endpoint for Storage
az network private-endpoint create \
  --resource-group $RG \
  --name "pe-storage" \
  --vnet-name $VNET_SPOKE \
  --subnet "subnet-storage" \
  --private-connection-resource-id $(az storage account show \
      --name $STORAGE_NAME \
      --resource-group $RG \
      --query id -o tsv) \
  --group-id "blob" \
  --connection-name "pe-storage-blob"

az network private-dns zone create \
  --resource-group $RG \
  --name "privatelink.blob.core.windows.net"

az network private-dns link vnet create \
  --resource-group $RG \
  --zone-name "privatelink.blob.core.windows.net" \
  --name "link-storage-vnet" \
  --virtual-network $VNET_SPOKE \
  --registration-enabled false

az network private-dns record-set a create \
  --resource-group $RG \
  --zone-name "privatelink.blob.core.windows.net" \
  --name $STORAGE_NAME

# Populate the A record with the private IP of the endpoint
PE_IP=$(az network private-endpoint show \
  --resource-group $RG \
  --name "pe-storage" \
  --query "customDnsConfigs[0].ipAddresses[0]" -o tsv)

az network private-dns record-set a add-record \
  --resource-group $RG \
  --zone-name "privatelink.blob.core.windows.net" \
  --record-set-name $STORAGE_NAME \
  --ipv4-address $PE_IP
```

### 4.3 Create Managed Identity and Assign Permissions

```bash
MI_NAME="lab-mi"

# Create system-assigned identity (attached later to Function & Logic)
az identity create \
  --name $MI_NAME \
  --resource-group $RG \
  --location $LOCATION

MI_ID=$(az identity show -g $RG -n $MI_NAME --query id -o tsv)
MI_CLIENT_ID=$(az identity show -g $RG -n $MI_NAME --query clientId -o tsv)

# Grant Storage Queue Data Contributor to the identity
az role assignment create \
  --assignee $MI_CLIENT_ID \
  --role "Storage Queue Data Contributor" \
  --scope $(az storage account show -n $STORAGE_NAME -g $RG --query id -o tsv)

# Grant Table Data Contributor
az role assignment create \
  --assignee $MI_CLIENT_ID \
  --role "Storage Table Data Contributor" \
  --scope $(az storage account show -n $STORAGE_NAME -g $RG --query id -o tsv)

# Grant Cosmos DB Built‑in Data Reader/Writer
az cosmosdb sql role definition create \
  --account-name "cosmos-lab" \
  --resource-group $RG \
  --body '{
    "Id": "lab-cosmos-writer",
    "RoleName": "lab-cosmos-writer",
    "Type": "CustomRole",
    "AssignableScopes": ["/dbs"],
    "Permissions": [
      {
        "DataActions": [
          "Microsoft.DocumentDB/databaseAccounts/sqlDatabases/containers/items/create",
          "Microsoft.DocumentDB/databaseAccounts/sqlDatabases/containers/items/read",
          "Microsoft.DocumentDB/databaseAccounts/sqlDatabases/containers/items/replace"
        ],
        "NotDataActions": []
      }
    ]
  }'

# Assign the role to the MI (replace <cosmos-id> with actual resource ID)
COSMOS_ID=$(az cosmosdb show -n "cosmos-lab" -g $RG --query id -o tsv)

az cosmosdb sql role assignment create \
  --account-name "cosmos-lab" \
  --resource-group $RG \
  --role-definition-id $(az cosmosdb sql role definition list \
      --account-name "cosmos-lab" \
      --resource-group $RG \
      --query "[?roleName=='lab-cosmos-writer'].id" -o tsv) \
  --principal-id $MI_CLIENT_ID \
  --scope $COSMOS_ID
```

### 4.4 Deploy Azure Function (Node.js) via Bicep

Create a **Bicep** file `function.bicep` in your repo:

```bicep
param location string = resourceGroup().location
param functionAppName string
param storageAccountName string
param vnetName string
param subnetName string
param identityId string

resource storage 'Microsoft.Storage/storageAccounts@2022-09-01' existing = {
  name: storageAccountName
}

resource vnet 'Microsoft.Network/virtualNetworks@2022-07-01' existing = {
  name: vnetName
}

resource subnet 'Microsoft.Network/virtualNetworks/subnets@2022-07-01' existing = {
  parent: vnet
  name: subnetName
}

resource funcPlan 'Microsoft.Web/serverfarms@2022-03-01' = {
  name: '${functionAppName}-plan'
  location: location
  sku: {
    name: 'Y1' // Consumption
    tier: 'Dynamic'
  }
  kind: 'functionapp'
  properties: {
    reserved: true // Linux
  }
}

resource funcApp 'Microsoft.Web/sites@2022-03-01' = {
  name: functionAppName
  location: location
  kind: 'functionapp,linux'
  identity: {
    type: 'UserAssigned'
    userAssignedIdentities: {
      '${identityId}': {}
    }
  }
  properties: {
    serverFarmId: funcPlan.id
    siteConfig: {
      linuxFxVersion: 'Node|20'
      appSettings: [
        {
          name: 'WEBSITE_RUN_FROM_PACKAGE'
          value: '1' // We'll upload zip later
        }
        {
          name: 'AzureWebJobsStorage'
          value: storage.listKeys().keys[0].value
        }
        {
          name: 'FUNCTIONS_EXTENSION_VERSION'
          value: '~4'
        }
        {
          name: 'WEBSITE_VNET_ROUTE_ALL'
          value: '1'
        }
        {
          name: 'WEBSITE_DNS_SERVER'
          value: '168.63.129.16' // Azure DNS
        }
      ]
    }
    httpsOnly: true
    virtualNetworkSubnetId: subnet.id
  }
}
```

Deploy the Bicep template:

```bash
FUNC_APP="func-lab"
SUBNET_FUNC="subnet-func"

az deployment group create \
  --resource-group $RG \
  --template-file function.bicep \
  --parameters functionAppName=$FUNC_APP \
               storageAccountName=$STORAGE_NAME \
               vnetName=$VNET_SPOKE \
               subnetName=$SUBNET_FUNC \
               identityId=$(az identity show -g $RG -n $MI_NAME --query id -o tsv)
```

#### 4.4.1 Function Code

Create a folder `function-code` locally:

```bash
mkdir function-code && cd function-code
npm init -y
npm install @azure/storage-queue @azure/data-tables @azure/identity
```

Create `index.js`:

```javascript
// index.js - Azure Function (Node.js 20) triggered by Queue Storage
const { QueueServiceClient } = require("@azure/storage-queue");
const { TableClient } = require("@azure/data-tables");
const { DefaultAzureCredential } = require("@azure/identity");

// Environment variables injected by Azure Functions runtime
const inboundQueueName = "inbound-queue";
const outboundQueueName = "outbound-queue";
const storageAccount = process.env.AZURE_STORAGE_ACCOUNT; // set via app settings
const credential = new DefaultAzureCredential();

module.exports = async function (context, myQueueItem) {
  context.log("Received message:", myQueueItem);

  // 1️⃣ Parse incoming JSON
  let payload;
  try {
    payload = JSON.parse(myQueueItem);
  } catch (e) {
    context.log.error("Invalid JSON payload:", e);
    // Dead‑letter handling could be added here
    return;
  }

  // 2️⃣ Enrich using Table Storage lookup
  const tableClient = new TableClient(
    `https://${storageAccount}.table.core.windows.net`,
    "lookup-table",
    credential
  );

  let enrichment = {};
  try {
    const entity = await tableClient.getEntity("LookupPartition", payload.type);
    enrichment = entity ? entity : {};
  } catch (e) {
    context.log.warn("Lookup miss or table error:", e.message);
  }

  const enrichedPayload = {
    ...payload,
    ...enrichment,
    processedAt: new Date().toISOString(),
  };

  // 3️⃣ Push enriched payload to outbound queue
  const queueService = new QueueServiceClient(
    `https://${storageAccount}.queue.core.windows.net`,
    credential
  );
  const outboundQueue = queueService.getQueueClient(outboundQueueName);
  await outboundQueue.sendMessage(Buffer.from(JSON.stringify(enrichedPayload)).toString('base64'));

  context.log("Enriched message sent to outbound queue.");
};
```

Create `function.json` (required by Azure Functions runtime):

```json
{
  "bindings": [
    {
      "type": "queueTrigger",
      "direction": "in",
      "name": "myQueueItem",
      "queueName": "inbound-queue",
      "connection": "AzureWebJobsStorage"
    }
  ],
  "scriptFile": "index.js"
}
```

Package and deploy:

```bash
cd ..
zip -r function.zip function-code/*

# Upload zip to Function App (run-from-package)
az functionapp deployment source config-zip \
  --resource-group $RG \
  --name $FUNC_APP \
  --src function.zip
```

### 4.5 Deploy Azure Logic App (Consumption) via Azure Portal or ARM

For reproducibility we’ll use **ARM JSON** generated by the Logic Apps Designer. Below is a minimal template `logicapp.json` that you can deploy with `az deployment group create`.

```json
{
  "$schema": "https://schema.management.azure.com/schemas/2019-04-01/deploymentTemplate.json#",
  "contentVersion": "1.0.0.0",
  "parameters": {
    "logicAppName": {
      "type": "string"
    },
    "location": {
      "type": "string",
      "defaultValue": "[resourceGroup().location]"
    },
    "storageAccountName": {
      "type": "string"
    },
    "queueName": {
      "type": "string",
      "defaultValue": "outbound-queue"
    },
    "cosmosAccountName": {
      "type": "string"
    },
    "teamsWebhookUrl": {
      "type": "secureString"
    },
    "managedIdentityId": {
      "type": "string"
    }
  },
  "resources": [
    {
      "type": "Microsoft.Logic/workflows",
      "apiVersion": "2022-07-01",
      "name": "[parameters('logicAppName')]",
      "location": "[parameters('location')]",
      "identity": {
        "type": "UserAssigned",
        "userAssignedIdentities": {
          "[parameters('managedIdentityId')]": {}
        }
      },
      "properties": {
        "definition": {
          "$schema": "https://schema.management.azure.com/providers/Microsoft.Logic/schemas/2016-06-01/workflowdefinition.json#",
          "contentVersion": "1.0.0.0",
          "parameters": {},
          "triggers": {
            "When_a_message_is_received_in_a_queue": {
              "type": "ApiConnection",
              "inputs": {
                "host": {
                  "connection": {
                    "name": "@parameters('$connections')['azurequeues']['connectionId']"
                  }
                },
                "method": "get",
                "path": "/queues/@{encodeURIComponent('outbound-queue')}/messages",
                "queries": {
                  "visibilityTimeout": "30",
                  "numOfMessages": "1"
                }
              },
              "recurrence": {
                "frequency": "Minute",
                "interval": 1
              }
            }
          },
          "actions": {
            "Parse_JSON": {
              "type": "ParseJson",
              "inputs": {
                "content": "@triggerBody()?['contentData']",
                "schema": {
                  "type": "object",
                  "properties": {
                    "id": { "type": "string" },
                    "type": { "type": "string" },
                    "payload": { "type": "object" },
                    "processedAt": { "type": "string", "format": "date-time" }
                  },
                  "required": ["id", "type", "payload"]
                }
              }
            },
            "Call_External_API": {
              "type": "Http",
              "inputs": {
                "method": "POST",
                "uri": "https://api.example.com/enrich",
                "headers": {
                  "Content-Type": "application/json"
                },
                "body": {
                  "id": "@{body('Parse_JSON')?['id']}",
                  "type": "@{body('Parse_JSON')?['type']}",
                  "payload": "@{body('Parse_JSON')?['payload']}"
                }
              },
              "runAfter": {
                "Parse_JSON": [ "Succeeded" ]
              }
            },
            "Create_CosmosDB_Document": {
              "type": "ApiConnection",
              "inputs": {
                "host": {
                  "connection": {
                    "name": "@parameters('$connections')['azurecosmosdb']['connectionId']"
                  }
                },
                "method": "post",
                "path": "/databases/EnrichedDB/containers/Items/docs",
                "body": {
                  "id": "@{body('Parse_JSON')?['id']}",
                  "type": "@{body('Parse_JSON')?['type']}",
                  "payload": "@{body('Parse_JSON')?['payload']}",
                  "enriched": "@{body('Call_External_API')?['body']}",
                  "processedAt": "@{body('Parse_JSON')?['processedAt']}"
                }
              },
              "runAfter": {
                "Call_External_API": [ "Succeeded" ]
              }
            },
            "Send_Teams_Notification": {
              "type": "Http",
              "inputs": {
                "method": "POST",
                "uri": "@{parameters('teamsWebhookUrl')}",
                "headers": {
                  "Content-Type": "application/json"
                },
                "body": {
                  "text": "✅ Enriched record **@{body('Parse_JSON')?['id']}** stored in Cosmos DB."
                }
              },
              "runAfter": {
                "Create_CosmosDB_Document": [ "Succeeded" ]
              }
            }
          },
          "outputs": {}
        },
        "parameters": {
          "$connections": {
            "value": {
              "azurequeues": {
                "connectionId": "/subscriptions/<SUB_ID>/resourceGroups/<RG>/providers/Microsoft.Web/connections/azurequeues",
                "connectionName": "azurequeues",
                "id": "/subscriptions/<SUB_ID>/providers/Microsoft.Web/locations/<LOCATION>/managedApis/azurequeues"
              },
              "azurecosmosdb": {
                "connectionId": "/subscriptions/<SUB_ID>/resourceGroups/<RG>/providers/Microsoft.Web/connections/azurecosmosdb",
                "connectionName": "azurecosmosdb",
                "id": "/subscriptions/<SUB_ID>/providers/Microsoft.Web/locations/<LOCATION>/managedApis/azurecosmosdb"
              }
            }
          }
        }
      }
    }
  ]
}
```

Deploy:

```bash
LOGIC_APP="logic-lab"
COSMOS_ACCOUNT="cosmos-lab"
TEAMS_WEBHOOK="<YOUR_TEAMS_WEBHOOK_URL>"

az deployment group create \
  --resource-group $RG \
  --template-file logicapp.json \
  --parameters logicAppName=$LOGIC_APP \
               storageAccountName=$STORAGE_NAME \
               cosmosAccountName=$COSMOS_ACCOUNT \
               teamsWebhookUrl=$TEAMS_WEBHOOK \
               managedIdentityId=$MI_ID
```

> **Important:** After deployment, go to the **Logic App Designer** in the Azure portal, click **API connections**, and **authorize** the Azure Queue and Cosmos DB connections using the **Managed Identity** (`lab-mi`). This step binds the identity to the connections, eliminating secrets.

### 4.6 Populate Table Storage Lookup Data

```bash
# Example lookup: map "type" => enrichment fields
cat <<EOF > lookup.csv
PartitionKey,RowKey,EnrichmentField1,EnrichmentField2
LookupPartition,order,{"category":"e‑commerce","priority":"high"}
LookupPartition,invoice,{"category":"finance","priority":"medium"}
LookupPartition,alert,{"category":"ops","priority":"critical"}
EOF

az storage entity insert-batch \
  --account-name $STORAGE_NAME \
  --table-name lookup-table \
  --source lookup.csv
```

### 4.7 Seed the Inbound Queue with Test Messages

```bash
QUEUE_URL=$(az storage account show-connection-string \
  -n $STORAGE_NAME -g $RG --query connectionString -o tsv)

# Helper function to push a base64‑encoded message
push_message() {
  local payload=$1
  local b64=$(echo -n "$payload" | base64)
  az storage message put \
    --account-name $STORAGE_NAME \
    --queue-name inbound-queue \
    --content $b64
}

# Sample payloads
push_message '{"id":"msg-001","type":"order","payload":{"orderId":"ORD123","amount":250}}'
push_message '{"id":"msg-002","type":"invoice","payload":{"invoiceId":"INV456","total":1200}}'
push_message '{"id":"msg-003","type":"alert","payload":{"alertId":"ALRT789","severity":"high"}}'
```

---

## 5. Verification & Troubleshooting Commands

### 5.1 Verify Function Execution via Application Insights

```bash
APP_INSIGHTS=$(az functionapp show \
  -g $RG -n $FUNC_APP \
  --query "identity.principalId" -o tsv)

# Query recent traces (last 5 minutes)
az monitor log-analytics query \
  --workspace $(az monitor log-analytics workspace list -g $RG --query "[0].id" -o tsv) \
  --analytics-query "traces | where timestamp > ago(5m) and customDimensions['AppName'] == '$FUNC_APP' | project timestamp, message, severityLevel" \
  --output table
```

**Expected output (sample):**

```
Timestamp                     Message                                 SeverityLevel
----------------------------  --------------------------------------  -------------
2026-12-14T10:12:34.123Z      Received message: {"id":"msg-001"...    0
2026-12-14T10:12:35.456Z      Enriched message sent to outbound queue. 0
```

### 5.2 Check Queue Lengths

```bash
az storage queue stats \
  --account-name $STORAGE_NAME \
  --queue-name inbound-queue \
  --query "approximateMessageCount"

az storage queue stats \
  --account-name $STORAGE_NAME \
  --queue-name outbound-queue \
  --query "approximateMessageCount"
```

**Expected:** `inbound-queue` should be `0` after processing; `outbound-queue` should be `3` (or the number of test messages you sent).

### 5.3 Validate Logic App Run History

```bash
az logic workflow run list \
  -g $RG \
  -n $LOGIC_APP \
  --query "[?status=='Succeeded'].{RunId: name, Start: startTime, End: endTime}" \
  -o table
```

**Sample output:**

```
RunId                                 Start                         End
------------------------------------  ---------------------------   ---------------------------
20231214094500abcdef1234567890        2026-12-14T09:45:00Z          2026-12-14T09:45:12Z
20231214094600fedcba9876543210        2026-12-14T09:46:00Z          2026-12-14T09:46:10Z
```

To drill into a specific run:

```bash
RUN_ID="20231214094500abcdef1234567890"
az logic workflow run show \
  -g $RG \
  -n $LOGIC_APP \
  --name $RUN_ID \
  -o json | jq '.properties.trigger'   # shows trigger payload
```

### 5.4 Verify Cosmos DB Document Insertion

```bash
az cosmosdb sql query \
  --account-name $COSMOS_ACCOUNT \
  --resource-group $RG \
  --database-name EnrichedDB \
  --container-name Items \
  --query "SELECT TOP 5 c.id, c.type, c.enriched FROM c"
```

**Expected JSON snippet:**

```json
[
  {
    "id": "msg-001",
    "type": "order",
    "enriched": { "status": "processed", "category": "e‑commerce" }
  },
  ...
]
```

### 5.5 Common Failure Points & Fixes

| Symptom | Likely Cause | Diagnostic Command | Fix |
|---------|--------------|---------------------|-----|
| Function logs show **“AuthenticationFailed”** when accessing Queue | Managed Identity not granted `Storage Queue Data Contributor` | `az role assignment list --assignee $MI_CLIENT_ID --scope $(az storage account show -n $STORAGE_NAME -g $RG --query id -o tsv)` | Re‑assign role or wait for propagation (up to 5 min). |
| Logic App run fails with **“401 Unauthorized”** on Cosmos DB action | Cosmos DB RBAC role missing or connection not using Managed Identity | Check connection resource: `az resource show -g $RG -n <connection-name> --resource-type "Microsoft.Web/connections"` | Re‑authorize connection with the same Managed Identity; ensure role assignment includes `Microsoft.DocumentDB/.../items/create`. |
| Queue messages reappear after processing | Function throws unhandled exception, causing message to be **abandoned** | Look at Application Insights trace for `Function failed` | Add try/catch around Table lookup and queue send; ensure `context.done()` is called. |
| Teams webhook not delivering | Outbound firewall rule missing for Teams IP ranges | `az network firewall network-rule list --resource-group $RG --firewall-name $FW_NAME` | Add rule for `13.107.0.0/16` (Microsoft Teams) on port 443. |
| Private Endpoint DNS resolution fails | Private DNS zone not linked to VNet | `az network private-dns link vnet show -g $RG -z privatelink.blob.core.windows.net -n link-storage-vnet` | Ensure `registration-enabled` is `false` and link status is `Succeeded`. |

---

## 6. Security Hardening & Production Best Practices