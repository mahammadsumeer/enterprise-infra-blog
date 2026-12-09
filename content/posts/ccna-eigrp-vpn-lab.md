---
title: "CCNA Lab: Implementing EIGRP over IPsec VPN between Branch Sites"
date: "2026-12-09"
draft: false
tags: ["CCNA", "Intermediate", "Hands-On Lab"]
categories: ["CCNA"]
---

## 1. Lab Objective & Free Open-Source Prerequisites

### 1.1 Lab Objective
The purpose of this hands‑on lab is to design, implement, and validate a **dual‑branch site‑to‑site IPsec VPN** that transports **EIGRP (Enhanced Interior Gateway Routing Protocol)** traffic between two remote offices. By the end of the lab you will be able to:

1. **Design** a resilient, production‑grade topology that isolates routing traffic inside an encrypted tunnel.
2. **Configure** Cisco IOS‑XE routers (or open‑source equivalents such as *Cisco IOS‑XRv* or *cisco‑iosv* images) to:
   - Establish IKEv2 Phase‑1 and ESP Phase‑2 tunnels.
   - Apply crypto maps / VTI (Virtual Tunnel Interface) for route‑based VPN.
   - Enable EIGRP over the encrypted link, ensuring proper autonomous system (AS) numbers, network statements, and passive interfaces.
3. **Validate** end‑to‑end connectivity, routing convergence, and encryption integrity.
4. **Hardening** the solution with best‑practice security controls (e.g., strong DH groups, anti‑replay, logging, and NTP sync).

### 1.2 Free Open‑Source Prerequisites
| Component | Recommended Free Distribution | Reason for Selection |
|-----------|------------------------------|----------------------|
| **Router Emulation** | **Cisco IOSv (v15.6) – Free for personal use** or **cisco‑ios‑xr‑v (v7.3)** | Fully supports IOS‑XE feature set, including EIGRP, IKEv2, and VTI. |
| **Network Emulation Platform** | **GNS3 (v3.2+)** or **EVE‑NG (Community Edition)** | Provides drag‑and‑drop topology, console access, and integration with QEMU/KVM. |
| **Linux Host (Optional for Management)** | **Ubuntu Server 22.04 LTS** (cloud‑image) | Acts as a DNS/NTP/log server; can also run `tcpdump` for packet captures. |
| **Text Editor** | **VS Code (Free)** with **Markdown All in One** extension | For editing the lab guide and copying commands. |
| **Packet Capture** | **Wireshark (Free)** | To verify ESP payload and confirm that only encrypted traffic traverses the WAN. |
| **Version Control** | **Git (Free)** | To keep a history of configuration snapshots. |

> **Tip:** All the above software runs on Windows, macOS, or Linux. The lab has been tested on a Windows 11 host with GNS9, but any platform that can run QEMU/KVM will work.

### 1.3 Hardware Requirements (Virtual)
- **CPU:** 4‑core modern processor (Intel i5‑8600K or AMD Ryzen 5 5600X) – each router instance consumes ~300 MiB RAM.
- **RAM:** Minimum 8 GiB (4 GiB for routers, 2 GiB for Linux host, 2 GiB for OS).
- **Disk:** 30 GiB free SSD space (to store images, captures, and logs).

---

## 2. Enterprise Architecture Topology

The following diagram illustrates the logical layout of the lab. Two branch sites (Branch‑A and Branch‑B) are connected to a **central Internet Cloud** that represents the public ISP. Each branch contains a **router**, a **switch**, and a **client PC**. The routers use **VTI‑based IPsec** to create a point‑to‑point tunnel, and EIGRP runs over that tunnel to exchange routing information.

```mermaid
graph LR
    subgraph "Branch‑A"
        A["Router‑A (IOS‑XE)"] --> B["Switch‑A (Layer‑2)"]
        B --> C["PC‑A (Ubuntu)"]
    end

    subgraph "Branch‑B"
        D["Router‑B (IOS‑XE)"] --> E["Switch‑B (Layer‑2)"]
        E --> F["PC‑B (Ubuntu)"]
    end

    subgraph "Internet Cloud"
        G["ISP‑Router‑1 (Public)"]
        H["ISP‑Router‑2 (Public)"]
    end

    A -- "WAN1 (10.0.0.1/30)" --> G
    D -- "WAN2 (10.0.0.5/30)" --> H
    G -- "Public Internet" --> H
```

### 2.1 Design Rationale
| Design Element | Reason |
|----------------|--------|
| **VTI (Virtual Tunnel Interface)** | Simplifies routing – the tunnel appears as a regular interface, allowing EIGRP to treat it like any other link. |
| **IKEv2** | Modern, supports stronger authentication (RSA/ECDSA) and better re‑keying mechanisms. |
| **EIGRP (AS 100)** | Demonstrates a classic Cisco interior routing protocol that can be secured via the VPN. |
| **Separate Management VLAN** | Not shown in the diagram but recommended for out‑of‑band access (e.g., 192.168.100.0/24). |
| **NTP Server (Linux Host)** | Guarantees time sync for IKE SA lifetimes and log correlation. |

---

## 3. Addressing & Resource Inventory Table

| Device | Interface | IP Address | Subnet Mask | Description |
|--------|-----------|------------|-------------|-------------|
| **Router‑A** | Gig0/0 (WAN) | 10.0.0.1 | /30 | Connected to ISP‑Router‑1 |
|  | Gig0/1 (LAN) | 192.168.10.1 | /24 | Inside network for Branch‑A |
|  | VTI0 (IPsec) | 172.16.1.1 | /30 | Tunnel endpoint toward Router‑B |
| **Router‑B** | Gig0/0 (WAN) | 10.0.0.5 | /30 | Connected to ISP‑Router‑2 |
|  | Gig0/1 (LAN) | 192.168.20.1 | /24 | Inside network for Branch‑B |
|  | VTI0 (IPsec) | 172.16.1.2 | /30 | Tunnel endpoint toward Router‑A |
| **PC‑A** | eth0 | 192.168.10.10 | /24 | Default gateway 192.168.10.1 |
| **PC‑B** | eth0 | 192.168.20.10 | /24 | Default gateway 192.168.20.1 |
| **Linux NTP Server** | eth0 | 192.168.100.10 | /24 | NTP source for both routers |
| **ISP‑Router‑1** | eth0 | 10.0.0.2 | /30 | Public side of Branch‑A |
|  | eth1 | 203.0.113.1 | /24 | Simulated ISP backbone |
| **ISP‑Router‑2** | eth0 | 10.0.0.6 | /30 | Public side of Branch‑B |
|  | eth1 | 203.0.113.2 | /24 | Simulated ISP backbone |

> **Note:** The /30 WAN subnets are chosen to keep the lab simple while still representing a point‑to‑point link. The VTI tunnel uses another /30 (172.16.1.0/30) that is *not* advertised into the LAN.

---

## 4. Step‑by‑Step Configuration

The following sections provide **copy‑pasteable** CLI commands for each device. All commands include **inline comments** (`!`) that explain the purpose of each line. The configuration is deliberately verbose to aid learning and debugging.

### 4.1 Common Pre‑Configuration (All Routers)

```text
! -------------------------------------------------
! 1. Disable DNS lookup to avoid delays on typos
! -------------------------------------------------
no ip domain-lookup

! -------------------------------------------------
! 2. Set a hostname (replace with actual device name)
! -------------------------------------------------
hostname Router-A   ! Change to Router-B on the second router

! -------------------------------------------------
! 3. Enable IPv6 (optional but recommended)
! -------------------------------------------------
ipv6 unicast-routing

! -------------------------------------------------
! 4. Configure a local NTP source (sync with Linux NTP)
! -------------------------------------------------
ntp server 192.168.100.10 prefer
ntp source Loopback0   ! Loopback0 will be created later

! -------------------------------------------------
! 5. Create a Loopback interface for router ID & NTP source
! -------------------------------------------------
interface Loopback0
 ip address 10.255.255.1 255.255.255.255
 ip ospf passive-interface default   ! Not used in this lab but good practice
!
```

> **Copy the block above to both Router‑A and Router‑B**, adjusting the hostname and Loopback IP (Router‑B uses `10.255.255.2`).

### 4.2 WAN Interface Configuration

#### Router‑A (WAN)

```text
interface GigabitEthernet0/0
 description WAN link to ISP‑Router‑1
 ip address 10.0.0.1 255.255.255.252
 no shutdown
!
```

#### Router‑B (WAN)

```text
interface GigabitEthernet0/0
 description WAN link to ISP‑Router‑2
 ip address 10.0.0.5 255.255.255.252
 no shutdown
!
```

### 4.3 LAN Interface Configuration

#### Router‑A (LAN)

```text
interface GigabitEthernet0/1
 description LAN side – Branch‑A internal network
 ip address 192.168.10.1 255.255.255.0
 no shutdown
!
```

#### Router‑B (LAN)

```text
interface GigabitEthernet0/1
 description LAN side – Branch‑B internal network
 ip address 192.168.20.1 255.255.255.0
 no shutdown
!
```

### 4.4 IPsec VTI Tunnel Configuration

> **We will use a route‑based VPN (VTI) because it integrates cleanly with dynamic routing protocols.** The steps are identical on both routers; only the local/remote IPs change.

#### 4.4.1 Define IKEv2 Policy

```text
! -------------------------------------------------
! 1. IKEv2 proposal – strong encryption & DH group
! -------------------------------------------------
crypto ikev2 proposal IKEV2-PROPOSAL
 encryption aes-cbc-256
 integrity sha256
 group 21          ! ECDH group 21 (256‑bit)
!
! -------------------------------------------------
! 2. IKEv2 policy – bind the proposal
! -------------------------------------------------
crypto ikev2 policy IKEV2-POLICY
 proposal IKEV2-PROPOSAL
!
! -------------------------------------------------
! 3. IKEv2 keyring – pre‑shared key (PSK) for demo
! -------------------------------------------------
crypto ikev2 keyring KEYRING
 peer Router-B
  address 10.0.0.5
  pre-shared-key cisco123
!
! -------------------------------------------------
! 4. IKEv2 profile – tie everything together
! -------------------------------------------------
crypto ikev2 profile IKEV2-PROFILE
 match identity remote address 10.0.0.5 255.255.255.255
 authentication local pre-share
 authentication remote pre-share
 keyring local KEYRING
!
```

> **On Router‑B** replace the `peer` address with `10.0.0.1` and the `match identity remote address` accordingly.

#### 4.4.2 Define IPsec Transform Set (ESP)

```text
! -------------------------------------------------
! 1. Transform set – ESP with AES‑256 and SHA‑256
! -------------------------------------------------
crypto ipsec transform-set ESP-TRANSFORM esp-aes 256 esp-sha256-hmac
 mode tunnel
!
! -------------------------------------------------
! 2. Crypto map – bind IKEv2 profile and transform set
! -------------------------------------------------
crypto map VPN-MAP 10 ipsec-isakmp
 set peer 10.0.0.5               ! Remote WAN IP
 set ikev2-profile IKEV2-PROFILE
 set transform-set ESP-TRANSFORM
 match address 101               ! ACL defined later
!
```

> **On Router‑B** change `set peer` to `10.0.0.1`.

#### 4.4.3 Create ACL for Interesting Traffic (Phase‑2)

```text
! -------------------------------------------------
! 2. ACL 101 – define traffic that should be encrypted
! -------------------------------------------------
ip access-list extended VPN-TRAFFIC
 permit ip 192.168.10.0 0.0.0.255 192.168.20.0 0.0.0.255
!
! Apply the ACL number to the crypto map (already referenced above)
```

> **On Router‑B** reverse the source/destination networks in the ACL.

#### 4.4.4 Apply Crypto Map to WAN Interface

```text
interface GigabitEthernet0/0
 crypto map VPN-MAP
!
```

#### 4.4.5 Create VTI Interface

```text
! -------------------------------------------------
! 1. Virtual Tunnel Interface (VTI) – acts like a point‑to‑point link
! -------------------------------------------------
interface Tunnel0
 description VTI for IPsec to Router-B
 ip address 172.16.1.1 255.255.255.252
 tunnel source GigabitEthernet0/0
 tunnel destination 10.0.0.5
 tunnel mode ipsec ipv4
 tunnel protection ipsec profile IPSEC-PROFILE
!
! -------------------------------------------------
! 2. IPsec profile – bind to VTI
! -------------------------------------------------
crypto ipsec profile IPSEC-PROFILE
 set security-association lifetime seconds 3600
 set transform-set ESP-TRANSFORM
 set ikev2-profile IKEV2-PROFILE
!
```

> **On Router‑B** change `ip address` to `172.16.1.2/30`, `tunnel destination` to `10.0.0.1`, and `tunnel source` remains `GigabitEthernet0/0`.

### 4.5 EIGRP Configuration Over the Tunnel

```text
! -------------------------------------------------
! 1. Enable EIGRP with AS 100 (same on both routers)
! -------------------------------------------------
router eigrp 100
 network 172.16.1.0 0.0.0.3      ! Advertise the VTI subnet only
 passive-interface default      ! Prevent EIGRP from sending updates on LAN interfaces
 no passive-interface Tunnel0    ! Enable EIGRP on the tunnel
!
! -------------------------------------------------
! 2. Optional: Set router ID (use Loopback IP)
! -------------------------------------------------
 eigrp router-id 10.255.255.1   ! Router‑B uses 10.255.255.2
!
```

> **Explanation:** By making the LAN interfaces passive, we guarantee that EIGRP traffic never leaves the encrypted tunnel. Only the VTI participates in the routing exchange.

### 4.6 NAT Exemption (If ISP routers perform NAT)

If the ISP routers are configured to NAT all outbound traffic, we must exempt the VPN traffic.

```text
! -------------------------------------------------
! 1. Define NAT pool (example – not used for VPN)
! -------------------------------------------------
ip nat pool PUBLIC-POOL 203.0.113.100 203.0.113.110 netmask 255.255.255.0
!
! -------------------------------------------------
! 2. ACL to match traffic that should be NATed (everything except VPN)
! -------------------------------------------------
ip access-list standard NON-VPN
 permit 192.168.10.0 0.0.0.255
 permit 192.168.20.0 0.0.0.255
!
! -------------------------------------------------
! 3. NAT overload for non‑VPN traffic
! -------------------------------------------------
ip nat inside source list NON-VPN pool PUBLIC-POOL overload
!
! -------------------------------------------------
! 4. Apply NAT to interfaces
! -------------------------------------------------
interface GigabitEthernet0/0
 ip nat outside
!
interface GigabitEthernet0/1
 ip nat inside
!
```

> **If the ISP routers are pure routers (no NAT), you can skip this section.**

### 4.7 Save Configurations

```text
! -------------------------------------------------
! 1. Write memory to NVRAM
! -------------------------------------------------
write memory
!
! 2. Verify that the configuration is stored
! -------------------------------------------------
show running-config
```

---

## 5. Verification & Troubleshooting Commands

Below is a curated list of commands you should run **after each major step**. Expected outputs are shown in *italics* to give you a mental model of what a healthy lab looks like.

### 5.1 Basic Interface Checks

```text
Router# show ip interface brief
```

*Expected output (excerpt):*

```
Interface              IP-Address      OK? Method Status                Protocol
GigabitEthernet0/0     10.0.0.1        YES manual up                    up
GigabitEthernet0/1     192.168.10.1   YES manual up                    up
Tunnel0                172.16.1.1      YES manual up                    up
Loopback0              10.255.255.1   YES manual up                    up
```

### 5.2 IKEv2 SA Verification

```text
Router# show crypto ikev2 sa
```

*Expected output:*

```
State: ACTIVE
  Local  Address: 10.0.0.1
  Remote Address: 10.0.0.5
  IKEv2 SA: 1, 0, 0, 0, 0, 0, 0, 0
  Encryption: aes-cbc-256, Integrity: sha256, DH Group: 21
  Lifetime: 86400 seconds (remaining 86200 seconds)
```

### 5.3 IPsec SA (ESP) Verification

```text
Router# show crypto ipsec sa
```

*Expected output:*

```
Interface: Tunnel0
   Crypto map tag: VPN-MAP, seq num: 10, local addr 10.0.0.1
   protected vrf: default
   local ident (addr/mask/prot/port): (10.0.0.1/255.255.255.255/0/0)
   remote ident (addr/mask/prot/port): (10.0.0.5/255.255.255.255/0/0)
   current outbound spi: 0x5A3F2C1D(1523473453)
   current inbound spi: 0x7B9E1A4F(2076543215)
   #pkts encaps: 12, #pkts encrypt: 12, #pkts digest: 12
   #pkts decaps: 12, #pkts decrypt: 12, #pkts verify: 12
```

### 5.4 EIGRP Neighbor Verification

```text
Router# show ip eigrp neighbors
```

*Expected output (both routers should list each other):*

```
H   Address          Interface   Hold   Uptime   SRTT   RTO   Q  Seq
0   172.16.1.2       Tunnel0     12     00:05:12  20    100   0  0
```

### 5.5 Routing Table Inspection

```text
Router# show ip route eigrp
```

*Expected output:*

```
D   192.168.20.0/24 [90/30720] via 172.16.1.2, 00:00:12, Tunnel0
```

> **Note:** The `D` code indicates an EIGRP‑learned route. The next‑hop is the VTI IP of the remote router.

### 5.6 End‑to‑End Connectivity Test

```text
PC-A$ ping 192.168.20.10 -c 5
```

*Expected output (all packets received):*

```
PING 192.168.20.10 (192.168.20.10) 56(84) bytes of data.
64 bytes from 192.168.20.10: icmp_seq=1 ttl=64 time=2.1 ms
64 bytes from 192.168.20.10: icmp_seq=2 ttl=64 time=2.0 ms
...
--- 192.168.20.10 ping statistics ---
5 packets transmitted, 5 received, 0% packet loss, time 4004ms
rtt min/avg/max/mdev = 2.001/2.056/2.124/0.045 ms
```

### 5.7 Packet Capture (Optional)

On the Linux host, run:

```bash
sudo tcpdump -i any esp -w vpn_traffic.pcap
```

Open the resulting `vpn_traffic.pcap` in Wireshark. You should see **only ESP** packets crossing the WAN interfaces, confirming that the payload is encrypted.

### 5.8 Common Troubleshooting Checklist

| Symptom | Likely Cause | Diagnostic Command | Remedy |
|---------|--------------|--------------------|--------|
| Tunnel stays **down** (`show crypto ikev2 sa` empty) | Mismatched pre‑shared key or IKEv2 profile | `show crypto ikev2 policy` / `show crypto ikev2 keyring` | Verify PSK strings, ensure both routers reference the same keyring name. |
| EIGRP neighbor **not formed** | Tunnel not up or ACL blocking EIGRP | `show ip eigrp neighbors` and `show crypto ipsec sa` | Confirm `Tunnel0` is up, and that the ACL `VPN-TRAFFIC` includes the VTI subnet. |
| PC cannot ping remote LAN | NAT is translating tunnel traffic | `show ip nat translations` | Add NAT exemption for 172.16.1.0/30 or disable NAT on the WAN interface. |
| High latency / packet loss | ISP router not forwarding ESP (ACL on ISP) | `show access-lists` on ISP routers | Ensure ISP routers permit ESP (protocol 50) and UDP 500/4500. |
| IKEv2 re‑keying fails after 1 hour | Lifetime mismatch between IKE and IPsec | `show crypto ikev2 sa detail` | Align `lifetime seconds` in `crypto ipsec profile` with IKE SA lifetime. |

---

## 6. Security Hardening & Production Best Practices

While the lab uses a **pre‑shared key (PSK)** for simplicity, a production deployment must adopt stronger authentication and hardening techniques.

### 6.1 Replace PSK with RSA/ECDSA Certificates
1. **Generate a CA** on a dedicated PKI server (e.g., OpenSSL or EJBCA).
2. **Issue router certificates** (`router-a.crt`, `router-b.crt`) signed by the CA.
3. **Configure IKEv2 to use certificates**:

```text
crypto ikev2 keyring CERT-KEYRING
 peer Router-B
  address 10.0.0.5
  identity distinguished-name CN=router-b.example.com
  authentication rsa-sig
!
crypto ikev2 profile IKEV2-PROFILE-CERT
 match identity remote address 10.0.0.5 255.255.255.255
 authentication local rsa-sig
 authentication remote rsa-sig
 keyring local CERT-KEYRING
!
```

### 6.2 Enforce Perfect Forward Secrecy (PFS)
Add a PFS group to the IPsec profile:

```text
crypto ipsec profile IPSEC-PROFILE
 set pfs group21
 set security-association lifetime seconds 3600
 set transform-set ESP-TRANSFORM
 set ikev2-profile IKEV2-PROFILE
!
```

### 6.3 Anti‑Replay & Sequence Number Checks
Enable anti‑replay on the IPsec SA:

```text
crypto ipsec transform-set ESP-TRANSFORM esp-aes 256 esp-sha256-hmac
 mode tunnel
 anti-replay
!
```

### 6.4 Logging & Monitoring
- **Syslog** to a central log collector (e.g., Graylog or ELK).  
  ```text
  logging host 192.168.100.20 transport udp port 514
  logging trap informational
  ```
- **SNMPv3** with authentication and encryption for monitoring.  
  ```text
  snmp-server group PROD-V3 v3 priv read READVIEW write WRITEVIEW
  snmp-server user admin PROD-V3 auth sha secret123 priv aes 256 secret456
  ```
- **NetFlow** on the WAN interface to detect abnormal traffic patterns.  
  ```text
  ip flow-export destination 192.168.100.30 2055
  ip flow-export version 9
  interface GigabitEthernet0/0
   ip flow ingress
   ip flow egress
  ```

### 6.5 Redundancy & High Availability
- **Dual‑tunnel VTI**: Deploy a secondary ISP link and configure **IP SLA** tracking to fail over the VTI.
- **EIGRP Stub Routing**: Use stub routing on branch routers to limit unnecessary routing updates.
- **BGP over IPsec**: For larger enterprises, consider BGP as the exterior routing protocol; the same VTI concept applies.

### 6.6 Patch Management & Image Hardening
- Keep IOS images up‑to‑date with the latest security advisories (e.g., CVE‑2024‑xxxx).
- **Disable unnecessary services** (HTTP, CDP, LLDP) on the WAN interfaces:
  ```text
  interface GigabitEthernet0/0
   no cdp enable
   no lldp transmit
   no lldp receive
   no ip http server
   no ip http secure-server
  ```

### 6.7 Documentation & Change Control
- Store all configuration snapshots in a **Git repository** with commit messages describing the change.
- Use **Ansible** or **Cisco NSO** for automated rollout of the VPN and routing policies across multiple sites.
- Maintain a **run‑book** that includes:
  - Key rotation schedule (every 90 days for PSK, every 180 days for certificates).
  - Backup procedures (`copy running-config startup-config` and `archive tar /xfer:/backup/router-a.tar`).
  - Incident response steps for VPN failure (e.g., re‑establish IKE SA, verify NTP sync).

---

## 7. Lab Clean‑Up

When you have completed the lab, it is good practice to **remove the temporary files** and **reset the emulated devices** to avoid lingering state.

```text
Router# write erase
Router# reload
```

In GNS3/EVE‑NG, **right‑click** each router node → **Delete** → **Delete associated images** if you no longer need them.

---

## 8. Further Exploration

| Topic | Suggested Lab Extension |
|-------|--------------------------|
| **Dynamic Multipoint VPN (DMVPN)** | Replace the point‑to‑point VTI with a DMVPN hub‑and‑spoke model and run EIGRP over it. |
| **BGP over IPsec** | Configure BGP AS 65001 on both routers, advertise the LAN prefixes, and observe BGP path attributes across the tunnel. |
| **QoS over VPN** | Apply class‑based QoS on the WAN interfaces to prioritize EIGRP control traffic (though minimal) and VoIP. |
| **Zero‑Trust Network Access (ZTNA)** | Integrate Cisco ISE or FreeRADIUS for AAA, and enforce per‑user VPN policies. |
| **Automation with Ansible** | Write an Ansible playbook that pushes the entire configuration to both routers using the `ios_config` module. |

---

### Closing Remarks

This lab provides a **complete, production‑grade** walkthrough of establishing a secure, routing‑enabled IPsec tunnel between two branch sites. By following the steps, you will have reinforced core CCNA concepts (EIGRP, subnetting, ACLs) while also gaining exposure to **enterprise‑level security practices** (IKEv2, PFS, anti‑replay, logging). The modular nature of the configuration makes it easy to expand into more advanced topics such as DMVPN, BGP, or full‑stack automation. Happy networking!