# 🏗️ Architecture Deep Dive: AWS Site-to-Site VPN

Complete technical architecture documentation for the hybrid cloud VPN implementation.

---

## 📋 Table of Contents

1. [Overview](#overview)
2. [Network Architecture](#network-architecture)
3. [VPN Tunnel Architecture](#vpn-tunnel-architecture)
4. [BGP Routing](#bgp-routing)
5. [Security Architecture](#security-architecture)
6. [Multi-Stack Orchestration](#multi-stack-orchestration)
7. [Code Architecture](#code-architecture)
8. [Data Flow](#data-flow)

---

## 🎯 Overview

This project demonstrates a **production-grade Site-to-Site VPN** connecting AWS to a simulated on-premises environment using:

- **AWS VPN Gateway** - Managed VPN service (AWS side)
- **strongSwan** - Open-source IPSec VPN (on-premises side)
- **Dual IPSec Tunnels** - High availability
- **BGP Dynamic Routing** - Automatic route exchange
- **Pulumi IaC** - Infrastructure as Code orchestration

---

## 🌐 Network Architecture

### High-Level Topology

```
┌─────────────────────────────────────────────────────────────────┐
│                     INTERNET                                     │
│                                                                  │
│  ┌────────────────────┐                  ┌────────────────────┐ │
│  │  On-Prem Public IP │◄────IPSec────────┤  AWS VPN Endpoints │ │
│  │  (Customer GW)     │     Tunnels      │  (VPN Gateway)     │ │
│  └────────────────────┘                  └────────────────────┘ │
└─────────────────────────────────────────────────────────────────┘
          │                                          │
          │                                          │
          ▼                                          ▼
┌──────────────────────┐                  ┌──────────────────────┐
│  ON-PREMISES VPC     │                  │  AWS VPC             │
│  10.10.0.0/16        │                  │  10.0.0.0/16         │
│                      │                  │                      │
│  ┌────────────────┐  │                  │  ┌────────────────┐  │
│  │ VPN Gateway    │  │                  │  │ VPN Gateway    │  │
│  │ (strongSwan)   │  │                  │  │ (AWS Managed)  │  │
│  │ 10.10.1.10     │  │                  │  │                │  │
│  └────────────────┘  │                  │  └────────────────┘  │
│          │           │                  │          │           │
│          │ Routing   │                  │          │ Routing   │
│          ▼           │                  │          ▼           │
│  ┌────────────────┐  │                  │  ┌────────────────┐  │
│  │ Test Instance  │  │                  │  │ Test Instance  │  │
│  │ 10.10.1.20     │  │                  │  │ 10.0.1.10      │  │
│  └────────────────┘  │                  │  └────────────────┘  │
└──────────────────────┘                  └──────────────────────┘
```

### Network Segmentation

**On-Premises Network (Simulated):**
- **VPC CIDR:** 10.10.0.0/16
- **Subnet:** 10.10.1.0/24 (Public)
- **VPN Gateway:** 10.10.1.10 (EC2 with strongSwan)
- **Test Instance:** 10.10.1.20

**AWS Network:**
- **VPC CIDR:** 10.0.0.0/16
- **Subnet:** 10.0.1.0/24 (Public)
- **VPN Gateway:** AWS managed (no fixed IP)
- **Test Instance:** 10.0.1.10

**Key Design Decisions:**
- Non-overlapping CIDR blocks (critical for VPN)
- Single subnet per VPC (cost optimization)
- Public subnets only (no NAT Gateway needed)
- Internet Gateway for management access

---

## 🔐 VPN Tunnel Architecture

### Tunnel Details

**Tunnel 1 (Primary):**
```
┌─────────────────────────────────────────────────────────────┐
│  TUNNEL 1                                                    │
│  ┌─────────────────────────────────────────────────────┐    │
│  │  Inside CIDR: 169.254.10.0/30                       │    │
│  │  ┌──────────────────┐      ┌──────────────────┐    │    │
│  │  │ Customer End     │      │ AWS End          │    │    │
│  │  │ 169.254.10.2     │◄────►│ 169.254.10.1     │    │    │
│  │  └──────────────────┘      └──────────────────┘    │    │
│  └─────────────────────────────────────────────────────┘    │
│  Encryption: AES-256-CBC                                     │
│  IKE Version: IKEv2                                          │
│  Perfect Forward Secrecy: Enabled                            │
│  Status: UP (active)                                         │
└─────────────────────────────────────────────────────────────┘
```

**Tunnel 2 (Secondary/Failover):**
```
┌─────────────────────────────────────────────────────────────┐
│  TUNNEL 2                                                    │
│  ┌─────────────────────────────────────────────────────┐    │
│  │  Inside CIDR: 169.254.10.4/30                       │    │
│  │  ┌──────────────────┐      ┌──────────────────┐    │    │
│  │  │ Customer End     │      │ AWS End          │    │    │
│  │  │ 169.254.10.6     │◄────►│ 169.254.10.5     │    │    │
│  │  └──────────────────┘      └──────────────────┘    │    │
│  └─────────────────────────────────────────────────────┘    │
│  Encryption: AES-256-CBC                                     │
│  IKE Version: IKEv2                                          │
│  Perfect Forward Secrecy: Enabled                            │
│  Status: UP (standby)                                        │
└─────────────────────────────────────────────────────────────┘
```

### Tunnel Configuration

**IPSec Parameters:**
- **Encryption:** AES-256-CBC
- **Integrity:** SHA-256
- **DH Group:** Group 14 (2048-bit)
- **Lifetime:** 8 hours (IKE), 1 hour (IPSec)
- **Perfect Forward Secrecy:** Yes
- **Dead Peer Detection:** Enabled

**Inside IPs:**
- Must be from 169.254.0.0/16 range (AWS requirement)
- Each tunnel uses /30 subnet (4 IPs, 2 usable)
- AWS uses .1, customer uses .2 (tunnel 1)
- AWS uses .5, customer uses .6 (tunnel 2)

---

## 🔄 BGP Routing

### BGP Configuration

```
┌────────────────────────────────────────────────────────┐
│  BGP PEERING                                           │
│                                                        │
│  On-Premises Side:                                     │
│  ┌──────────────────────────────────────────────┐     │
│  │  ASN: 65000 (Private ASN)                    │     │
│  │  Router ID: 10.10.1.10                       │     │
│  │  Advertised Routes:                          │     │
│  │    - 10.10.0.0/16 (on-prem network)          │     │
│  └──────────────────────────────────────────────┘     │
│                       ▲                                │
│                       │ BGP Session                    │
│                       │ (over IPSec tunnel)            │
│                       ▼                                │
│  ┌──────────────────────────────────────────────┐     │
│  │  ASN: Assigned by AWS (e.g., 64512)          │     │
│  │  Router ID: Managed by AWS                   │     │
│  │  Advertised Routes:                          │     │
│  │    - 10.0.0.0/16 (AWS VPC)                   │     │
│  └──────────────────────────────────────────────┘     │
│                                                        │
│  AWS Side:                                             │
└────────────────────────────────────────────────────────┘
```

### Route Propagation

**AWS Side (Automatic):**
```
Route Table: public-rt
┌──────────────────┬─────────────┬──────────────┐
│ Destination      │ Target      │ Propagated   │
├──────────────────┼─────────────┼──────────────┤
│ 10.0.0.0/16      │ local       │ No           │
│ 0.0.0.0/0        │ igw-xxx     │ No           │
│ 10.10.0.0/16     │ vgw-xxx     │ Yes (BGP)    │
└──────────────────┴─────────────┴──────────────┘
```

**On-Premises Side (strongSwan):**
```
Route Table: main
┌──────────────────┬─────────────┬──────────────┐
│ Destination      │ Target      │ Type         │
├──────────────────┼─────────────┼──────────────┤
│ 10.10.0.0/16     │ local       │ Local        │
│ 0.0.0.0/0        │ igw         │ Default      │
│ 10.0.0.0/16      │ tunnel      │ VPN (BGP)    │
└──────────────────┴─────────────┴──────────────┘
```

### BGP Benefits Over Static Routing

**Dynamic Routing:**
- ✅ Automatic route updates
- ✅ Automatic failover between tunnels
- ✅ Simplified management

**Static Routing:**
- ❌ Manual route configuration required
- ❌ No automatic failover
- ❌ Only one tunnel active at a time

---

## 🛡️ Security Architecture

### Security Layers

```
┌─────────────────────────────────────────────────────────┐
│  LAYER 1: NETWORK ISOLATION                             │
│  - Separate VPCs (10.10.0.0/16 vs 10.0.0.0/16)          │
│  - No direct internet routing between networks          │
└─────────────────────────────────────────────────────────┘
                        ▼
┌─────────────────────────────────────────────────────────┐
│  LAYER 2: VPN ENCRYPTION                                │
│  - IPSec tunnel encryption (AES-256)                    │
│  - IKEv2 key exchange                                   │
│  - Pre-shared keys (AWS generated)                      │
└─────────────────────────────────────────────────────────┘
                        ▼
┌─────────────────────────────────────────────────────────┐
│  LAYER 3: SECURITY GROUPS                               │
│  - On-prem: Allow IPSec protocols (500, 4500, ESP, AH)  │
│  - AWS: Allow traffic from on-prem network only         │
└─────────────────────────────────────────────────────────┘
                        ▼
┌─────────────────────────────────────────────────────────┐
│  LAYER 4: ACCESS CONTROL                                │
│  - SSH access via key pairs only                        │
│  - Source/dest check disabled on VPN gateway            │
│  - BGP authentication                                   │
└─────────────────────────────────────────────────────────┘
```

### Security Group Rules

**On-Premises VPN Gateway:**
```yaml
Ingress:
  - Port 22 (SSH):        0.0.0.0/0           # Management
  - Port 500 (IKE):       0.0.0.0/0           # IPSec
  - Port 4500 (NAT-T):    0.0.0.0/0           # IPSec NAT traversal
  - Protocol 50 (ESP):    0.0.0.0/0           # IPSec encrypted payload
  - Protocol 51 (AH):     0.0.0.0/0           # IPSec authentication
  - ICMP:                 0.0.0.0/0           # Testing

Egress:
  - All traffic:          0.0.0.0/0           # Allow all outbound
```

**AWS Test Instance:**
```yaml
Ingress:
  - Port 22 (SSH):        0.0.0.0/0           # Management
  - ICMP:                 10.10.0.0/16        # From on-prem only
  - All traffic:          10.10.0.0/16        # From on-prem only

Egress:
  - All traffic:          0.0.0.0/0           # Allow all outbound
```

---

## 🔧 Multi-Stack Orchestration

### Stack Dependencies

```
┌──────────────────────────────────────────────────────────┐
│  DEPLOYMENT SEQUENCE                                      │
│                                                          │
│  Step 1: Deploy On-Premises Stack                        │
│  ┌────────────────────────────────────────────────┐     │
│  │  pulumi stack init onprem-aws                  │     │
│  │  pulumi up                                     │     │
│  │  ▼                                             │     │
│  │  Output: customer_gateway_ip = X.X.X.X        │     │
│  └────────────────────────────────────────────────┘     │
│                        │                                 │
│                        │ Pass IP to AWS stack            │
│                        ▼                                 │
│  Step 2: Deploy AWS Stack                                │
│  ┌────────────────────────────────────────────────┐     │
│  │  pulumi config set customer_gateway_ip X.X.X.X │     │
│  │  pulumi up                                     │     │
│  │  ▼                                             │     │
│  │  Creates VPN Connection                        │     │
│  │  Output: VPN tunnel details                    │     │
│  └────────────────────────────────────────────────┘     │
│                        │                                 │
│                        │ Get tunnel details              │
│                        ▼                                 │
│  Step 3: Configure strongSwan                            │
│  ┌────────────────────────────────────────────────┐     │
│  │  SSH to on-prem gateway                        │     │
│  │  Edit /root/configure-vpn.sh                   │     │
│  │  Run configuration script                      │     │
│  │  ▼                                             │     │
│  │  Tunnels establish                             │     │
│  │  BGP peers                                     │     │
│  └────────────────────────────────────────────────┘     │
└──────────────────────────────────────────────────────────┘
```

### Stack Outputs

**On-Premises Stack Outputs:**
```python
pulumi.export("customer_gateway_ip", vpn_gateway_instance.public_ip)
pulumi.export("customer_gateway_bgp_asn", 65000)
pulumi.export("vpn_gateway_private_ip", vpn_gateway_instance.private_ip)
```

**AWS Stack Outputs:**
```python
pulumi.export("vpn_tunnel1_address", vpn_connection.tunnel1_address)
pulumi.export("vpn_tunnel1_preshared_key", vpn_connection.tunnel1_preshared_key)
pulumi.export("vpn_tunnel1_inside_cidr", vpn_connection.tunnel1_inside_cidr)
pulumi.export("vpn_tunnel2_address", vpn_connection.tunnel2_address)
# ... similar for tunnel 2
```

---

## 💻 Code Architecture

### Module Structure

```
aws_site_to_site_vpn/
│
├── aws_stack/
│   ├── __main__.py          # Main orchestration
│   ├── vpc.py               # VPC creation functions
│   ├── networking.py        # Networking utilities
│   └── vpn.py               # VPN-specific functions
│
└── onprem_stack/
    ├── __main__.py          # Main orchestration
    ├── vpc.py               # VPC creation functions (shared)
    └── networking.py        # Networking utilities (shared)
```

### Key Functions

**vpc.py:**
```python
def create_vpc(
    name: str,
    cidr_block: str,
    enable_dns_hostnames: bool,
    enable_dns_support: bool,
    tags: dict
) -> aws.ec2.Vpc
```

**networking.py:**
```python
def create_internet_gateway(name, vpc_id, tags) -> aws.ec2.InternetGateway
def create_subnets(name_prefix, vpc_id, cidr_blocks, azs, public, tags)
def create_route_tables(name_prefix, vpc_id, count, tags)
def create_route(name, route_table_id, destination, gateway_id)
def associate_route_table(name, subnet_id, route_table_id)
```

**vpn.py (AWS stack only):**
```python
def create_vpn_gateway(name, vpc_id, amazon_side_asn, tags)
def create_customer_gateway(name, ip_address, bgp_asn, tags)
def create_vpn_connection(name, vgw_id, cgw_id, static_routes_only, ...)
def enable_vgw_route_propagation(name, route_table_id, vgw_id)
```

---

## 📊 Data Flow

### Packet Flow: On-Prem to AWS

```
┌──────────────────────────────────────────────────────────────┐
│  PACKET JOURNEY: ping 10.0.1.10 (from on-prem to AWS)        │
│                                                              │
│  1. Source: 10.10.1.20 (on-prem test instance)               │
│     ▼                                                        │
│     Routing decision: Destination 10.0.1.10                  │
│     ▼                                                        │
│     Route table lookup: 10.0.0.0/16 → tunnel                │
│     ▼                                                        │
│  2. Forward to VPN gateway (10.10.1.10)                      │
│     ▼                                                        │
│     strongSwan encapsulates in IPSec                         │
│     ▼                                                        │
│  3. Encrypted packet sent via Tunnel 1                       │
│     ▼                                                        │
│     │ ENCRYPTED TUNNEL (over internet) │                    │
│     ▼                                                        │
│  4. AWS VPN Gateway receives encrypted packet                │
│     ▼                                                        │
│     Decrypts IPSec packet                                    │
│     ▼                                                        │
│  5. Original packet: 10.10.1.20 → 10.0.1.10                  │
│     ▼                                                        │
│     Routing decision in AWS VPC                              │
│     ▼                                                        │
│     Route table: 10.0.1.0/24 → local                         │
│     ▼                                                        │
│  6. Delivered to test instance (10.0.1.10)                   │
│     ▼                                                        │
│     ICMP Reply: 10.0.1.10 → 10.10.1.20                       │
│     (reverse path through tunnel)                            │
└──────────────────────────────────────────────────────────────┘
```

---

## 🎯 Design Principles

### High Availability
- **Dual Tunnels:** Automatic failover between tunnels
- **BGP:** Dynamic routing with health checks
- **AWS Managed:** VPN Gateway spans multiple AZs

### Security
- **Encryption:** All traffic encrypted in transit
- **Isolation:** Network segmentation via VPCs
- **Least Privilege:** Security groups restrict access

### Cost Optimization
- **Single Subnet:** Avoid NAT Gateway costs
- **Free Tier:** t2.micro instances (eligible)
- **Minimal Resources:** Only essential components

### Scalability
- **Modular Code:** Reusable functions
- **Configuration-Driven:** Easy to add new networks
- **Template Pattern:** Consistent across environments

---

## 📚 References

- [AWS Site-to-Site VPN Documentation](https://docs.aws.amazon.com/vpn/)
- [strongSwan Documentation](https://docs.strongswan.org/)
- [RFC 4301 - Security Architecture for IP](https://datatracker.ietf.org/doc/html/rfc4301)
- [RFC 4271 - BGP-4](https://datatracker.ietf.org/doc/html/rfc4271)
- [Pulumi AWS Provider](https://www.pulumi.com/registry/packages/aws/)

---

**Built with ❤️ for learning hybrid cloud VPN architecture**
