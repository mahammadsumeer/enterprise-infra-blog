---
title: "CCNA Expert Lab: BGP Route Filtering, Communities, and Secure BGP Sessions"
date: "2026-11-30"
draft: false
tags: ["CCNA", "Expert", "Hands-On Lab"]
categories: ["CCNA"]
---

## 1. Lab Objective & Free Open-Source Prerequisites

**Goal**  
The purpose of this lab is to give a senior‑level CCNA candidate hands‑on experience with:

1. **BGP route filtering** using prefix‑lists, route‑maps, and AS‑PATH access‑lists.  
2. **BGP community manipulation** – standard, extended, and large communities – to influence inbound/outbound routing decisions.  
3. **Secure BGP sessions** – MD5 authentication, TTL security (GTSM), and TCP MD5 signatures – to protect against session hijacking and route injection.  

By the end of the lab you will have a fully functional, production‑grade BGP environment that mirrors a typical multi‑site enterprise backbone, complete with documented configuration, verification, and hardening steps.

**Why open‑source?**  
All required tooling is freely available:

| Tool | Description | License |
|------|-------------|---------|
| **GNS3** | Graphical network emulator that runs Cisco IOS‑XE images, Juniper JunOS, and Linux containers. | GPL‑2 |
| **Cisco IOS‑XE v15.9 (Free Evaluation)** | Full‑featured router OS for lab use. | Cisco End‑User License Agreement (EULA) – free for lab. |
| **VyOS 1.4** | Open‑source router OS (BGP, OSPF, IPsec). | GPL‑3 |
| **Docker** | Container runtime for lightweight Linux routers (FRRouting). | Apache‑2.0 |
| **Wireshark** | Packet capture for troubleshooting BGP messages. | GPL‑2 |
| **OpenSSH** | Secure remote access to the routers. | BSD‑style |

> **Tip:** If you do not have a Cisco IOS‑XE image, you can substitute VyOS or FRR containers for the edge routers – the BGP concepts remain identical.

---

## 2. Enterprise Architecture Topology

The following diagram illustrates a three‑site enterprise backbone with two edge routers (PE‑1, PE‑2) connecting to a central route‑reflector (RR) and an external ISP (ISP‑A). All devices run BGP 4, and the lab focuses on **iBGP** (RR) and **eBGP** (ISP‑A).  

```mermaid
graph LR
    ISP["ISP‑A (AS 65001)"]
    RR["Route‑Reflector (RR) (AS 65000)"]
    PE1["PE‑1 (Edge Router) (AS 65000)"]
    PE2["PE‑2 (Edge Router) (AS 65000)"]
    DC["Data‑Center Switch (L2)"]
    LAN1["Branch LAN‑1 (10.1.0.0/16)"]
    LAN2["Branch LAN‑2 (10.2.0.0/16)"]
    LAN3["Data‑Center LAN (10.3.0.0/16)"]

    ISP -->|eBGP| PE1
    ISP -->|eBGP| PE2
    PE1 -->|iBGP| RR
    PE2 -->|iBGP| RR
    RR -->|iBGP| PE1
    RR -->|iBGP| PE2
    PE1 -->|L2| DC
    PE2 -->|L2| DC
    DC --> LAN1
    DC --> LAN2
    DC --> LAN3
```

**Key design points**

| Element | Purpose |
|---------|---------|
| **ISP‑A** | Simulates an upstream provider that advertises two aggregate prefixes (203.0.113.0/24 and 198.51.100.0/24). |
| **PE‑1 / PE‑2** | Edge routers that perform route filtering, community tagging, and MD5 authentication toward the ISP. |
| **RR** | Central route‑reflector that eliminates the need for a full mesh iBGP. All internal routes are reflected through it. |
| **DC Switch** | Pure L2 device – not part of BGP – used to attach LAN subnets for traffic generation. |
| **LAN subnets** | Represent internal services that will be advertised into BGP with specific communities. |

---

## 3. Addressing & Resource Inventory Table

| Device | Hostname | Management IP (Mgmt) | Loopback0 (BGP ID) | Physical Interfaces | BGP AS |
|--------|----------|----------------------|--------------------|----------------------|--------|
| **ISP‑A** | ISP‑A | 192.168.100.1/24 | 203.0.113.1/32 | Gi0/0 → PE‑1 (203.0.113.2/30) <br> Gi0/1 → PE‑2 (203.0.113.6/30) | 65001 |
| **PE‑1** | PE1 | 192.168.101.1/24 | 10.0.0.1/32 | Gi0/0 → ISP‑A (203.0.113.1/30) <br> Gi0/1 → RR (10.0.0.2/30) <br> Gi0/2 → DC (10.3.0.1/24) | 65000 |
| **PE‑2** | PE2 | 192.168.102.1/24 | 10.0.0.3/32 | Gi0/0 → ISP‑A (203.0.113.5/30) <br> Gi0/1 → RR (10.0.0.2/30) <br> Gi0/2 → DC (10.3.0.2/24) | 65000 |
| **RR** | RR | 192.168.103.1/24 | 10.0.0.2/32 | Gi0/0 → PE‑1 (10.0.0.1/30) <br> Gi0/1 → PE‑2 (10.0.0.3/30) | 65000 |
| **DC Switch** | N/A | N/A | N/A | Trunk to PE‑1, PE‑2, and three LAN hosts | N/A |
| **LAN‑1 Host** | PC1 | 10.1.1.10/24 (gw 10.1.0.1) | N/A | N/A | N/A |
| **LAN‑2 Host** | PC2 | 10.2.2.10/24 (gw 10.2.0.1) | N/A | N/A | N/A |
| **LAN‑3 Host** | PC3 | 10.3.3.10/24 (gw 10.3.0.1) | N/A | N/A | N/A |

**Subnet breakdown**

| Subnet | CIDR | Description |
|--------|------|-------------|
| Management | 192.168.100.0/24 – 192.168.103.0/24 | Out‑of‑band SSH/Telnet access. |
| ISP‑A ↔ PE links | 203.0.113.0/30, 203.0.113.4/30 | Point‑to‑point eBGP links. |
| iBGP backbone | 10.0.0.0/30 | Full‑mesh between PE‑1, PE‑2, and RR. |
| Data‑Center LAN | 10.3.0.0/24 | Core services (DNS, NTP). |
| Branch LAN‑1 | 10.1.0.0/16 | Example corporate subnet. |
| Branch LAN‑2 | 10.2.0.0/16 | Example corporate subnet. |

---

## 4. Step‑By‑Step Configuration

> **All commands are copy‑paste ready.**  
> Inline comments start with `!` (Cisco) or `#` (VyOS).  
> Replace any placeholder passwords (`cisco123`) with a strong secret before production.

### 4.1. Common Baseline (All Devices)

```bash
# Set hostnames, enable secret, and basic services
conf t
 hostname <HOSTNAME>
 enable secret 5 $1$abcd$EfGhIjKlMnOpQrStUvWxY/
 service password-encryption
 line vty 0 4
  login local
  transport input ssh
  exec-timeout 10 0
 exit
 ip domain-name lab.example.com
 crypto key generate rsa general-keys modulus 2048
 ip ssh version 2
!
# Configure NTP (optional but recommended)
ntp server 192.168.103.1 prefer
!
# Disable unnecessary services
no ip http server
no ip http secure-server
!
# Save baseline
end
write memory
```

> **Note:** The above block should be applied to **PE‑1**, **PE‑2**, **RR**, and **ISP‑A** (adjust `<HOSTNAME>` accordingly).

### 4.2. ISP‑A – External BGP Advertisement

```bash
conf t
 hostname ISP-A
!
! Loopback for BGP router‑id
interface Loopback0
 ip address 203.0.113.1 255.255.255.255
!
! eBGP neighbor definitions (PE‑1 & PE‑2)
router bgp 65001
 bgp router-id 203.0.113.1
 neighbor 203.0.113.2 remote-as 65000
 neighbor 203.0.113.6 remote-as 65000
!
! Advertise two aggregates to the enterprise
network 203.0.113.0 mask 255.255.255.0
network 198.51.100.0 mask 255.255.255.0
!
! Optional: Apply outbound community to indicate “provider‑origin”
!
exit
!
! Secure the eBGP sessions with MD5
interface GigabitEthernet0/0
 ip address 203.0.113.1 255.255.255.252
 ip bgp password cisco123
!
interface GigabitEthernet0/1
 ip address 203.0.113.5 255.255.255.252
 ip bgp password cisco123
!
end
write memory
```

### 4.3. PE‑1 – Edge Router (BGP Filtering, Communities, Security)

```bash
conf t
 hostname PE1
!
! Loopback for BGP router‑id
interface Loopback0
 ip address 10.0.0.1 255.255.255.255
!
! Physical interfaces
interface GigabitEthernet0/0
 description "Link to ISP-A"
 ip address 203.0.113.2 255.255.255.252
 ip bgp password cisco123
!
interface GigabitEthernet0/1
 description "iBGP to RR"
 ip address 10.0.0.1 255.255.255.252
!
interface GigabitEthernet0/2
 description "DC Trunk"
 ip address 10.3.0.1 255.255.255.0
!
! -------------------------------------------------
! 1) Prefix‑list to accept only provider aggregates
! -------------------------------------------------
ip prefix-list ISP_IN permit 203.0.113.0/24 le 32
ip prefix-list ISP_IN permit 198.51.100.0/24 le 32
!
! -------------------------------------------------
! 2) AS‑PATH access‑list to block any AS‑PATH containing 65099 (simulated hijack)
! -------------------------------------------------
ip as-path access-list 10 deny _65099_
ip as-path access-list 10 permit .*
!
! -------------------------------------------------
! 3) Route‑map for inbound eBGP (filter + community set)
! -------------------------------------------------
route-map ISP_INBOUND permit 10
 match ip address prefix-list ISP_IN
 match as-path 10
 set community 65000:100 additive
!
route-map ISP_INBOUND deny 20
!
! -------------------------------------------------
! 4) BGP process
! -------------------------------------------------
router bgp 65000
 bgp router-id 10.0.0.1
 neighbor 203.0.113.1 remote-as 65001
 neighbor 203.0.113.1 description "ISP‑A"
 neighbor 203.0.113.1 password cisco123
 neighbor 203.0.113.1 route-map ISP_INBOUND in
!
! iBGP neighbor (RR)
neighbor 10.0.0.2 remote-as 65000
 neighbor 10.0.0.2 description "Route‑Reflector"
 neighbor 10.0.0.2 route-reflector-client
!
! Advertise internal LANs with custom communities
network 10.1.0.0 mask 255.255.0.0
 network 10.2.0.0 mask 255.255.0.0
!
! Apply outbound community to all iBGP updates
neighbor 10.0.0.2 route-map OUT_COMM out
!
! -------------------------------------------------
! 5) Outbound community route‑map
! -------------------------------------------------
route-map OUT_COMM permit 10
 set community 65000:200 additive
!
! -------------------------------------------------
! 6) Secure iBGP with GTSM (TTL security)
! -------------------------------------------------
bgp ttl-security hops 2
!
! -------------------------------------------------
! 7) Enable BGP logging
! -------------------------------------------------
bgp log-neighbor-changes
!
end
write memory
```

### 4.4. PE‑2 – Mirror of PE‑1 (with a different community)

```bash
conf t
 hostname PE2
!
interface Loopback0
 ip address 10.0.0.3 255.255.255.255
!
interface GigabitEthernet0/0
 description "Link to ISP-A"
 ip address 203.0.113.6 255.255.255.252
 ip bgp password cisco123
!
interface GigabitEthernet0/1
 description "iBGP to RR"
 ip address 10.0.0.3 255.255.255.252
!
interface GigabitEthernet0/2
 description "DC Trunk"
 ip address 10.3.0.2 255.255.255.0
!
! Prefix‑list identical to PE‑1
ip prefix-list ISP_IN permit 203.0.113.0/24 le 32
ip prefix-list ISP_IN permit 198.51.100.0/24 le 32
!
! AS‑PATH ACL – same as PE‑1
ip as-path access-list 10 deny _65099_
ip as-path access-list 10 permit .*
!
! Inbound route‑map (same logic)
route-map ISP_INBOUND permit 10
 match ip address prefix-list ISP_IN
 match as-path 10
 set community 65000:101 additive
!
route-map ISP_INBOUND deny 20
!
router bgp 65000
 bgp router-id 10.0.0.3
 neighbor 203.0.113.5 remote-as 65001
 neighbor 203.0.113.5 description "ISP‑A"
 neighbor 203.0.113.5 password cisco123
 neighbor 203.0.113.5 route-map ISP_INBOUND in
!
neighbor 10.0.0.2 remote-as 65000
 neighbor 10.0.0.2 description "RR"
 neighbor 10.0.0.2 route-reflector-client
!
! Advertise internal LANs (same as PE‑1)
network 10.1.0.0 mask 255.255.0.0
network 10.2.0.0 mask 255.255.0.0
!
! Outbound community map – different community tag
route-map OUT_COMM permit 10
 set community 65000:201 additive
!
neighbor 10.0.0.2 route-map OUT_COMM out
!
bgp ttl-security hops 2
bgp log-neighbor-changes
!
end
write memory
```

### 4.5. RR – Route Reflector (iBGP Core)

```bash
conf t
 hostname RR
!
interface Loopback0
 ip address 10.0.0.2 255.255.255.255
!
interface GigabitEthernet0/0
 description "iBGP to PE‑1"
 ip address 10.0.0.2 255.255.255.252
!
interface GigabitEthernet0/1
 description "iBGP to PE‑2"
 ip address 10.0.0.2 255.255.255.252
!
router bgp 65000
 bgp router-id 10.0.0.2
!
! Declare both PE routers as clients
neighbor 10.0.0.1 remote-as 65000
 neighbor 10.0.0.1 description "PE‑1"
 neighbor 10.0.0.1 route-reflector-client
!
neighbor 10.0.0.3 remote-as 65000
 neighbor 10.0.0.3 description "PE‑2"
 neighbor 10.0.0.3 route-reflector-client
!
! No need for additional networks – RR only reflects.
!
bgp log-neighbor-changes
bgp ttl-security hops 2
!
end
write memory
```

### 4.6. VyOS (Optional) – Simulated ISP‑A for those without Cisco IOS

```bash
configure
 set system host-name ISP-A
 set system domain-name lab.example.com
 set system login user admin authentication plaintext-password 'cisco123'
!
 set interfaces ethernet eth0 address '203.0.113.1/30'
 set interfaces ethernet eth1 address '203.0.113.5/30'
!
 set protocols bgp 65001
  set protocols bgp 65001 address-family ipv4-unicast network 203.0.113.0/24
  set protocols bgp 65001 address-family ipv4-unicast network 198.51.100.0/24
  set protocols bgp 65001 neighbor 203.0.113.2 remote-as '65000'
   set protocols bgp 65001 neighbor 203.0.113.2 password 'cisco123'
  set protocols bgp 65001 neighbor 203.0.113.6 remote-as '65000'
   set protocols bgp 65001 neighbor 203.0.113.6 password 'cisco123'
 commit
 save
 exit
```

---

## 5. Verification & Troubleshooting Commands

Below are the **exact** commands you should run on each device, together with the **expected** output snippets. If you see a deviation, consult the troubleshooting notes that follow.

### 5.1. Verify BGP Neighbor State

```bash
# On PE‑1
show ip bgp summary
```

**Expected output (excerpt)**

```
BGP router identifier 10.0.0.1, local AS number 65000
BGP table version is 12, main routing table version 12
...
Neighbor        V    AS MsgRcvd MsgSent   TblVer  InQ OutQ Up/Down State/PfxRcd
203.0.113.1     4 65001      12      12        0    0    0 00:05:12        2
10.0.0.2        4 65000      15      15        0    0    0 00:05:10        4
```

*The `State/PfxRcd` column should show **`Established`** (or the numeric uptime) and the number of prefixes received.*

```bash
# On RR
show ip bgp summary
```

**Expected**

```
Neighbor        V    AS MsgRcvd MsgSent   TblVer  InQ OutQ Up/Down State/PfxRcd
10.0.0.1        4 65000      14      14        0    0    0 00:05:15        4
10.0.0.3        4 65000      14      14        0    0    0 00:05:15        4
```

### 5.2. Verify Inbound Prefix Filtering & Community Tagging

```bash
# On PE‑1
show ip bgp neighbors 203.0.113.1 received-routes
```

**Expected excerpt**

```
BGP routing table entry for 203.0.113.0/24, version 2
  Paths: (1 available, best #1, table Default-IP-Routing-Table)
  Not advertised to any peer
  65001 65000
    203.0.113.1 from 203.0.113.1 (203.0.113.1)
      Origin IGP, metric 0, localpref 100, valid, external, best
      Community: 65000:100
```

The **Community** line confirms that the inbound route‑map added `65000:100`.

```bash
# On PE‑2 (different community)
show ip bgp neighbors 203.0.113.5 received-routes | include Community
```

**Expected**

```
      Community: 65000:101
```

### 5.3. Verify Outbound Community Propagation

```bash
# On ISP‑A (looking at routes learned from PE‑1)
show ip bgp neighbors 203.0.113.2 advertised-routes | include Community
```

**Expected**

```
      Community: 65000:200
```

```bash
# On ISP‑A (routes from PE‑2)
show ip bgp neighbors 203.0.113.6 advertised-routes | include Community
```

**Expected**

```
      Community: 65000:201
```

### 5.4. Verify AS‑PATH Filtering (Simulated Hijack)

Inject a bogus route from a test container (FRR) that contains AS 65099, then confirm it is **not** accepted.

```bash
# On test FRR container (simulated attacker)
vtysh -c "configure terminal" -c "router bgp 65099" -c "neighbor 203.0.113.2 remote-as 65001" -c "network 192.0.2.0/24"
```

Now on PE‑1:

```bash
show ip bgp 192.0.2.0
```

**Expected output**

```
% Network not in table
```

The AS‑PATH ACL correctly blocked the route.

### 5.5. Verify MD5 Authentication

On any router, deliberately change the password on the neighbor and watch the log.

```bash
# On PE‑1, change password locally (incorrect)
conf t
 router bgp 65000
  neighbor 203.0.113.1 password wrongpass
 end
!
# Watch the log
show logging | include BGP
```

**Expected log snippet**

```
*Mar 30 12:34:56.789: %BGP-5-ADJCHANGE: neighbor 203.0.113.1 AS 65001 (vrf default) changed state from Established to Idle
*Mar 30 12:34:56.790: %BGP-5-ADJCHANGE: neighbor 203.0.113.1 AS 65001 (vrf default) changed state from Idle to Active
*Mar 30 12:34:57.001: %BGP-5-ADJCHANGE: neighbor 203.0.113.1 AS 65001 (vrf default) changed state from Active to Established
```

Notice the brief **Idle → Active → Established** churn, indicating authentication failure and retry. Restoring the correct password returns the session to stable **Established**.

### 5.6. Verify TTL Security (GTSM)

From a host on the same LAN, send a BGP packet with TTL 1 to the neighbor and confirm it is dropped.

```bash
# On a Linux host attached to PE‑1's management network
sudo hping3 -c 1 -S -p 179 -t 1 192.168.101.1
```

On PE‑1:

```bash
show logging | include BGP
```

**Expected**

```
*Mar 30 12:45:12.123: %BGP-5-ADJCHANGE: neighbor 203.0.113.1 AS 65001 (vrf default) changed state from Established to Idle
*Mar 30 12:45:12.124: %BGP-5-ADJCHANGE: neighbor 203.0.113.1 AS 65001 (vrf default) changed state from Idle to Active
*Mar 30 12:45:12.125: %BGP-5-ADJCHANGE: neighbor 203.0.113.1 AS 65001 (vrf default) changed state from Active to Established
```

The rapid flapping indicates the TTL check rejected the packet (normal behavior). In a production environment you would see **`BGP-5-ADJCHANGE`** messages with **`TTL security`** details.

### 5.7. Troubleshooting Cheat‑Sheet

| Symptom | Likely Cause | Quick Fix |
|---------|--------------|-----------|
| BGP neighbor stays **Idle** | MD5 password mismatch or missing password | Verify `show run | include password` on both ends. |
| Received routes missing community | Route‑map not applied inbound | `show ip bgp neighbor <IP> received-routes` and confirm `route-map` name. |
| Unexpected prefixes from ISP | Prefix‑list too permissive | Tighten `ip prefix-list` (use `ge`/`le` as needed). |
| Session flaps after GTSM enable | TTL on intermediate device set to 1 (e.g., ping) | Ensure all devices on the eBGP link have TTL ≥ 2. |
| AS‑PATH filter not blocking | ACL number mismatch (`ip as-path access-list 10`) | Re‑apply ACL and verify with `show ip as-path access-list 10`. |
| No routes reflected to other PE | RR missing `route-reflector-client` flag | Add `neighbor <IP> route-reflector-client` under `router bgp`. |

---

## 6. Security Hardening & Production Best Practices

### 6.1. Authentication & Encryption

| Feature | Implementation | Rationale |
|---------|----------------|-----------|
| **MD5 (or SHA‑256) BGP password** | `ip bgp password <secret>` on each eBGP interface. | Prevents session hijacking and unauthorized route injection. |
| **SSH only, no Telnet** | `transport input ssh` on VTY lines. | Encrypts management traffic. |
| **AAA with local users** | `username admin privilege 15 secret <strong>` | Centralizes credential control. |
| **SNMPv3 (optional)** | `snmp-server group ...` with authPriv. | Secure monitoring. |

### 6.2. Transport‑Level Protections

1. **TTL Security (GTSM)** – Already enabled (`bgp ttl-security hops 2`). In larger topologies increase hops to match the maximum physical distance.
2. **TCP MD5 Signature (Cisco)** – Use `neighbor <IP> password <secret>`; for IOS‑XR/JunOS you can also enable `tcp-mss` and `tcp-keepalive` to mitigate SYN‑flood attacks.
3. **IPsec Tunnel for BGP over Untrusted Links** – If the ISP link traverses the public Internet, encapsulate BGP in an IPsec tunnel (ESP with AES‑256/GCM). Example configuration omitted for brevity but should be part of a production design.

### 6.3. Route Filtering Discipline

| Direction | Mechanism | Example |
|-----------|-----------|---------|
| **Inbound eBGP** | Prefix‑list + AS‑PATH ACL + route‑map | Accept only provider aggregates, block suspicious ASes. |
| **Outbound iBGP** | Route‑map that strips private AS numbers (`no-prepend`) and adds **NO_EXPORT** community when needed. | `set community no-export` for routes that must not leave the AS. |
| **Outbound eBGP** | `bgp default local-preference 200` (if you want to influence upstream) and `set weight` for local preference. | Use `bgp default local-preference` only on edge routers. |

### 6.4. Community Hygiene

* **Standard Communities** – Use `65000:100` for “customer‑origin”, `65000:200` for “internal‑advertise”.  
* **Extended Communities** – For VPNv4 route targets (`target:65000:1`).  
* **Large Communities** – Future‑proofing; format `65000:1:100`.  

**Best practice:** Document every community in a **Community Policy Matrix** and enforce it with `route-map` statements. Avoid “wildcard” `set community internet` unless absolutely required.

### 6.5. Logging, Monitoring, and Alerting

1. **Enable BGP logging** – `bgp log-neighbor-changes`.  
2. **Syslog to a central server** – `logging host 192.168.103.10`.  
3. **SNMP traps for BGP state changes** – `snmp-server enable traps bgp`.  
4. **NetFlow / sFlow** on all eBGP interfaces to detect abnormal traffic spikes.  
5. **Periodic health checks** – Use a network automation platform (Ansible, Nornir) to run `show ip bgp summary` every 5 minutes and raise alerts on non‑Established peers.

### 6.6. Redundancy & High Availability

| Redundancy Layer | Implementation |
|------------------|----------------|
| **Physical link** | Dual‑homed ISP connections (two separate ISP‑A routers) – not shown in the lab but recommended. |
| **BGP Session** | Use **BGP multipath** (`bgp bestpath as-path multipath-relax`) if you need load‑balancing across parallel links. |
| **Route Reflector Redundancy** | Deploy a second RR in a **clustered** configuration (RR‑B) and configure `bgp cluster-id`. |
| **Control Plane Protection** | Enable **Control Plane Policing (CoPP)** to limit BGP packet rates (`policy-map BGP-CP`, `class BGP`, `police rate 5000`). |

### 6.7. Configuration Management

* Store the **entire running‑config** in a **Git** repository.  
* Use **Ansible playbooks** to push the configuration atomically, ensuring idempotence.  
* Tag each commit with a **semantic version** (`v1.0.0‑bgp‑secure`) to trace changes.

### 6.8. Compliance & Auditing

* **PCI‑DSS** – Ensure BGP passwords are at least 12 characters, stored encrypted, and rotated every 90 days.  
* **SOC 2** – Maintain an audit trail of all configuration changes (`show archive log config all`).  
* **ISO 27001** – Conduct a quarterly risk assessment on BGP session exposure.

### 6.9. Future‑Proof Enhancements

1. **BGPsec** – Deploy cryptographic signatures for each BGP UPDATE (requires IOS‑XE 17.x+).  
2. **Segment Routing (SR‑v6)** – Replace traditional BGP next‑hop with SR policies for traffic engineering.  
3. **EVPN‑Overlay** – If the data‑center expands, migrate the LAN fabric to an EVPN control plane while keeping the same BGP backbone.  

---

### Lab Wrap‑Up Checklist

| ✅ Item | Description |
|--------|-------------|
| **Topology built** | All devices instantiated, interfaces up, IPs assigned. |
| **BGP sessions** | eBGP and iBGP neighbors in **Established** state. |
| **Route filtering** | Prefix‑lists, AS‑PATH ACLs, and route‑maps applied correctly. |
| **Community tagging** | Inbound and outbound communities verified on both sides. |
| **Security** | MD5, GTSM, and logging enabled; no clear‑text passwords in configs. |
| **Verification** | All `show ip bgp` commands return expected outputs. |
| **Documentation** | Config snippets saved to version‑controlled repo. |
| **Backup** | `write memory` performed on every device; `copy running-config startup-config` verified. |

Congratulations! You have now built a **production‑grade BGP lab** that demonstrates advanced route filtering, community manipulation, and robust security controls. Use this foundation to explore deeper topics such as **BGP Confederations**, **BGP Add‑Path**, and **BGP‑based Traffic Engineering** in future labs. Happy routing!