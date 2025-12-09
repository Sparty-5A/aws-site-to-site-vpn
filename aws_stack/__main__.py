"""
AWS VPC with VPN Connection (Tutorial 4B)

This creates an AWS VPC that connects to the "on-premise" simulator via VPN.

Simplified version focused on VPN connectivity - no NAT Gateway to save costs.
Perfect for free tier testing!

Deploy order:
  1. Deploy onprem-vpc stack first
  2. Get customer_gateway_ip from onprem-vpc outputs
  3. Deploy this stack with that IP
"""

import pulumi
import pulumi_aws as aws

# Import our custom modules
from vpc import create_vpc
from networking import (
    create_subnets,
    create_internet_gateway,
    create_route_tables,
    create_route,
    associate_route_table,
)
from vpn import (
    create_vpn_gateway,
    create_customer_gateway,
    create_vpn_connection,
    enable_vgw_route_propagation,
)

# ==========================================
# Configuration
# ==========================================

config = pulumi.Config()
project_name = pulumi.get_project()
stack_name = pulumi.get_stack()

# AWS VPC CIDR (must be different from on-premise!)
aws_cidr = config.get("vpc_cidr") or "10.0.0.0/16"

# Customer Gateway IP (from on-premise stack)
customer_gateway_ip = config.require("customer_gateway_ip")
customer_bgp_asn = config.get_int("customer_bgp_asn") or 65000
use_bgp = config.get_bool("vpn_use_bgp") if config.get_bool("vpn_use_bgp") is not None else True

# Tunnel configuration
# Note: LocalStack restricts certain CIDR ranges. Using safe ranges.
# AWS allows: 169.254.0.0/16 range with /30 CIDR
# LocalStack blocks: 169.254.0.0/30 through 169.254.5.0/30 and 169.254.169.252/30
tunnel1_inside_cidr = config.get("tunnel1_inside_cidr") or "169.254.10.0/30"
tunnel2_inside_cidr = config.get("tunnel2_inside_cidr") or "169.254.10.4/30"

# Optional test instance
enable_test_instance = config.get_bool("enable_test_instance") or True

# Detect LocalStack
is_localstack = "local" in stack_name.lower() or config.get("aws:endpoints")

# Route propagation (disable for LocalStack - not supported)
enable_route_propagation = config.get_bool("enable_route_propagation")
if enable_route_propagation is None:
    # Auto-detect: disable for LocalStack, enable for AWS
    enable_route_propagation = not is_localstack

# Common tags
common_tags = {
    "Project": project_name,
    "Stack": stack_name,
    "Environment": "aws-vpn-test",
    "ManagedBy": "Pulumi",
}

pulumi.log.info(f"🔐 Creating AWS VPC with VPN Connection")
pulumi.log.info(f"   AWS CIDR: {aws_cidr}")
pulumi.log.info(f"   Customer Gateway IP: {customer_gateway_ip}")
pulumi.log.info(f"   Routing: {'BGP' if use_bgp else 'Static'}")
if is_localstack:
    pulumi.log.warn("⚠️  LocalStack detected - VPN tunnels won't be real")

# ==========================================
# VPC (AWS Side)
# ==========================================

vpc = create_vpc(
    name=f"{project_name}-aws-vpc",
    cidr_block=aws_cidr,
    enable_dns_hostnames=True,
    enable_dns_support=True,
    tags={**common_tags, "Name": f"{project_name}-aws-vpc-{stack_name}"},
)

# ==========================================
# Internet Gateway
# ==========================================

igw = create_internet_gateway(
    name=f"{project_name}-igw",
    vpc_id=vpc.id,
    tags={**common_tags, "Name": f"{project_name}-igw-{stack_name}"},
)

# ==========================================
# Public Subnet (Single subnet to minimize costs)
# ==========================================

public_subnet = aws.ec2.Subnet(
    f"{project_name}-public-subnet",
    vpc_id=vpc.id,
    cidr_block="10.0.1.0/24",
    availability_zone="us-east-1a",
    map_public_ip_on_launch=True,
    tags={**common_tags, "Name": f"{project_name}-public-subnet-{stack_name}"},
)

# ==========================================
# Route Table (Public)
# ==========================================

public_route_table = create_route_tables(
    name_prefix=f"{project_name}-public-rt",
    vpc_id=vpc.id,
    count=1,
    tags=common_tags,
)[0]

# Route to Internet
create_route(
    name=f"{project_name}-public-igw-route",
    route_table_id=public_route_table.id,
    destination_cidr_block="0.0.0.0/0",
    gateway_id=igw.id,
)

# Associate subnet with route table
associate_route_table(
    name=f"{project_name}-public-rta",
    subnet_id=public_subnet.id,
    route_table_id=public_route_table.id,
)

# ==========================================
# VPN Components
# ==========================================

pulumi.log.info("🔐 Creating VPN Components")

# 1. Virtual Private Gateway (AWS side)
vpn_gateway = create_vpn_gateway(
    name=f"{project_name}-vgw",
    vpc_id=vpc.id,
    amazon_side_asn=None,  # Let AWS assign
    tags={**common_tags, "Name": f"{project_name}-vgw-{stack_name}"},
)

# 2. Customer Gateway (represents on-premise)
customer_gateway = create_customer_gateway(
    name=f"{project_name}-cgw",
    ip_address=customer_gateway_ip,
    bgp_asn=customer_bgp_asn,
    tags={**common_tags, "Name": f"{project_name}-cgw-{stack_name}"},
)

# 3. VPN Connection (2 tunnels)
vpn_connection = create_vpn_connection(
    name=f"{project_name}-vpn",
    vpn_gateway_id=vpn_gateway.id,
    customer_gateway_id=customer_gateway.id,
    static_routes_only=not use_bgp,
    tunnel1_inside_cidr=tunnel1_inside_cidr,
    tunnel2_inside_cidr=tunnel2_inside_cidr,
    tags={**common_tags, "Name": f"{project_name}-vpn-{stack_name}"},
)

# 4. Enable route propagation (only if not LocalStack)
if enable_route_propagation:
    pulumi.log.info("🔄 Enabling route propagation")
    enable_vgw_route_propagation(
        name=f"{project_name}-vpn-propagation",
        route_table_id=public_route_table.id,
        vpn_gateway_id=vpn_gateway.id,
    )
    pulumi.log.info("✓ Route propagation enabled")
else:
    pulumi.log.info("⊘ Route propagation disabled (LocalStack or explicitly disabled)")

pulumi.log.info("✓ VPN components created")

# ==========================================
# Security Group
# ==========================================

security_group = aws.ec2.SecurityGroup(
    f"{project_name}-sg",
    vpc_id=vpc.id,
    description="Security group for VPN testing",
    ingress=[
        # SSH from anywhere (for testing)
        aws.ec2.SecurityGroupIngressArgs(
            protocol="tcp",
            from_port=22,
            to_port=22,
            cidr_blocks=["0.0.0.0/0"],
            description="SSH access",
        ),
        # ICMP from on-premise network
        aws.ec2.SecurityGroupIngressArgs(
            protocol="icmp",
            from_port=-1,
            to_port=-1,
            cidr_blocks=["10.10.0.0/16"],
            description="ICMP from on-premise",
        ),
        # All traffic from on-premise
        aws.ec2.SecurityGroupIngressArgs(
            protocol="-1",
            from_port=0,
            to_port=0,
            cidr_blocks=["10.10.0.0/16"],
            description="All traffic from on-premise",
        ),
    ],
    egress=[
        aws.ec2.SecurityGroupEgressArgs(
            protocol="-1",
            from_port=0,
            to_port=0,
            cidr_blocks=["0.0.0.0/0"],
            description="Allow all outbound",
        ),
    ],
    tags={**common_tags, "Name": f"{project_name}-sg-{stack_name}"},
)

# ==========================================
# Test Instance (Optional)
# ==========================================

test_instance = None

if enable_test_instance:
    ami = aws.ec2.get_ami(
        most_recent=True,
        owners=["amazon"],
        filters=[
            aws.ec2.GetAmiFilterArgs(name="name", values=["al2023-ami-*-x86_64"]),
            aws.ec2.GetAmiFilterArgs(name="state", values=["available"]),
        ],
    )

    # Instance type (configurable for free tier)
    # Free Tier Note:
    # - In regions where t2.micro is available: Use t2.micro (FREE)
    # - In regions where t2.micro is unavailable: Use t3.micro (FREE)
    # - In most regions (including us-east-1): t2.micro is available and FREE
    # - If you use t3.micro where t2.micro is available: You'll be charged!
    instance_type = config.get("instance_type") or "t2.micro"  # Default to t2.micro

    user_data = """#!/bin/bash
yum update -y
yum install -y tcpdump net-tools bind-utils

cat > /root/vpn-test-info.txt << 'EOF'
=================================
AWS VPC Test Instance
=================================

This instance is for testing VPN connectivity.

CONNECTIVITY TESTS:
------------------
# Ping on-premise VPN gateway
ping 10.10.1.10

# Ping on-premise test instance
ping 10.10.1.20

# Traceroute to on-premise
traceroute 10.10.1.10

# Check routes
ip route

VPN STATUS:
----------
Check in AWS Console:
VPC → Site-to-Site VPN Connections → Tunnel Details

Both tunnels should show "UP" (if BGP configured)

EOF

echo "✓ AWS test instance ready"
"""

    test_instance = aws.ec2.Instance(
        f"{project_name}-test-instance",
        instance_type=instance_type,  # t2.micro (FREE in most regions)
        ami=ami.id,
        subnet_id=public_subnet.id,
        vpc_security_group_ids=[security_group.id],
        user_data=user_data,
        associate_public_ip_address=True,
        tags={**common_tags, "Name": f"{project_name}-test-{stack_name}"},
    )

# ==========================================
# Outputs
# ==========================================

# VPC Info
pulumi.export("vpc_id", vpc.id)
pulumi.export("vpc_cidr", vpc.cidr_block)
pulumi.export("subnet_id", public_subnet.id)

# VPN Components
pulumi.export("vpn_gateway_id", vpn_gateway.id)
pulumi.export("customer_gateway_id", customer_gateway.id)
pulumi.export("customer_gateway_ip", customer_gateway.ip_address)
pulumi.export("vpn_connection_id", vpn_connection.id)

# Tunnel Details
pulumi.export("vpn_tunnel1_address", vpn_connection.tunnel1_address)
pulumi.export("vpn_tunnel1_bgp_asn", vpn_connection.tunnel1_bgp_asn)
pulumi.export("vpn_tunnel1_inside_cidr", vpn_connection.tunnel1_inside_cidr)
pulumi.export("vpn_tunnel1_preshared_key", vpn_connection.tunnel1_preshared_key)

pulumi.export("vpn_tunnel2_address", vpn_connection.tunnel2_address)
pulumi.export("vpn_tunnel2_bgp_asn", vpn_connection.tunnel2_bgp_asn)
pulumi.export("vpn_tunnel2_inside_cidr", vpn_connection.tunnel2_inside_cidr)
pulumi.export("vpn_tunnel2_preshared_key", vpn_connection.tunnel2_preshared_key)

# Test Instance
if test_instance:
    pulumi.export("test_instance_id", test_instance.id)
    pulumi.export("test_instance_public_ip", test_instance.public_ip)
    pulumi.export("test_instance_private_ip", test_instance.private_ip)
    pulumi.export("ssh_command",
        test_instance.public_ip.apply(
            lambda ip: f"ssh -i your-key.pem ec2-user@{ip}"
        )
    )

# Next Steps
pulumi.export("next_steps",
    "✓ AWS VPC with VPN created! "
    "Next: Configure strongSwan on on-premise gateway using the tunnel details above. "
    "See configuration script in on-premise instance at /root/configure-vpn.sh"
)

pulumi.export("routing_mode", "BGP (dynamic)" if use_bgp else "Static")
pulumi.export("tunnel_status_note",
    "⚠️ Tunnels will show 'Down' until on-premise device is configured. "
    "This is normal and expected."
)