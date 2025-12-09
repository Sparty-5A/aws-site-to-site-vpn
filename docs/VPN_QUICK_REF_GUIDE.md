# ⚡ Quick Reference: Deploy Two-VPC VPN

## 🎯 What You Need First

### **1. Create Pulumi.yaml files:**

```bash
# For pulumi-onprem
cat > ~/Cloud_Networking_Lab/pulumi-onprem/Pulumi.yaml << 'EOF'
name: onprem-simulator
runtime: python
description: On-premise network simulator for VPN testing
EOF

# For pulumi-aws
cat > ~/Cloud_Networking_Lab/pulumi-aws/Pulumi.yaml << 'EOF'
name: aws-vpn
runtime: python
description: AWS VPC with VPN connection
EOF
```

✅ **Done! These files work for BOTH LocalStack and AWS**

---

## 🐳 LocalStack Deployment (FREE)

```bash
# Start LocalStack
docker run -d --name localstack -p 4566:4566 localstack/localstack

# Set environment
export AWS_ACCESS_KEY_ID=test
export AWS_SECRET_ACCESS_KEY=test
export AWS_DEFAULT_REGION=us-east-1
export AWS_ENDPOINT_URL=http://localhost:4566

# Deploy on-premise VPC
cd ~/Cloud_Networking_Lab/pulumi-onprem
pulumi stack init onprem-local
pulumi config set vpc_cidr 10.10.0.0/16
pulumi config set subnet_cidr 10.10.1.0/24
pulumi up
export CUSTOMER_IP=$(pulumi stack output customer_gateway_ip)

# Deploy AWS VPC
cd ~/Cloud_Networking_Lab/pulumi-aws
pulumi stack init aws-vpn-local
pulumi config set vpc_cidr 10.0.0.0/16
pulumi config set customer_gateway_ip $CUSTOMER_IP
pulumi config set customer_bgp_asn 65000
pulumi config set vpn_use_bgp true
pulumi config set enable_test_instance true
pulumi up

# View outputs
pulumi stack output
```

**Result:** Resources created, but no real VPN tunnels

---

## ☁️ AWS Deployment (~$0.20 for 4 hours)

```bash
# Deploy on-premise VPC
cd ~/Cloud_Networking_Lab/pulumi-onprem
pulumi stack init onprem-aws
pulumi config set vpc_cidr 10.10.0.0/16
pulumi config set subnet_cidr 10.10.1.0/24
pulumi config set aws:region us-east-1
pulumi up
export CUSTOMER_IP=$(pulumi stack output customer_gateway_ip)

# Deploy AWS VPC
cd ~/Cloud_Networking_Lab/pulumi-aws
pulumi stack init aws-vpn-aws
pulumi config set vpc_cidr 10.0.0.0/16
pulumi config set customer_gateway_ip $CUSTOMER_IP
pulumi config set customer_bgp_asn 65000
pulumi config set vpn_use_bgp true
pulumi config set enable_test_instance true
pulumi config set aws:region us-east-1
pulumi up

# View outputs
pulumi stack output
```

**Result:** Real VPN tunnels, can test connectivity

---

## 🧹 Cleanup

### **LocalStack:**
```bash
cd ~/Cloud_Networking_Lab/pulumi-aws
pulumi destroy

cd ~/Cloud_Networking_Lab/pulumi-onprem
pulumi destroy

docker stop localstack
docker rm localstack
```

### **AWS:**
```bash
cd ~/Cloud_Networking_Lab/pulumi-aws
pulumi destroy

cd ~/Cloud_Networking_Lab/pulumi-onprem
pulumi destroy
```

---

## 📊 Quick Comparison

| | LocalStack | AWS |
|---|---|---|
| **Cost** | FREE | ~$0.05/hr |
| **Setup** | `Pulumi.yaml` + env vars | `Pulumi.yaml` + AWS creds |
| **Stack names** | `onprem-local`, `aws-vpn-local` | `onprem-aws`, `aws-vpn-aws` |
| **Real VPN** | ❌ No | ✅ Yes |
| **SSH access** | ❌ No | ✅ Yes |
| **Testing** | Code validation | Full connectivity |

---

## ✅ Answer to Your Question

**Do you need Pulumi.yaml configured for LocalStack?**

**No special configuration needed!** The same simple `Pulumi.yaml` works for both:

```yaml
name: onprem-simulator  # or aws-vpn
runtime: python
description: Description here
```

The difference is:
- **LocalStack:** Use environment variables (`AWS_ENDPOINT_URL`, test credentials)
- **AWS:** Use real AWS credentials and specify region in config

The `Pulumi.yaml` file itself is **identical** for both! 🎉

---

## 🎯 Your Next Step

Since you already have the code in place, just:

1. **Create the two Pulumi.yaml files** (use commands at top)
2. **Choose LocalStack or AWS**
3. **Copy-paste the appropriate commands** above
4. **Done!**

Ready to go! 🚀