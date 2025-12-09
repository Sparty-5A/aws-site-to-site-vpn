"""
On-Premise Network Simulator for VPN Testing

This simulates an on-premise data center by creating:
- VPC with public subnet
- EC2 instance with strongSwan VPN software
- Acts as "Customer Gateway" for VPN connection

Deploy this first, then use its outputs to configure the AWS-side VPN.
"""

import pulumi
import pulumi_aws as aws
import base64

# ==========================================
# Configuration
# ==========================================

config = pulumi.Config()
project_name = pulumi.get_project()
stack_name = pulumi.get_stack()

# On-premise network CIDR (different from AWS VPC!)
onprem_cidr = config.get("vpc_cidr") or "10.10.0.0/16"
onprem_subnet_cidr = config.get("subnet_cidr") or "10.10.1.0/24"

# Detect LocalStack
is_localstack = "local" in stack_name.lower() or config.get("aws:endpoints")

# Common tags
common_tags = {
    "Project": project_name,
    "Stack": stack_name,
    "Environment": "on-premise-simulator",
    "ManagedBy": "Pulumi",
}

pulumi.log.info(f"📡 Creating On-Premise Network Simulator")
pulumi.log.info(f"   CIDR: {onprem_cidr}")
if is_localstack:
    pulumi.log.warn("⚠️  LocalStack detected - VPN tunnels won't be real")

# ==========================================
# VPC (On-Premise Network)
# ==========================================

vpc = aws.ec2.Vpc(
    "onprem-vpc",
    cidr_block=onprem_cidr,
    enable_dns_hostnames=True,
    enable_dns_support=True,
    tags={**common_tags, "Name": f"onprem-vpc-{stack_name}"},
)

# ==========================================
# Internet Gateway
# ==========================================

igw = aws.ec2.InternetGateway(
    "onprem-igw",
    vpc_id=vpc.id,
    tags={**common_tags, "Name": f"onprem-igw-{stack_name}"},
)

# ==========================================
# Public Subnet
# ==========================================

subnet = aws.ec2.Subnet(
    "onprem-subnet",
    vpc_id=vpc.id,
    cidr_block=onprem_subnet_cidr,
    availability_zone="us-east-1a",
    map_public_ip_on_launch=True,
    tags={**common_tags, "Name": f"onprem-subnet-{stack_name}"},
)

# ==========================================
# Route Table
# ==========================================

route_table = aws.ec2.RouteTable(
    "onprem-rt",
    vpc_id=vpc.id,
    routes=[
        aws.ec2.RouteTableRouteArgs(
            cidr_block="0.0.0.0/0",
            gateway_id=igw.id,
        )
    ],
    tags={**common_tags, "Name": f"onprem-rt-{stack_name}"},
)

route_table_association = aws.ec2.RouteTableAssociation(
    "onprem-rta",
    subnet_id=subnet.id,
    route_table_id=route_table.id,
)

# ==========================================
# Security Group (VPN + SSH)
# ==========================================

security_group = aws.ec2.SecurityGroup(
    "onprem-sg",
    vpc_id=vpc.id,
    description="Security group for VPN gateway device",
    ingress=[
        # SSH access
        aws.ec2.SecurityGroupIngressArgs(
            protocol="tcp",
            from_port=22,
            to_port=22,
            cidr_blocks=["0.0.0.0/0"],
            description="SSH access",
        ),
        # IPSec - IKE
        aws.ec2.SecurityGroupIngressArgs(
            protocol="udp",
            from_port=500,
            to_port=500,
            cidr_blocks=["0.0.0.0/0"],
            description="IPSec IKE",
        ),
        # IPSec - NAT-T
        aws.ec2.SecurityGroupIngressArgs(
            protocol="udp",
            from_port=4500,
            to_port=4500,
            cidr_blocks=["0.0.0.0/0"],
            description="IPSec NAT-T",
        ),
        # ESP (IPSec)
        aws.ec2.SecurityGroupIngressArgs(
            protocol="50",
            from_port=-1,
            to_port=-1,
            cidr_blocks=["0.0.0.0/0"],
            description="IPSec ESP",
        ),
        # AH (IPSec)
        aws.ec2.SecurityGroupIngressArgs(
            protocol="51",
            from_port=-1,
            to_port=-1,
            cidr_blocks=["0.0.0.0/0"],
            description="IPSec AH",
        ),
        # ICMP
        aws.ec2.SecurityGroupIngressArgs(
            protocol="icmp",
            from_port=-1,
            to_port=-1,
            cidr_blocks=["0.0.0.0/0"],
            description="ICMP ping",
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
    tags={**common_tags, "Name": f"onprem-sg-{stack_name}"},
)

# ==========================================
# EC2 Instance (VPN Gateway with strongSwan)
# ==========================================

# Get Amazon Linux 2023 AMI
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

# User data script to install and configure strongSwan
user_data_script = """#!/bin/bash
set -e

# Log everything
exec > >(tee /var/log/user-data.log)
exec 2>&1

echo "==================================="
echo "On-Premise VPN Gateway Setup"
echo "==================================="

# Update system
echo "Updating system..."
dnf update -y

# Install strongSwan
echo "Installing strongSwan..."
dnf install -y strongswan

# Enable IP forwarding
echo "Enabling IP forwarding..."
echo "net.ipv4.ip_forward = 1" >> /etc/sysctl.conf
echo "net.ipv4.conf.all.accept_redirects = 0" >> /etc/sysctl.conf
echo "net.ipv4.conf.all.send_redirects = 0" >> /etc/sysctl.conf
sysctl -p

# Create placeholder config (will be updated after AWS-side VPN is created)
echo "Creating strongSwan configuration placeholder..."
cat > /etc/strongswan/ipsec.conf << 'EOF'
# strongSwan Configuration
# This will be updated after AWS VPN connection is created
config setup
    charondebug="ike 1, knl 1, cfg 0"
    uniqueids=no

conn %default
    ikelifetime=8h
    keylife=1h
    rekeymargin=3m
    keyingtries=4
    keyexchange=ikev2
    mobike=no
    
# Connection will be configured after getting AWS VPN details
# See /root/configure-vpn.sh for setup instructions
EOF

# Create configuration script for later use
cat > /root/configure-vpn.sh << 'EOF'
#!/bin/bash
# This script will configure strongSwan once you have AWS VPN details
# 
# Usage:
#   1. Get VPN details from AWS side:
#      - Tunnel 1 Address
#      - Tunnel 2 Address
#      - Pre-shared keys
#      - Inside CIDRs
#   
#   2. Edit this script with those values
#   
#   3. Run: bash /root/configure-vpn.sh

echo "Please edit this script with your AWS VPN connection details"
echo "Then run it to configure strongSwan"
EOF

chmod +x /root/configure-vpn.sh

# Install diagnostic tools
echo "Installing diagnostic tools..."
dnf install -y tcpdump net-tools bind-utils traceroute

# Create info file
cat > /root/vpn-gateway-info.txt << 'EOF'
=================================
On-Premise VPN Gateway
=================================

This EC2 instance simulates an on-premise VPN device using strongSwan.

NEXT STEPS:
-----------
1. Deploy the AWS-side VPN (aws-vpc stack)
2. Get the VPN connection details from AWS
3. Edit /root/configure-vpn.sh with those details
4. Run: bash /root/configure-vpn.sh
5. Test connectivity

USEFUL COMMANDS:
---------------
# Check strongSwan status
sudo strongswan status

# View IPSec configuration
sudo cat /etc/strongswan/ipsec.conf

# View IPSec secrets
sudo cat /etc/strongswan/ipsec.secrets

# Restart strongSwan
sudo systemctl restart strongswan

# Check logs
sudo journalctl -u strongswan -f

# Test connectivity to AWS
ping 10.0.1.10

CONFIGURATION FILES:
-------------------
/etc/strongswan/ipsec.conf    - Main configuration
/etc/strongswan/ipsec.secrets - Pre-shared keys
/root/configure-vpn.sh        - Setup script (edit this!)
/var/log/user-data.log        - Installation log

EOF

# Start and enable strongSwan
echo "Starting strongSwan..."
systemctl start strongswan
systemctl enable strongswan

echo "==================================="
echo "✓ VPN Gateway setup complete!"
echo "==================================="
echo "See /root/vpn-gateway-info.txt for next steps"
"""

vpn_gateway_instance = aws.ec2.Instance(
    "onprem-vpn-gateway",
    instance_type=instance_type,  # t2.micro (FREE in most regions)
    ami=ami.id,
    subnet_id=subnet.id,
    vpc_security_group_ids=[security_group.id],
    user_data=user_data_script,
    associate_public_ip_address=True,
    source_dest_check=False,  # Important for VPN routing
    tags={**common_tags, "Name": f"onprem-vpn-gateway-{stack_name}"},
)

# ==========================================
# Test Instance (Optional - for connectivity testing)
# ==========================================

test_instance = aws.ec2.Instance(
    "onprem-test-instance",
    instance_type=instance_type,  # t2.micro (FREE in most regions)
    ami=ami.id,
    subnet_id=subnet.id,
    vpc_security_group_ids=[security_group.id],
    associate_public_ip_address=True,
    tags={**common_tags, "Name": f"onprem-test-{stack_name}"},
)

# ==========================================
# Outputs
# ==========================================

pulumi.export("vpc_id", vpc.id)
pulumi.export("vpc_cidr", vpc.cidr_block)
pulumi.export("subnet_id", subnet.id)
pulumi.export("subnet_cidr", subnet.cidr_block)

# VPN Gateway Instance
pulumi.export("vpn_gateway_instance_id", vpn_gateway_instance.id)
pulumi.export("vpn_gateway_public_ip", vpn_gateway_instance.public_ip)
pulumi.export("vpn_gateway_private_ip", vpn_gateway_instance.private_ip)

# Test Instance
pulumi.export("test_instance_id", test_instance.id)
pulumi.export("test_instance_public_ip", test_instance.public_ip)
pulumi.export("test_instance_private_ip", test_instance.private_ip)

# Important for AWS-side configuration
pulumi.export("customer_gateway_ip", vpn_gateway_instance.public_ip)
pulumi.export("customer_gateway_bgp_asn", 65000)

# Instructions
pulumi.export("next_steps",
    "✓ On-Premise network created! "
    "Next: Deploy aws-vpc stack using this stack's 'customer_gateway_ip' output. "
    f"Command: pulumi config set customer_gateway_ip $(pulumi stack output customer_gateway_ip -s onprem-{stack_name})"
)

pulumi.export("ssh_command",
    vpn_gateway_instance.public_ip.apply(
        lambda ip: f"ssh -i your-key.pem ec2-user@{ip}"
    )
)