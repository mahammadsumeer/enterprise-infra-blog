---
title: "Hardware Lab: Fiber Optic Cable Testing, OTDR Use, and Link Verification"
date: "2026-12-08"
draft: false
tags: ["Hardware & Networking", "Beginner", "Hands-On Lab"]
categories: ["Hardware & Networking"]
---

## 1. Lab Objective & Free Open-Source Prerequisites

### 1.1 Lab Objective
The purpose of this hands‑on lab is to give network engineers, field technicians, and DevSecOps practitioners a **production‑grade, repeatable workflow** for:

1. **Physical verification** of a newly installed single‑mode fiber link using an Optical Time‑Domain Reflectometer (OTDR).
2. **Loss testing** with a free, open‑source optical power meter/laser source pair (e.g., `optical-test` on Linux).
3. **Logical verification** of the Ethernet interface on the connected switches/routers (speed, duplex, auto‑negotiation, and error counters).
4. **Documentation** of the test results in a format that can be ingested by a CMDB or network‑automation pipeline.

By the end of the lab you will have a **complete test report** (PDF/HTML) generated automatically from the command line, and you will understand how to embed the results into a CI/CD pipeline for ongoing link health monitoring.

### 1.2 Open‑Source Prerequisites
| Category | Tool | License | Installation (Linux) |
|----------|------|---------|----------------------|
| OTDR control & data capture | **OTDRpy** (Python wrapper for generic USB OTDRs) | MIT | `pip install otdrpy` |
| Optical power measurement | **optical-test** (CLI utilities `laser`, `powermeter`) | GPL‑3.0 | `sudo apt-get install optical-test` |
| Ethernet diagnostics | **ethtool**, **ip**, **tcpdump**, **iperf3** | GPL‑2.0 / BSD | `sudo apt-get install ethtool iproute2 tcpdump iperf3` |
| Reporting & PDF generation | **pandoc**, **wkhtmltopdf**, **Jinja2** (templating) | GPL‑2.0 / LGPL‑3.0 | `sudo apt-get install pandoc wkhtmltopdf python3-jinja2` |
| Version control & CI | **Git**, **GitHub Actions** (free tier) | GPL‑2.0 / MIT | `sudo apt-get install git` |
| Data storage | **SQLite** (lightweight) | Public Domain | `sudo apt-get install sqlite3` |

> **Note:** All tools are available on any modern Debian/Ubuntu distribution (20.04+). For Red Hat‑based systems replace `apt-get` with `dnf` or `yum`.

### 1.3 Hardware Required
| Item | Quantity | Minimum Spec |
|------|----------|--------------|
| OTDR (compatible with USB or Ethernet) | 1 | Single‑mode, 0.1 µs resolution |
| Optical Power Meter (e.g., OpenFiber PowerMeter) | 1 | Wavelength 1310 nm & 1550 nm |
| Laser Source (e.g., OpenFiber Laser) | 1 | Adjustable output 0‑10 dBm |
| Fiber Patch Panel with LC/SC adapters | 1 | Cleaned, APC or PC as per design |
| Two SFP+ transceivers (10 GbE, single‑mode) | 2 | Vendor‑agnostic, DDM capable |
| Managed Switch or Router with SFP+ ports | 1 | Cisco IOS‑XE, JunOS, or open‑source (e.g., Cumulus) |
| Laptop (Ubuntu 22.04 LTS) | 1 | 8 GB RAM, 2 CPU cores, USB‑3.0 |
| Optional: Fiber cleaning kit, inspection scope | – | – |

All software components are **free and open source**; the only cost is the OTDR and power meter hardware, which can be borrowed from a lab inventory or rented from a telecom equipment provider.

---

## 2. Enterprise Architecture Topology

The following diagram illustrates the **minimal production topology** that the lab will emulate. It mirrors a typical data‑center edge where a **single‑mode fiber** connects a **Core Switch** to an **Aggregation Switch**. The OTDR and power‑meter are placed on the **Test Bench** side for initial verification, then removed for production.

```mermaid
graph LR
    A["Test Bench (Laptop – Ubuntu)"] --> B["OTDR (OTDRpy)"]
    B --> C["Fiber Patch Panel (LC)"]
    C --> D["Fiber Link (Single‑Mode 10 GbE)"]
    D --> E["Core Switch (SFP+ Slot 1)"]
    D --> F["Aggregation Switch (SFP+ Slot 2)"]
    E --> G["Server Farm (10 GbE)"]
    F --> H["Edge Router (10 GbE)"]
    style A fill:#f9f,stroke:#333,stroke-width:2px
    style B fill:#bbf,stroke:#333,stroke-width:2px
    style C fill:#ddf,stroke:#333,stroke-width:2px
    style D stroke:#0a0,stroke-width:3px
    style E fill:#cfc,stroke:#333,stroke-width:2px
    style F fill:#cfc,stroke:#333,stroke-width:2px
    style G fill:#ffc,stroke:#333,stroke-width:2px
    style H fill:#ffc,stroke:#333,stroke-width:2px
```

*Key points*:

* **OTDR** is only connected during the **pre‑deployment** phase.  
* After the OTDR pass, the **OTDR** and **Power Meter** are disconnected, and the **SFP+ transceivers** are left in place for production traffic.  
* The **Core Switch** and **Aggregation Switch** are configured for **10 GbE full‑duplex**, **auto‑negotiation disabled**, and **DDM (Digital Diagnostic Monitoring)** enabled to allow continuous optical health checks.

---

## 3. Addressing & Resource Inventory Table

| Resource | IPv4 Address | IPv6 Address | MAC Address | Description |
|----------|--------------|--------------|-------------|-------------|
| Test Bench (Laptop) | 10.10.10.10/24 | fd00:10::10/64 | 00:1A:2B:3C:4D:5E | Host for OTDRpy, scripts, and reporting |
| Core Switch (Mgmt) | 10.10.10.1/24 | fd00:10::1/64 | 00:1B:2C:3D:4E:5F | Management VLAN 10 |
| Aggregation Switch (Mgmt) | 10.10.10.2/24 | fd00:10::2/64 | 00:1C:2D:3E:4F:5A | Management VLAN 10 |
| Core SFP+ (Port 1) | 10.20.20.1/30 | fd00:20::1/64 | 00:AA:BB:CC:DD:EE | 10 GbE link to Aggregation |
| Agg SFP+ (Port 2) | 10.20.20.2/30 | fd00:20::2/64 | 00:AA:BB:CC:DD:EF | 10 GbE link to Core |
| Server Farm (Mgmt) | 10.10.10.100/24 | fd00:10::100/64 | 00:1D:2E:3F:4A:5B | Example downstream device |
| Edge Router (Mgmt) | 10.10.10.200/24 | fd00:10::200/64 | 00:1E:2F:3A:4B:5C | Example upstream device |

> **Tip:** Use a **centralized IPAM** (e.g., phpIPAM) to store these values; the lab scripts pull them via a simple REST call (`curl http://ipam/api/v1/hosts?name=core-switch`).

---

## 4. Step‑by‑Step Configuration

> All commands below assume you are logged into the **Test Bench** (Ubuntu 22.04 LTS) with `sudo` privileges.  
> Replace interface names (`eth0`, `ens5f0`) with those that match your hardware.

### 4.1 Prepare the Test Environment

```bash
# Update the OS and install required packages
sudo apt-get update && sudo apt-get upgrade -y
sudo apt-get install -y python3-pip ethtool iproute2 tcpdump iperf3 \
    optical-test pandoc wkhtmltopdf sqlite3 git

# Install OTDRpy (Python wrapper)
pip3 install --user otdrpy

# Verify that the OTDR is visible over USB
lsusb | grep -i otdr
# Expected output (example):
# Bus 001 Device 005: ID 1234:5678 OpenFiber OTDR
```

### 4.2 Create a Project Directory & Git Repository

```bash
mkdir -p ~/fiber_lab/{scripts,results,docs}
cd ~/fiber_lab
git init .
git add .
git commit -m "Initial commit – lab skeleton"
```

### 4.3 OTDR Calibration & Baseline Capture

1. **Connect the OTDR** to the **Test Bench** via USB.  
2. **Attach the OTDR launch fiber** to the **Patch Panel** port *A* (the side that will later connect to the Core Switch).  
3. **Run a quick calibration** (the OTDR automatically compensates for connector loss).

```bash
# Run OTDRpy in interactive mode to calibrate
otdrpy calibrate --wavelength 1310 --pulse-width 10ns --range 10km
# Expected output:
# [INFO] Calibration complete – connector loss: 0.45 dB
```

4. **Capture a baseline trace** (store as JSON for later diff).

```bash
otdrpy trace --wavelength 1310 --pulse-width 10ns --range 10km \
    --output ~/fiber_lab/results/otdr_baseline_$(date +%F).json
# Expected output:
# [INFO] Trace saved to /home/ubuntu/fiber_lab/results/otdr_baseline_2026-12-08.json
```

### 4.4 Physical Link Insertion & Power‑Meter Test

1. **Disconnect the OTDR** and **plug the SFP+ transceivers** into the Core and Aggregation switches.  
2. **Insert the fiber** into the transceiver ports (LC).  
3. **Power‑meter test** – measure insertion loss at both ends.

```bash
# Set laser to 0 dBm at 1310 nm (default)
laser --wavelength 1310 --power 0dBm --output-on

# Measure received power on the opposite side (Aggregation)
powermeter --wavelength 1310 --read
# Expected output (example):
# Power: -2.3 dBm

# Compute loss: 0 dBm (launch) - (-2.3 dBm) = 2.3 dB
# This is within the design spec of < 3 dB for 10 km single‑mode.
```

> **Automation tip:** Wrap the above in a Bash function `measure_loss()` that logs the timestamp, wavelength, and measured power to a SQLite DB.

### 4.5 Switch Interface Configuration (Core Switch)

Assume the Core Switch runs **Cisco IOS‑XE**. Use a secure SSH session (`ssh admin@10.10.10.1`).

```text
enable
configure terminal
!
! Configure management VLAN
interface vlan10
 description Management VLAN
 ip address 10.10.10.1 255.255.255.0
 ipv6 address fd00:10::1/64
 no shutdown
!
! Configure the 10GbE SFP+ port
interface TenGigabitEthernet1/1/1
 description Link to Aggregation Switch
 description DDM enabled
 no switchport
 ip address 10.20.20.1 255.255.255.252
 ipv6 address fd00:20::1/64
 speed 10000
 duplex full
 no negotiation auto
 transceiver type SFP-10G-LR
!
! Enable DDM monitoring
monitor session 1 source interface TenGigabitEthernet1/1/1
!
end
write memory
```

### 4.6 Switch Interface Configuration (Aggregation Switch)

Assume the Aggregation Switch runs **JunOS**.

```text
configure
set interfaces xe-0/0/0 description "Link to Core Switch"
set interfaces xe-0/0/0 unit 0 family inet address 10.20.20.2/30
set interfaces xe-0/0/0 unit 0 family inet6 address fd00:20::2/64
set interfaces xe-0/0/0 ether-options speed 10g
set interfaces xe-0/0/0 ether-options duplex full
set interfaces xe-0/0/0 ether-options auto-negotiation disable
set interfaces xe-0/0/0 diagnostics optical-monitoring
commit and-quit
```

### 4.7 Verify Ethernet Link Parameters

Back on the **Test Bench**, use `ethtool` to query the SFP+ ports (assuming the laptop is connected to the Core Switch via a management Ethernet port `ens5f0`).

```bash
# Query the Core Switch port from the laptop (via SNMP or Netconf)
# Here we use SNMPwalk for simplicity (install snmp)
sudo apt-get install -y snmp
snmpwalk -v2c -c public 10.10.10.1 .1.3.6.1.2.1.2.2.1.5.1
# OID .1.3.6.1.2.1.2.2.1.5.1 = 10000000000 (10 Gbps)

# Verify DDM values (requires SNMP OID for optical diagnostics)
snmpwalk -v2c -c public 10.10.10.1 .1.3.6.1.4.1.9.9.13.1.3.1.1.5.1
# Expected output (example):
# iso.3.6.1.4.1.9.9.13.1.3.1.1.5.1 = Gauge32: 2.3 dBm (Tx Power)
# iso.3.6.1.4.1.9.9.13.1.3.1.1.6.1 = Gauge32: -2.3 dBm (Rx Power)
```

### 4.8 End‑to‑End Traffic Test with `iperf3`

```bash
# On the Server Farm (10.20.20.100) start iperf3 in server mode
ssh ubuntu@10.20.20.100 "iperf3 -s -D"

# On the Test Bench, generate a 10 Gbps TCP stream for 30 seconds
iperf3 -c 10.20.20.100 -P 4 -t 30 -b 10G
# Expected summary:
# [SUM]   0.00-30.00  sec  37.5 GBytes   10.7 Gbits/sec  0.000 ms  0/  0  (retr)
```

If the measured throughput is within **±5 %** of the nominal 10 Gbps, the link is considered **production ready**.

### 4.9 Automated Reporting Script (Python + Jinja2)

Create `~/fiber_lab/scripts/generate_report.py`:

```python
#!/usr/bin/env python3
import json, sqlite3, subprocess, datetime, os
from jinja2 import Environment, FileSystemLoader

DB_PATH = os.path.expanduser('~/fiber_lab/results/fiber_lab.db')
RESULTS_DIR = os.path.expanduser('~/fiber_lab/results')
TEMPLATE_DIR = os.path.expanduser('~/fiber_lab/docs')

def log_measurement(wavelength, power_dbm, loss_db):
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("""CREATE TABLE IF NOT EXISTS measurements (
        ts TEXT, wavelength INTEGER, power REAL, loss REAL)""")
    cur.execute("INSERT INTO measurements VALUES (?,?,?,?)",
                (datetime.datetime.utcnow().isoformat(),
                 wavelength, power_dbm, loss_db))
    conn.commit()
    conn.close()

def load_otdr_trace(trace_file):
    with open(trace_file) as f:
        return json.load(f)

def render_report(trace, measurements):
    env = Environment(loader=FileSystemLoader(TEMPLATE_DIR))
    tmpl = env.get_template('report_template.md')
    out = tmpl.render(trace=trace,
                      measurements=measurements,
                      generated=datetime.datetime.utcnow())
    report_path = os.path.join(RESULTS_DIR,
                               f'Fiber_Link_Report_{datetime.date.today()}.md')
    with open(report_path, 'w') as f:
        f.write(out)
    # Convert to PDF
    subprocess.run(['pandoc', report_path,
                    '-o', report_path.replace('.md', '.pdf)'],
                    '--pdf-engine=wkhtmltopdf'])
    print(f'Report generated: {report_path.replace(".md", ".pdf")}')

if __name__ == '__main__':
    # Example: read latest OTDR trace
    latest_trace = sorted([f for f in os.listdir(RESULTS_DIR) if f.startswith('otdr_baseline')])[-1]
    trace = load_otdr_trace(os.path.join(RESULTS_DIR, latest_trace))

    # Example: fetch last 5 measurements from DB
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("SELECT * FROM measurements ORDER BY ts DESC LIMIT 5")
    measurements = cur.fetchall()
    conn.close()

    render_report(trace, measurements)
```

Make it executable:

```bash
chmod +x ~/fiber_lab/scripts/generate_report.py
```

Run after the lab:

```bash
~/fiber_lab/scripts/generate_report.py
```

The script will produce a **Markdown** report and a **PDF** ready for archival.

---

## 5. Verification & Troubleshooting Commands (with Expected Terminal Outputs)

| Step | Command | Expected Output | Interpretation |
|------|---------|----------------|----------------|
| **5.1 OTDR trace sanity** | `otdrpy analyze --input ~/fiber_lab/results/otdr_baseline_2026-12-08.json` | `Event #1: Connector loss = 0.45 dB @ 0.0 km`<br>`Event #2: Splice loss = 0.12 dB @ 2.34 km`<br>`Event #3: End of fiber = 9.98 km` | All events within spec (connector < 0.5 dB, splice < 0.2 dB). |
| **5.2 Power‑meter loss** | `powermeter --wavelength 1550 --read` | `Power: -1.8 dBm` | With launch set to 0 dBm, loss = **1.8 dB** (acceptable for ≤ 2 km). |
| **5.3 Interface status (Core)** | `ssh admin@10.10.10.1 "show interfaces TenGigabitEthernet1/1/1 status"` | `TenGigabitEthernet1/1/1 is up, line protocol is up`<br>`  Hardware is Ten Gigabit Ethernet, address is 00AA.BBCC.DDEE` | Physical layer is operational. |
| **5.4 DDM diagnostics (Core)** | `ssh admin@10.10.10.1 "show interfaces TenGigabitEthernet1/1/1 transceiver detail"` | `Tx Power: 2.3 dBm`<br>`Rx Power: -2.3 dBm`<br>`Temperature: 42 C` | Tx/Rx within expected range; temperature < 70 C. |
| **5.5 Interface counters (Aggregation)** | `ssh admin@10.10.10.2 "show interfaces xe-0/0/0 extensive"` | `Input errors: 0`<br>`Output errors: 0`<br>`CRC errors: 0` | No layer‑1/2 errors. |
| **5.6 Ping test (L3)** | `ping -c 5 10.20.20.2` | `5 packets transmitted, 5 received, 0% packet loss, time 4004ms` | L3 connectivity confirmed. |
| **5.7 iperf3 throughput** | `iperf3 -c 10.20.20.100 -t 10 -b 10G` | `10.2 Gbits/sec` (±5 %) | Link can sustain design bandwidth. |
| **5.8 Packet loss detection** | `tcpdump -i ens5f0 -c 100 -w /tmp/capture.pcap` (run while iperf3 is active) | No retransmissions observed in the capture (verify with Wireshark). | Confirms clean physical link. |
| **5.9 DDM trend (post‑deployment)** | `snmpwalk -v2c -c public 10.10.10.1 .1.3.6.1.4.1.9.9.13.1.3.1.1` | `Tx Power: 2.2 dBm`<br>`Rx Power: -2.4 dBm` (stable over 24 h) | Ongoing health monitoring; schedule nightly cron job. |

### Common Failure Scenarios & Fixes

| Symptom | Likely Cause | Remedy |
|---------|--------------|--------|
| OTDR shows **high loss (> 5 dB)** at a connector | Dirty or damaged connector, or wrong fiber type (MM vs SM) | Clean with fiber inspection scope; verify fiber type matches transceiver (LR for SM). |
| Power‑meter reads **-10 dBm** (loss > 10 dB) | Broken fiber or macro‑bend | Perform a **visual fault locator (VFL)** test; replace the fiber segment. |
| Interface shows **down** after transceiver insertion | Incompatible SFP+ (vendor lock) or DDM disabled | Verify transceiver part number; enable `transceiver type` command or use a **vendor‑agnostic** SFP+. |
| `iperf3` reports **< 5 Gbps** on a 10 Gbps link | Duplex mismatch (unlikely on fiber) or **auto‑negotiation** still enabled | Ensure `no negotiation auto` on both ends; re‑load the interface. |
| DDM temperature > 80 °C | Poor ventilation in the rack or faulty transceiver | Re‑seat the transceiver, improve airflow, or replace the module. |

---

## 6. Security Hardening & Production Best Practices

### 6.1 Physical Security
| Control | Implementation |
|---------|----------------|
| **Cable Management** | Use **cable trays** with locked covers; label each fiber with a QR‑code that maps to the CMDB. |
| **OTDR & Power‑Meter Storage** | Store in a **tamper‑evident case** inside the rack when not in use. |
| **Port Security** | Enable **802.1X** on the SFP+ ports (if the switch supports MACsec) to prevent rogue transceivers. |
| **Rack Access** | Deploy **biometric locks** and integrate with the **SIEM** for audit trails. |

### 6.2 Network‑Layer Hardening
1. **Management VLAN Isolation** – Place all switch management interfaces on a dedicated VLAN (10) with ACLs that only allow SSH/NETCONF from the **Test Bench** subnet (10.10.10.0/24).  
   ```text
   ip access-list extended MGMT-ACL
    permit tcp 10.10.10.0 0.0.0.255 any eq 22
    permit tcp 10.10.10.0 0.0.0.255 any eq 830   ! NETCONF
    deny   ip any any
   interface vlan10
    ip access-group MGMT-ACL in
   ```
2. **SSH Hardening** – Enforce **FIPS‑140‑2** compliant ciphers, disable password authentication, and use **public‑key** only.  
   ```text
   ip ssh version 2
   ip ssh authentication-retries 3
   ip ssh key-exchange group14
   ip ssh server algorithm encryption aes256-ctr
   ip ssh server algorithm mac hmac-sha2-256
   ```
3. **SNMPv3** – Replace the community‑string based SNMPv2c used in the lab with **SNMPv3** for production.  
   ```text
   snmp-server group PROD-V3 v3 priv
   snmp-server user prod-admin PROD-V3 auth sha <auth-pass> priv aes 256 <priv-pass>
   snmp-server view all iso included
   snmp-server community public view all RO
   ```
4. **Syslog & Telemetry** – Forward all switch logs to a **centralized ELK/Graylog** cluster over TLS. Enable **gNMI** or **NETCONF** for telemetry ingestion into the network‑automation pipeline.

### 6.3 Software & Firmware Management
| Component | Recommended Practice |
|-----------|----------------------|
| Switch OS | **Quarterly** firmware review; use **digital signatures** to verify image integrity before upgrade. |
| OTDR Firmware | Keep the OTDR’s embedded firmware up‑to‑date; store signed binaries in an **artifact repository** (e.g., Nexus). |
| Scripts | Store in a **GitOps** repository; enforce **branch protection** and **code review**. |
| Dependencies | Pin Python package versions in a `requirements.txt` and run `pip install -r requirements.txt --require-hashes`. |

### 6.4 Monitoring & Alerting
1. **DDM Trending** – Deploy a **Prometheus exporter** that polls the SNMP OIDs for Tx/Rx power and temperature every 5 minutes.  
   ```yaml
   - job_name: 'ddm_exporter'
     static_configs:
       - targets: ['10.10.10.1:161']
   ```
2. **Alert Rules** (Prometheus Alertmanager):
   ```yaml
   groups:
   - name: fiber_link_alerts
     rules:
     - alert: HighFiberLoss
       expr: ddm_rx_power < -5
       for: 5m
       labels:
         severity: critical
       annotations:
         summary: "Fiber link Rx power below threshold"
         description: "Rx power on {{ $labels.instance }} is {{ $value }} dBm"
   ```
3. **Log Correlation** – Correlate OTDR test timestamps with **Syslog** entries to detect any post‑deployment incidents.

### 6.5 Change Management & Documentation
| Process | Tooling |
|---------|---------|
| **Change Request (CR)** | ServiceNow or open‑source **Ritc**; attach the generated PDF report as an artifact. |
| **Configuration Backup** | Use **RANCID** or **Git‑based backup** (`git commit -am "Backup Core Switch config"`). |
| **Audit Trail** | Enable **AAA accounting** on the switches; forward logs to a **WORM** storage for compliance. |
| **Knowledge Base** | Store the **Mermaid diagram**, **address table**, and **lab scripts** in a **Confluence** page linked from the CMDB entry. |

### 6.6 Disaster Recovery (DR) Checklist
1. **Spare Fiber Patch Panel** – Keep a pre‑tested spare panel in the rack.  
2. **Hot‑Swap SFP+ Modules** – Maintain a stock of **identical** transceivers with matching DDM calibration data.  
3. **OTDR Backup Config** – Export the OTDR’s configuration (`otdrpy export-config > otdr_cfg_backup.json`).  
4. **Automated Re‑Test** – The `generate_report.py` script can be invoked by a **Jenkins** job that runs nightly; if the report shows loss > 3 dB, an automated ticket is opened.  

---

### Lab Clean‑Up (Optional)

```bash
# Remove test VLAN from switches
ssh admin@10.10.10.1 "configure terminal ; no interface vlan10 ; end ; write memory"
ssh admin@10.10.10.2 "configure ; delete interfaces vlan10 ; commit and-quit"

# Archive results
tar -czvf ~/fiber_lab/archive/fiber_lab_$(date +%F).tar.gz ~/fiber_lab/results/*.json ~/fiber_lab/results/*.pdf

# Securely erase temporary files
shred -u ~/fiber_lab/scripts/generate_report.py
```

---

## Conclusion

This lab provides a **complete, production‑grade workflow** for validating a single‑mode fiber optic link from the physical layer (OTDR, power‑meter) through to the logical Ethernet layer (interface configuration, traffic testing) and finally into **continuous monitoring** and **security hardening**. By leveraging **free, open‑source tools** and **infrastructure‑as‑code** practices, the methodology can be **automated**, **version‑controlled**, and **integrated** into any enterprise CI/CD pipeline.

Feel free to adapt the scripts, expand the monitoring stack, or replace the hardware with vendor‑specific equivalents while preserving the core principles outlined above. Happy testing!