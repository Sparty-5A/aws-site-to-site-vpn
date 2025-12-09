# 🚀 Deployment Guide: AWS Site-to-Site VPN

Complete step-by-step deployment instructions for the hybrid cloud VPN implementation.

---

## 📋 Table of Contents

1. [Prerequisites](#prerequisites)
2. [Pre-Deployment Checklist](#pre-deployment-checklist)
3. [Deployment Steps](#deployment-steps)
4. [Post-Deployment Configuration](#post-deployment-configuration)
5. [Verification](#verification)
6. [Troubleshooting](#troubleshooting)
7. [Cleanup](#cleanup)

---

## ✅ Prerequisites

### Required Tools

- **Python 3.12+**
  ```bash
  python --version
  # Should show: Python 3.12.x or higher
  ```

- **Pulumi CLI**
  ```bash
  pulumi version
  # Should show: v3.x.x or higher
  
  # If not installed:
  curl -fsSL https://get.pulumi.com | sh
  ```

- **AWS CLI** (optional but recommended)
  ```bash
  aws --version
  # Should show: aws-cli/2.x.x or higher
  
  # If not installed:
  pip install awscli
  ```

### AWS Account Setup

1. **AWS Account** with appropriate permissions
2. **AWS Credentials** configured
   ```bash
   aws configure
   # Enter your Access Key ID
   # Enter your Secret Access Key
   # Default region: us-east-1
   # Default output format: json
   ```

3. **Verify credentials**
   ```bash
   aws sts get-caller-identity
   # Should show your account details
   ```

### Cost Awareness

- **VPN Connection:** ~$0.05/hour (~$0.20 for 4 hours)
- **EC2 Instances:** Free tier eligible (t2.micro in us-east-1)
- **Data Transfer:** Minimal for testing (~$0.02)
- **Total:** ~$0.22 for 4-hour test

**Important:** Remember to destroy resources after testing!

---

## 📝 Pre-Deployment Checklist

Before deploying, verify:

- [ ] Python 3.12+ installed
- [ ] Pulumi CLI installed and logged in (`pulumi login`)
- [ ] AWS credentials configured
- [ ] AWS CLI working (optional)
- [ ] Project structure organized:
  ```
  aws_site_to_site_vpn/
  ├── aws_stack/
  │   ├── __main__.py
  │   ├── vpc.py
  │   ├── networking.py
  │   ├── vpn.py
  │   └── Pulumi.yaml
  └── onprem_stack/
      ├── __main__.py
      ├── vpc.py
      ├── networking.py
      └── Pulumi.yaml
  ```
- [ ] Dependencies installed: `pip install pulumi pulumi-aws`

---

## 🚀 Deployment Steps

### Phase 1: Deploy On-Premises Stack

**Estimated time:** 5-7 minutes

#### Step 1.1: Navigate to On-Prem Stack

```bash
cd ~/AWS_cloud/aws_site_to_site_vpn/onprem_stack
```

#### Step 1.2: Initialize Pulumi Stack

```bash
# Initialize new stack
pulumi stack init onprem-aws

# Verify stack is selected
pulumi stack ls
# Should show: onprem-aws *
```

#### Step 1.3: Configure Stack

```bash
# Set VPC CIDR (must be different from AWS!)
pulumi config set vpc_cidr 10.10.0.0/16

# Set subnet CIDR
pulumi config set subnet_cidr 10.10.1.0/24

# Set AWS region
pulumi config set aws:region us-east-1

# Optional: Set instance type (default: t2.micro)
pulumi config set instance_type t2.micro
```

#### Step 1.4: Preview Deployment

```bash
# Preview what will be created
pulumi preview

# Expected resources:
# + 8 resources to create
#   - VPC
#   - Internet Gateway
#   - Subnet
#   - Route Table
#   - Security Group
#   - 2 EC2 Instances (VPN gateway + test)
#   - Route Table Association
```

#### Step 1.5: Deploy

```bash
# Deploy the stack
pulumi up

# Review changes
# Type "yes" to proceed

# Wait for deployment (5-7 minutes)
```

#### Step 1.6: Capture Customer Gateway IP

```bash
# Export customer gateway IP for AWS stack
export CUSTOMER_IP=$(pulumi stack output customer_gateway_ip)

# Verify it's set
echo $CUSTOMER_IP
# Should show: X.X.X.X (public IP)

# Save for later use
echo $CUSTOMER_IP > ../customer_gateway_ip.txt
```

**Checkpoint:** On-premises environment is now running! ✅

---

### Phase 2: Deploy AWS Stack

**Estimated time:** 5-7 minutes

#### Step 2.1: Navigate to AWS Stack

```bash
cd ../aws_stack
```

#### Step 2.2: Initialize Pulumi Stack

```bash
# Initialize new stack
pulumi stack init aws-vpn-aws

# Verify stack is selected
pulumi stack ls
# Should show: aws-vpn-aws *
```

#### Step 2.3: Configure Stack

```bash
# Set VPC CIDR (must be different from on-prem!)
pulumi config set vpc_cidr 10.0.0.0/16

# Set customer gateway IP (from on-prem stack)
pulumi config set customer_gateway_ip $CUSTOMER_IP
# Or manually: pulumi config set customer_gateway_ip X.X.X.X

# Set BGP ASN
pulumi config set customer_bgp_asn 65000

# Enable BGP routing
pulumi config set vpn_use_bgp true

# Enable test instance
pulumi config set enable_test_instance true

# Set AWS region
pulumi config set aws:region us-east-1

# Optional: Set instance type
pulumi config set instance_type t2.micro
```

#### Step 2.4: Preview Deployment

```bash
# Preview what will be created
pulumi preview

# Expected resources:
# + 10 resources to create
#   - VPC
#   - Internet Gateway
#   - Subnet
#   - Route Table
#   - Security Group
#   - VPN Gateway
#   - Customer Gateway
#   - VPN Connection
#   - Route Propagation
#   - EC2 Instance (test)
```

#### Step 2.5: Deploy

```bash
# Deploy the stack
pulumi up

# Review changes
# Type "yes" to proceed

# Wait for deployment (5-7 minutes)
```

#### Step 2.6: Capture VPN Tunnel Details

```bash
# View all outputs
pulumi stack output

# Save tunnel details for strongSwan configuration
pulumi stack output vpn_tunnel1_address > tunnel1_address.txt
pulumi stack output vpn_tunnel1_preshared_key > tunnel1_psk.txt
pulumi stack output vpn_tunnel2_address > tunnel2_address.txt
pulumi stack output vpn_tunnel2_preshared_key > tunnel2_psk.txt
```

**Checkpoint:** AWS VPN infrastructure is now running! ✅

**Note:** VPN tunnels will show "Down" until strongSwan is configured. This is expected!

---

### Phase 3: Configure strongSwan (On-Premises)

**Estimated time:** 10-15 minutes

#### Step 3.1: SSH to On-Premises VPN Gateway

```bash
# Get the public IP
cd ../onprem_stack
ONPREM_IP=$(pulumi stack output vpn_gateway_public_ip)

# SSH to the instance
ssh -i your-key.pem ec2-user@$ONPREM_IP
```

**Note:** If you don't have a key pair:
1. Create one in AWS Console
2. Download the .pem file
3. Set permissions: `chmod 400 your-key.pem`

#### Step 3.2: Verify strongSwan Installation

```bash
# Check strongSwan is installed
sudo strongswan version
# Should show: Linux strongSwan U5.x.x

# Check service status
sudo systemctl status strongswan
# Should show: active (running)
```

#### Step 3.3: Configure Tunnel 1

```bash
# Get AWS VPN details from AWS stack outputs
# (Get these from your local terminal, not the SSH session)

# Edit strongSwan configuration
sudo vim /etc/strongswan/ipsec.conf
```

Add tunnel configuration:
```
conn aws-vpn-tunnel1
    auto=start
    left=%defaultroute
    leftid=<CUSTOMER_GATEWAY_PUBLIC_IP>
    leftsubnet=10.10.0.0/16
    right=<AWS_TUNNEL1_ADDRESS>
    rightsubnet=10.0.0.0/16
    ike=aes256-sha256-modp2048!
    esp=aes256-sha256-modp2048!
    keyingtries=%forever
    ikelifetime=8h
    lifetime=1h
    dpddelay=10s
    dpdtimeout=30s
    dpdaction=restart
    authby=secret
    type=tunnel
```

Replace:
- `<CUSTOMER_GATEWAY_PUBLIC_IP>` with your on-prem public IP
- `<AWS_TUNNEL1_ADDRESS>` with tunnel 1 address from AWS

#### Step 3.4: Add Pre-Shared Key

```bash
# Edit secrets file
sudo vim /etc/strongswan/ipsec.secrets
```

Add:
```
<CUSTOMER_GATEWAY_PUBLIC_IP> <AWS_TUNNEL1_ADDRESS> : PSK "<TUNNEL1_PSK>"
```

Replace:
- `<CUSTOMER_GATEWAY_PUBLIC_IP>` with your on-prem public IP
- `<AWS_TUNNEL1_ADDRESS>` with tunnel 1 address
- `<TUNNEL1_PSK>` with pre-shared key from AWS

#### Step 3.5: Restart strongSwan

```bash
# Restart service
sudo systemctl restart strongswan

# Check status
sudo systemctl status strongswan

# View logs
sudo journalctl -u strongswan -f
# Watch for: "CHILD_SA established"
```

#### Step 3.6: Verify Tunnel is UP

```bash
# Check strongSwan status
sudo strongswan status

# Expected output:
# Security Associations (1 up, 0 connecting):
#   aws-vpn-tunnel1[1]: ESTABLISHED
```

**Checkpoint:** VPN Tunnel 1 is now UP! ✅

---

## ✅ Post-Deployment Configuration

### Enable Route Propagation (Already Done)

The AWS stack automatically enables route propagation. Verify:

```bash
cd ../aws_stack
pulumi stack output | grep propagation
# Should show: route propagation enabled
```

### Verify BGP Session

In AWS Console:
1. Go to **VPC** → **Site-to-Site VPN Connections**
2. Select your VPN connection
3. Click **Tunnel Details** tab
4. Both tunnels should show:
   - **Status:** UP
   - **BGP Status:** UP

---

## 🧪 Verification

### Test 1: Ping from AWS to On-Prem

```bash
# Get AWS test instance IP
cd ~/AWS_cloud/aws_site_to_site_vpn/aws_stack
AWS_TEST_IP=$(pulumi stack output test_instance_public_ip)

# SSH to AWS test instance
ssh -i your-key.pem ec2-user@$AWS_TEST_IP

# Ping on-prem VPN gateway
ping 10.10.1.10
# Expected: Success (replies from 10.10.1.10)

# Ping on-prem test instance
ping 10.10.1.20
# Expected: Success

# Traceroute
traceroute 10.10.1.10
# Should show: path through VPN gateway
```

### Test 2: Ping from On-Prem to AWS

```bash
# SSH to on-prem test instance
cd ../onprem_stack
ONPREM_TEST_IP=$(pulumi stack output test_instance_public_ip)
ssh -i your-key.pem ec2-user@$ONPREM_TEST_IP

# Ping AWS test instance
ping 10.0.1.10
# Expected: Success

# Traceroute
traceroute 10.0.1.10
# Should show: path through VPN gateway
```

### Test 3: Verify Routes

**On AWS instance:**
```bash
# View route table
ip route

# Should see:
# 10.10.0.0/16 via <vpn-gateway> (propagated)
```

**On On-Prem instance:**
```bash
# View route table
ip route

# Should see:
# 10.0.0.0/16 via 10.10.1.10 (VPN gateway)
```

### Test 4: Check VPN Status in AWS Console

1. Go to **VPC** → **Site-to-Site VPN Connections**
2. Select your VPN
3. **Tunnel Details** tab should show:
   - Tunnel 1: **UP**
   - Tunnel 2: **UP** (if configured)
   - BGP Status: **UP**

---

## 🆘 Troubleshooting

### VPN Tunnel Shows "Down"

**Possible causes:**
1. strongSwan not configured yet → Configure strongSwan
2. Wrong pre-shared key → Check `ipsec.secrets`
3. Incorrect tunnel IP → Check `ipsec.conf`
4. Security group blocking → Check ports 500, 4500, ESP

**Debug:**
```bash
# Check strongSwan logs
sudo journalctl -u strongswan -f

# Check IPSec status
sudo strongswan statusall

# Test connectivity to AWS endpoint
ping <AWS_TUNNEL1_ADDRESS>
```

### Can't Ping Across VPN

**Possible causes:**
1. Tunnel not UP → Fix tunnel first
2. Security groups → Check ingress rules
3. Route tables → Verify routes exist
4. Source/dest check → Should be disabled on VPN gateway

**Debug:**
```bash
# Check routes
ip route | grep 10.

# Check security groups (AWS CLI)
aws ec2 describe-security-groups --group-ids <sg-id>

# Verify source/dest check (on VPN gateway)
aws ec2 describe-instance-attribute \
  --instance-id <instance-id> \
  --attribute sourceDestCheck
# Should show: "Value": false
```

### BGP Not Establishing

**Possible causes:**
1. Wrong ASN → Verify customer_bgp_asn = 65000
2. Tunnel not UP → Fix tunnel first
3. BGP not configured in strongSwan → Check ipsec.conf

**Debug:**
```bash
# In AWS Console, check BGP status
# VPC → VPN Connections → Tunnel Details → BGP Status

# On strongSwan side, check logs
sudo journalctl -u strongswan | grep -i bgp
```

---

## 🧹 Cleanup

### Destroy Resources (Important!)

**To avoid ongoing costs, destroy resources when done testing:**

#### Step 1: Destroy AWS Stack

```bash
cd ~/AWS_cloud/aws_site_to_site_vpn/aws_stack

# Destroy all resources
pulumi destroy

# Type "yes" to confirm

# Wait for destruction (3-5 minutes)
```

#### Step 2: Destroy On-Prem Stack

```bash
cd ../onprem_stack

# Destroy all resources
pulumi destroy

# Type "yes" to confirm

# Wait for destruction (3-5 minutes)
```

#### Step 3: Verify Cleanup

```bash
# Check AWS Console
# VPC → VPCs should not show your VPCs
# EC2 → Instances should not show your instances

# Or via CLI:
aws ec2 describe-vpcs | grep "10.0.0.0\|10.10.0.0"
# Should return: nothing
```

#### Step 4: Remove Pulumi Stacks (Optional)

```bash
# Remove stacks from Pulumi backend
cd aws_stack
pulumi stack rm aws-vpn-aws

cd ../onprem_stack
pulumi stack rm onprem-aws
```

---

## 📊 Deployment Summary

### Timeline

| Phase | Duration | Status |
|-------|----------|--------|
| **Phase 1:** On-Prem Stack | 5-7 min | ✅ |
| **Phase 2:** AWS Stack | 5-7 min | ✅ |
| **Phase 3:** strongSwan Config | 10-15 min | ✅ |
| **Verification:** Testing | 5 min | ✅ |
| **Total:** | ~30 minutes | ✅ |

### Resources Created

**On-Premises Stack:**
- 1 VPC (10.10.0.0/16)
- 1 Subnet
- 1 Internet Gateway
- 1 Route Table
- 1 Security Group
- 2 EC2 Instances (VPN gateway + test)

**AWS Stack:**
- 1 VPC (10.0.0.0/16)
- 1 Subnet
- 1 Internet Gateway
- 1 Route Table
- 1 Security Group
- 1 VPN Gateway
- 1 Customer Gateway
- 1 VPN Connection (2 tunnels)
- 1 EC2 Instance (test)

**Total:** ~18 AWS resources

---

## 🎯 Next Steps

After successful deployment:

1. **Experiment** - Try different network configurations
2. **Document** - Take screenshots for portfolio
3. **Test Failover** - Disable tunnel 1, verify failover to tunnel 2
4. **Monitor** - Check AWS CloudWatch metrics
5. **Learn** - Explore VPN Gateway features
6. **Cleanup** - Remember to destroy resources!

---

## 📚 Additional Resources

- [AWS VPN Monitoring](https://docs.aws.amazon.com/vpn/latest/s2svpn/monitoring-overview-vpn.html)
- [strongSwan Configuration](https://docs.strongswan.org/docs/5.9/config/IKEv2.html)
- [BGP Routing](https://docs.aws.amazon.com/vpn/latest/s2svpn/VPNRoutingTypes.html)
- [Pulumi AWS Examples](https://github.com/pulumi/examples/tree/master/aws-py-vpc)

---

**Happy VPN Building!** 🚀

**Remember:** Always destroy resources after testing to avoid unnecessary costs!
