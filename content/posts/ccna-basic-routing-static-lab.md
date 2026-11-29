---
title: "CCNA Lab: Configuring Static Routing and Basic IPv4 on Cisco IOS"
date: "2026-11-29"
draft: false
tags: ["CCNA", "Beginner", "Hands-On Lab"]
categories: ["CCNA"]
---

## 1. Lab Objective & Free Open-Source Prerequisites

### 1.1 Lab Objective
The purpose of this hands‑on lab is to give a **beginner‑to‑intermediate** CCNA candidate a **production‑grade** experience with:

1. **Designing** a small enterprise IPv4 network that spans three LAN segments.
2. **Configuring** static routes on Cisco IOS routers to interconnect those LANs.
3. **Verifying** end‑to‑end connectivity using common Cisco IOS utilities (`ping`, `traceroute`, `show ip route`, etc.).
4. **Applying** baseline security hardening (login banners, SSH, console/VTY access control, and IPv4 ACLs) that you would see in a real‑world deployment.
5. **Documenting** the entire workflow in a reproducible, version‑controlled format (Markdown + Mermaid) that can be dropped into a Hugo static‑site repository for training portals or internal knowledge bases.

By the end of the lab you will have a **fully functional, statically routed IPv4 fabric** that can be extended with OSPF, EIGRP, or BGP in later labs.

### 1.2 Free Open‑Source Prerequisites
| # | Tool / Platform | Description | Installation Link |
|---|-----------------|-------------|-------------------|
| 1 | **GNS3** (Graphical Network Simulator) | Provides a GUI to drag‑and‑drop Cisco IOSv/IOU images, virtual PCs, and switches. | https://www.gns3.com/software/download |
| 2 | **Cisco IOSv (v15.9) Image** | Free for personal learning; runs on GNS3 as a virtual router. | https://developer.cisco.com/site/iosv/ |
| 3 | **VPCS (Virtual PC Simulator)** | Lightweight host emulator that ships with GNS3; used for end‑host traffic generation. | https://github.com/GNS3/vpcs |
| 4 | **PuTTY** (or any SSH client) | Connects to the router consoles via telnet/SSH. | https://www.putty.org/ |
| 5 | **Visual Studio Code + Markdown Preview** (optional) | For editing the lab document and previewing the rendered Markdown. | https://code.visualstudio.com/ |
| 6 | **Git** | Version‑control the lab files (optional but recommended). | https://git-scm.com/downloads |

> **Note:** All of the above are **free** for personal, non‑commercial use. No paid licenses are required to complete this lab.

### 1.3 System Requirements
- **CPU:** 4‑core modern processor (Intel i5/i7 or AMD equivalent).  
- **RAM:** Minimum 8 GB (12 GB recommended for smooth GNS3 operation).  
- **Disk:** At least 20 GB free space for GNS3 project files and IOS images.  
- **OS:** Windows 10/11, macOS 12+, or any recent Linux distribution (Ubuntu 22.04 LTS is a common choice).

---

## 2. Enterprise Architecture Topology

The topology below models a **three‑site branch office** connected via two routers. Each site hosts a single LAN segment with a Windows or Linux client. All devices run **Cisco IOSv** (router) and **VPCS** (host). The design deliberately avoids dynamic routing protocols to focus on static routing fundamentals.

```mermaid
graph LR
    R1["Router R1 (IOSv)"] -->|Serial0/0| R2["Router R2 (IOSv)"]
    R1 -->|Gig0/0| SW1["Switch S1 (Ethernet)"]
    R2 -->|Gig0/0| SW2["Switch S2 (Ethernet)"]
    SW1 --> PC1["PC1 (VPCS)"]
    SW2 --> PC2["PC2 (VPCS)"]
    SW2 --> PC3["PC3 (VPCS)"]
    classDef router fill:#ffcc00,stroke:#333,stroke-width:2px;
    classDef switch fill:#cce5ff,stroke:#333,stroke-width:2px;
    classDef pc fill:#e2ffe2,stroke:#333,stroke-width:2px;
    class R1,R2 router;
    class SW1,SW2 switch;
    class PC1,PC2,PC3 pc;
```

### 2.1 Topology Description
| Device | Role | Interface(s) | IP Address (IPv4) | Notes |
|--------|------|--------------|-------------------|-------|
| **R1** | Edge router for Site A | `Gig0/0` → SW1, `Serial0/0` → R2 | `10.0.1.1/24` (LAN), `10.0.254.1/30` (WAN) | Acts as default gateway for PC1 |
| **R2** | Edge router for Site B & C | `Gig0/0` → SW2, `Serial0/0` → R1 | `10.0.2.1/24` (LAN B), `10.0.3.1/24` (LAN C), `10.0.254.2/30` (WAN) | Hosts two LANs (B & C) |
| **SW1** | Access layer switch for Site A | `Gig0/1` → PC1 | – | Simple layer‑2 device |
| **SW2** | Access layer switch for Site B/C | `Gig0/1` → PC2, `Gig0/2` → PC3 | – | Simple layer‑2 device |
| **PC1** | End‑host in Site A | `eth0` | `10.0.1.10/24` | Default GW `10.0.1.1` |
| **PC2** | End‑host in Site B | `eth0` | `10.0.2.10/24` | Default GW `10.0.2.1` |
| **PC3** | End‑host in Site C | `eth0` | `10.0.3.10/24` | Default GW `10.0.3.1` |

The **WAN link** between R1 and R2 uses a /30 point‑to‑point subnet (`10.0.254.0/30`). This is a classic design pattern for static routing labs because it minimizes address waste while still requiring a route entry for the remote LANs.

---

## 3. Addressing & Resource Inventory Table

| Resource | Quantity | Description | Example Configuration |
|----------|----------|-------------|-----------------------|
| **Routers** | 2 | Cisco IOSv virtual routers (v15.9) | `R1`, `R2` |
| **Switches** | 2 | Simple Ethernet switches (GNS3 built‑in) | `SW1`, `SW2` |
| **PCs (VPCS)** | 3 | Lightweight host emulators | `PC1`, `PC2`, `PC3` |
| **WAN Subnet** | 1 /30 | Point‑to‑point link between routers | `10.0.254.0/30` |
| **LAN Subnet A** | 1 /24 | Site A LAN | `10.0.1.0/24` |
| **LAN Subnet B** | 1 /24 | Site B LAN | `10.0.2.0/24` |
| **LAN Subnet C** | 1 /24 | Site C LAN | `10.0.3.0/24` |
| **Management VLAN** | Optional | For out‑of‑band SSH/HTTPS access (not covered in this lab) | – |
| **ACLs** | 2 | Basic inbound/outbound IPv4 ACLs for hardening | `ACL_IN`, `ACL_OUT` |
| **Banner Text** | 1 | Legal/usage banner displayed on login | – |
| **SSH Key Pair** | 1 | RSA 2048‑bit key for secure remote admin | – |

All IPv4 addresses are **private** per RFC 1918 and safe for lab use. No NAT is required because the network never leaves the simulated environment.

---

## 4. Step‑By‑Step Configuration

> **Tip:** Copy the entire block for each device into the GNS3 console (or use the *Paste Config* feature). Inline comments (`!`) are preserved for documentation.

### 4.1 Common Pre‑Configuration (Both Routers)

```text
! -------------------------------------------------
! 1. Set hostname, enable secret, and console logging
! -------------------------------------------------
hostname R1   ! Change to R2 on the second router
enable secret CCNA2026!
line console 0
  logging synchronous
  exec-timeout 5 0
  password cisco
login local
line vty 0 4
  transport input ssh
  login local
  exec-timeout 5 0
  password cisco
!
! -------------------------------------------------
! 2. Generate RSA keys for SSH (2048‑bit)
! -------------------------------------------------
crypto key generate rsa general-keys modulus 2048
ip ssh version 2
!
! -------------------------------------------------
! 3. Configure a banner (legal disclaimer)
! -------------------------------------------------
banner motd ^C
Unauthorized access is prohibited. All activity will be logged.
^C
!
! -------------------------------------------------
! 4. Disable IP source routing (security best practice)
! -------------------------------------------------
no ip source-route
!
! -------------------------------------------------
! 5. Enable IPv4 unicast routing (required for static routes)
! -------------------------------------------------
ip routing
!
```

> **Note:** The above block should be **identical** on both routers except for the `hostname` line. The `enable secret` and `login` passwords are intentionally simple for a lab; replace them with strong passphrases in production.

### 4.2 Router R1 Configuration

```text
! -------------------------------------------------
! R1 – Interface Configuration
! -------------------------------------------------
interface GigabitEthernet0/0
 description *** LAN A – Site A ***
 ip address 10.0.1.1 255.255.255.0
 no shutdown
!
interface Serial0/0
 description *** WAN link to R2 ***
 ip address 10.0.254.1 255.255.255.252
 no shutdown
!
! -------------------------------------------------
! R1 – Static Routes
! -------------------------------------------------
! Route to Site B LAN (via WAN)
ip route 10.0.2.0 255.255.255.0 10.0.254.2
! Route to Site C LAN (via WAN)
ip route 10.0.3.0 255.255.255.0 10.0.254.2
!
! -------------------------------------------------
! R1 – Security ACL (inbound on LAN)
! -------------------------------------------------
ip access-list standard ACL_IN
  permit 10.0.1.0 0.0.0.255   ! Allow only local subnet
  deny any
!
interface GigabitEthernet0/0
 ip access-group ACL_IN in
!
! -------------------------------------------------
! R1 – Save configuration
! -------------------------------------------------
end
write memory
```

### 4.3 Router R2 Configuration

```text
! -------------------------------------------------
! R2 – Interface Configuration
! -------------------------------------------------
interface GigabitEthernet0/0
 description *** LAN B & C – Site B/C ***
 no ip address          ! This is a trunk‑like interface; we'll use sub‑interfaces
!
interface GigabitEthernet0/0.10
 description *** VLAN 10 – Site B LAN ***
 encapsulation dot1Q 10
 ip address 10.0.2.1 255.255.255.0
!
interface GigabitEthernet0/0.20
 description *** VLAN 20 – Site C LAN ***
 encapsulation dot1Q 20
 ip address 10.0.3.1 255.255.255.0
!
interface Serial0/0
 description *** WAN link to R1 ***
 ip address 10.0.254.2 255.255.255.252
 no shutdown
!
! -------------------------------------------------
! R2 – Static Routes
! -------------------------------------------------
! Route to Site A LAN (via WAN)
ip route 10.0.1.0 255.255.255.0 10.0.254.1
!
! -------------------------------------------------
! R2 – Security ACL (inbound on WAN)
! -------------------------------------------------
ip access-list standard ACL_IN_WAN
  permit 10.0.254.0 0.0.0.3
  deny any
!
interface Serial0/0
 ip access-group ACL_IN_WAN in
!
! -------------------------------------------------
! R2 – Save configuration
! -------------------------------------------------
end
write memory
```

> **Explanation of Sub‑interfaces:**  
> - `Gig0/0` is a *trunk* carrying two VLANs (10 and 20) that represent the two LANs behind R2.  
> - In a real hardware environment you would configure a physical switch to tag VLANs; in GNS3 the router can act as a *router‑on‑a‑stick* for simplicity.

### 4.4 Switch Configuration (Optional – Layer‑2 Only)

The switches in this lab are **unmanaged** in GNS3, so no CLI configuration is required. If you wish to replace them with Cisco IOS switches for future labs, you can apply the following minimal config:

```text
! -------------------------------------------------
! Switch SW1 – Access Port for PC1
! -------------------------------------------------
interface FastEthernet0/1
 description *** Access port for PC1 ***
 switchport mode access
 switchport access vlan 10
 spanning-tree portfast
!
! -------------------------------------------------
! Switch SW2 – Access Ports for PC2 & PC3
! -------------------------------------------------
interface FastEthernet0/1
 description *** Access port for PC2 (VLAN 10) ***
 switchport mode access
 switchport access vlan 10
 spanning-tree portfast
!
interface FastEthernet0/2
 description *** Access port for PC3 (VLAN 20) ***
 switchport mode access
 switchport access vlan 20
 spanning-tree portfast
!
! -------------------------------------------------
! VLAN creation (if using a managed switch)
! -------------------------------------------------
vlan 10
 name SiteB
!
vlan 20
 name SiteC
!
end
write memory
```

### 4.5 VPCS Host Configuration

Open three VPCS windows (one per host) and paste the following lines. The `set pc` command is specific to VPCS.

#### PC1 (Site A)

```text
set pc 1
ip 10.0.1.10 255.255.255.0 10.0.1.1
```

#### PC2 (Site B)

```text
set pc 2
ip 10.0.2.10 255.255.255.0 10.0.2.1
```

#### PC3 (Site C)

```text
set pc 3
ip 10.0.3.10 255.255.255.0 10.0.3.1
```

> **Tip:** After configuring the IP address, you can verify the host’s configuration with `show ip`.  

---

## 5. Verification & Troubleshooting Commands

Below is a **menu‑driven checklist** you can run from any device. Expected outputs are shown in *italics* to make it clear what you should see.

### 5.1 Verify Interface Status

```text
R1# show ip interface brief
```

*Expected output (excerpt):*

```
Interface              IP-Address      OK? Method Status                Protocol
GigabitEthernet0/0     10.0.1.1        YES manual up                    up
Serial0/0              10.0.254.1      YES manual up                    up
```

```text
R2# show ip interface brief
```

*Expected output (excerpt):*

```
Interface              IP-Address      OK? Method Status                Protocol
GigabitEthernet0/0.10  10.0.2.1        YES manual up                    up
GigabitEthernet0/0.20  10.0.3.1        YES manual up                    up
Serial0/0              10.0.254.2      YES manual up                    up
```

If any interface shows **`down`**, check the following:

- Cable connections in GNS3 (drag‑and‑drop a link, ensure it’s attached to the correct ports).
- `no shutdown` command on the interface.
- Correct subnet mask on both ends of the link.

### 5.2 Verify Static Routing Table

```text
R1# show ip route static
```

*Expected output:*

```
S    10.0.2.0/24 [1/0] via 10.0.254.2, Serial0/0
S    10.0.3.0/24 [1/0] via 10.0.254.2, Serial0/0
```

```text
R2# show ip route static
```

*Expected output:*

```
S    10.0.1.0/24 [1/0] via 10.0.254.1, Serial0/0
```

### 5.3 End‑to‑End Ping Tests

#### From PC1 to PC2 (Site A → Site B)

```text
PC1> ping 10.0.2.10
```

*Expected output:*

```
Pinging 10.0.2.10 with 32 bytes of data:
Reply from 10.0.2.10: bytes=32 time<1ms TTL=255
Reply from 10.0.2.10: bytes=32 time<1ms TTL=255
...
Success rate is 100 percent (4/4)
```

#### From PC3 to PC1 (Site C → Site A)

```text
PC3> ping 10.0.1.10
```

*Expected output:*

```
Pinging 10.0.1.10 with 32 bytes of data:
Reply from 10.0.1.10: bytes=32 time<1ms TTL=255
...
Success rate is 100 percent (4/4)
```

If a ping fails:

1. **Check the ACL** on the inbound interface (`show access-lists`).  
2. **Confirm the static route** exists on the router that should forward the packet.  
3. **Run a traceroute** to see where the packet stops.

### 5.4 Traceroute Example

```text
PC2> traceroute 10.0.3.10
```

*Expected output:*

```
Tracing route to 10.0.3.10 over a maximum of 30 hops:
  1  10.0.254.2  <1 ms
  2  10.0.3.1   <1 ms
  3  10.0.3.10  <1 ms
Trace complete.
```

If the traceroute stops at hop 1 (`10.0.254.2`) and never reaches the destination, verify:

- The **WAN interface** on R2 (`Serial0/0`) is up.
- The **static route** on R2 for `10.0.3.0/24` is present (it is directly connected, but the router must have the sub‑interface up).

### 5.5 ACL Verification

```text
R1# show access-lists ACL_IN
```

*Expected output:*

```
Standard IP access list ACL_IN
    10 permit 10.0.1.0 0.0.0.255
    20 deny any
```

If you see `permit any` or the ACL is missing, traffic may be unintentionally allowed or blocked.

### 5.6 Common Troubleshooting Checklist

| Symptom | Likely Cause | Quick Fix |
|---------|--------------|-----------|
| **Ping fails, TTL expires** | Routing loop (duplicate static route) | Remove duplicate `ip route` entries; ensure only one path per destination |
| **Interface shows `down`** | Physical link not connected in GNS3 | Drag a new link, re‑assign ports |
| **SSH connection refused** | RSA key not generated or `transport input ssh` missing | Run `crypto key generate rsa` and `line vty` config |
| **ACL blocks legitimate traffic** | `deny any` placed before `permit` | Re‑order ACL statements (permit first, deny last) |
| **PC cannot reach default gateway** | Wrong subnet mask or default gateway IP | Verify `ip` command on VPCS matches the router’s LAN IP |

---

## 6. Security Hardening & Production Best Practices

Even though this lab runs in a sandbox, applying **real‑world hardening** early builds muscle memory for production deployments.

### 6.1 Management Plane Security

| Feature | Why It Matters | Production‑Ready Implementation |
|---------|----------------|----------------------------------|
| **SSH Only (no Telnet)** | Telnet transmits credentials in clear text. | `transport input ssh` on all VTY lines; disable `telnet`. |
| **Strong Enable Secret** | Prevents privilege‑level escalation. | Use a passphrase >12 characters, mixed case, numbers, symbols. |
| **Login Banners** | Legal compliance (e.g., GDPR, corporate policy). | `banner motd` with organization‑specific language. |
| **AAA Local Authentication** | Centralizes user management; can be extended to RADIUS/TACACS+. | `aaa new-model`, `username admin secret <strong>`; later integrate with external AAA. |
| **Idle Timeout** | Reduces risk of unattended sessions. | `exec-timeout 5 0` (5 minutes) on console and VTY lines. |
| **Logging to Syslog Server** | Provides audit trail for forensic analysis. | `logging host <syslog‑IP>`; `logging buffered 10000`. |

#### Example AAA Configuration (Optional)

```text
aaa new-model
username netadmin secret NetAdmin#2026
aaa authentication login default local
aaa authorization exec default local
```

### 6.2 Data Plane Hardening

| Hardening Step | Command | Rationale |
|----------------|---------|-----------|
| **Disable IP Source Routing** | `no ip source-route` | Prevents attackers from specifying arbitrary source routes. |
| **Enable Unicast Reverse Path Forwarding (uRPF)** | `ip verify unicast source reachable-via any` on inbound interfaces | Mitigates IP spoofing. |
| **Control Plane Policing (CoPP)** | `policy-map CoPP` + `class class-default` + `police 1000000` | Limits the rate of control‑plane traffic (e.g., ICMP, BGP). |
| **IPv4 ACLs on WAN** | `ip access-group ACL_IN_WAN in` | Only allow expected subnets on the WAN link. |
| **Loopback Interface for Management** | `interface Loopback0` with a /32 address | Provides a stable IP for out‑of‑band management and routing protocols. |
| **NTP Synchronization** | `ntp server 192.0.2.1` | Ensures consistent timestamps for logs. |

### 6.3 Configuration Management

1. **Version Control** – Store the entire lab configuration (`*.cfg` files) in a Git repository. Commit after each major change (`git commit -m "Add static routes"`).  
2. **Change Auditing** – Use `show running-config` vs. `show startup-config` diff tools (`diff -u startup.cfg running.cfg`).  
3. **Backup** – Periodically copy the `startup-config` to an external server (`copy startup-config tftp://<server>/R1.cfg`).  

### 6.4 Documentation & Knowledge Transfer

- **Markdown + Mermaid** (as used in this lab) provides a **human‑readable** and **machine‑parseable** artifact that can be rendered on internal wikis (e.g., Hugo, MkDocs).  
- **Inline comments** (`!`) inside the IOS configuration act as self‑documenting code, reducing reliance on external notes.  
- **Diagram versioning** – Keep the Mermaid diagram under source control; any topology change is instantly reflected in the rendered site.

### 6.5 Scaling Considerations

When moving from a **static‑routing lab** to a **dynamic‑routing production environment**, keep the following in mind:

| Aspect | Static Routing | Dynamic Routing (e.g., OSPF) |
|--------|----------------|------------------------------|
| **Scalability** | Manual entry per destination; becomes unmanageable > 10 networks. | Automatic route advertisement; scales to thousands of prefixes. |
| **Convergence** | Immediate after configuration change; no protocol overhead. | Slight delay while LSAs propagate, but provides fast reconvergence after failures. |
| **Policy Control** | Simple; each route can have a unique metric. | More granular (route‑maps, policy‑based routing). |
| **Redundancy** | Requires manual backup routes (`ip route <dest> <mask> <next-hop> <administrative-distance>`). | Built‑in fast‑reroute mechanisms (e.g., OSPF fast‑hellos). |
| **Operational Overhead** | High for large networks. | Lower after initial design; OSPF/ EIGRP handle changes automatically. |

**Future Lab Path:** After mastering static routing, replace the static routes with OSPF area 0 on both routers, verify the same connectivity, and compare the `show ip ospf neighbor` output with the static‑routing `show ip route` table.

---

### 7. Lab Clean‑Up Checklist

1. **Save Configurations** – `write memory` on both routers.  
2. **Export Configs** – `copy running-config tftp://<your‑host>/R1.cfg` and similarly for R2.  
3. **Close GNS3 Project** – Save the project file (`.gns3`) for future reuse.  
4. **Commit to Git** – Add the Markdown file, Mermaid diagram, and exported configs.  
5. **Document Issues** – If any step deviated from the expected output, note it in the repository’s `README.md` for future troubleshooting.

---

## 8. Conclusion

This lab walks you through **end‑to‑end static routing** on Cisco IOS, from **topology design** (with a Mermaid diagram) to **security hardening** and **operational best practices**. By following the steps, you will have:

- A **fully functional, statically routed IPv4 network** spanning three LANs.
- Mastered **copy‑pasteable IOS commands** with inline documentation.
- Gained experience with **verification tools** (`ping`, `traceroute`, `show ip route`, `show access-lists`).
- Applied **production‑grade security controls** (SSH, ACLs, banners, AAA).
- Produced a **self‑contained Markdown lab** ready for publishing on a Hugo site or internal wiki.

Feel free to extend this lab by:

- Adding a **third router** to simulate a hub‑and‑spoke WAN.  
- Replacing static routes with **OSPF** or **EIGRP** to explore dynamic routing.  
- Implementing **IPv6** alongside IPv4 for dual‑stack practice.  

Happy networking!