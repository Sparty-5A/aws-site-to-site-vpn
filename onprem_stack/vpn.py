"""
VPN module for AWS Cloud Networking Lab.

Provides functions to create site-to-site VPN connections with BGP support.
Based on: https://www.packetswitch.co.uk/aws-site-to-site-vpn/
"""

from typing import Optional, List

import pulumi_aws as aws
import pulumi


def create_vpn_gateway(
    name: str,
    vpc_id: pulumi.Input[str],
    amazon_side_asn: Optional[int] = None,
    tags: Optional[dict] = None,
) -> aws.ec2.VpnGateway:
    """
    Create a Virtual Private Gateway (VGW) attached to a VPC.

    The VGW is the AWS-side endpoint for the VPN connection. It's a logical,
    redundant resource that serves as the target in route tables for traffic
    destined to your on-premise network.

    Args:
        name: Resource name
        vpc_id: VPC ID to attach to
        amazon_side_asn: Amazon side BGP ASN (default: AWS assigns a private ASN)
        tags: Additional tags

    Returns:
        aws.ec2.VpnGateway: The VPN gateway

    Tutorial Reference:
        - VGW is attached to VPC
        - Acts as routing target for on-premise traffic
        - AWS automatically manages redundancy across AZs
    """
    if tags is None:
        tags = {}

    vgw_args = {"vpc_id": vpc_id, "tags": {"Name": name, **tags}}

    if amazon_side_asn:
        vgw_args["amazon_side_asn"] = amazon_side_asn

    vpn_gateway = aws.ec2.VpnGateway(name, **vgw_args)

    pulumi.log.info(f"Creating VPN Gateway: {name}")

    return vpn_gateway


def create_customer_gateway(
    name: str,
    ip_address: str,
    bgp_asn: int = 65000,
    device_name: Optional[str] = None,
    tags: Optional[dict] = None,
) -> aws.ec2.CustomerGateway:
    """
    Create a Customer Gateway (CGW) representing your on-premise VPN device.

    The CGW is a placeholder object in AWS that stores information about your
    on-premise device, most importantly its public IP address. This represents
    your firewall, router, or VPN concentrator at your site.

    Args:
        name: Resource name
        ip_address: Public IP of customer gateway device
        bgp_asn: BGP ASN for customer side (default: 65000, private ASN range: 64512-65534)
        device_name: Optional device name (e.g., "Palo Alto PA-440")
        tags: Additional tags

    Returns:
        aws.ec2.CustomerGateway: The customer gateway

    Tutorial Reference:
        - Represents your on-premise VPN device
        - Must have public IP address
        - Private ASN range: 64512-65534 for most setups
    """
    if tags is None:
        tags = {}

    cgw_args = {
        "bgp_asn": bgp_asn,
        "ip_address": ip_address,
        "type": "ipsec.1",  # Only supported type
        "tags": {"Name": name, **tags},
    }

    if device_name:
        cgw_args["device_name"] = device_name

    customer_gateway = aws.ec2.CustomerGateway(name, **cgw_args)

    pulumi.log.info(f"Creating Customer Gateway: {name} at {ip_address}")

    return customer_gateway


def create_vpn_connection(
    name: str,
    vpn_gateway_id: pulumi.Input[str],
    customer_gateway_id: pulumi.Input[str],
    type: str = "ipsec.1",
    static_routes_only: bool = False,
    tunnel1_inside_cidr: Optional[str] = None,
    tunnel2_inside_cidr: Optional[str] = None,
    tunnel1_preshared_key: Optional[str] = None,
    tunnel2_preshared_key: Optional[str] = None,
    local_ipv4_network_cidr: Optional[str] = None,
    remote_ipv4_network_cidr: Optional[str] = None,
    tags: Optional[dict] = None,
) -> aws.ec2.VpnConnection:
    """
    Create a Site-to-Site VPN connection between VGW and CGW.

    AWS automatically creates TWO VPN tunnels for high availability. Each tunnel
    terminates on separate, redundant endpoints in different Availability Zones.

    Routing Options:
        - Static (static_routes_only=True): Manually configure routes
        - BGP (static_routes_only=False): Routes exchanged dynamically via BGP

    Args:
        name: Resource name
        vpn_gateway_id: Virtual Private Gateway ID
        customer_gateway_id: Customer Gateway ID
        type: Connection type (always "ipsec.1")
        static_routes_only: Use static routes (False = BGP recommended)
        tunnel1_inside_cidr: Inside CIDR for tunnel 1 (e.g., "169.254.0.0/30")
        tunnel2_inside_cidr: Inside CIDR for tunnel 2 (e.g., "169.254.0.4/30")
        tunnel1_preshared_key: Pre-shared key for tunnel 1 (leave None for AWS to generate)
        tunnel2_preshared_key: Pre-shared key for tunnel 2 (leave None for AWS to generate)
        local_ipv4_network_cidr: Local (AWS) network CIDR (default: 0.0.0.0/0)
        remote_ipv4_network_cidr: Remote (on-prem) network CIDR (default: 0.0.0.0/0)
        tags: Additional tags

    Returns:
        aws.ec2.VpnConnection: The VPN connection

    Tutorial Reference:
        - AWS creates 2 tunnels automatically for HA
        - Tunnel inside IPs must be from 169.254.0.0/16
        - Each tunnel needs /30 CIDR
        - BGP recommended over static routes
        - AWS generates PSKs if not provided

    Notes:
        - Static routing: Only one tunnel active at a time
        - BGP routing: Both tunnels active with automatic failover
        - Cost: ~$0.05/hour per VPN connection
    """
    if tags is None:
        tags = {}

    vpn_args = {
        "vpn_gateway_id": vpn_gateway_id,
        "customer_gateway_id": customer_gateway_id,
        "type": type,
        "static_routes_only": static_routes_only,
        "tags": {"Name": name, **tags},
    }

    # Optional tunnel configuration
    if tunnel1_inside_cidr:
        vpn_args["tunnel1_inside_cidr"] = tunnel1_inside_cidr
    if tunnel2_inside_cidr:
        vpn_args["tunnel2_inside_cidr"] = tunnel2_inside_cidr
    if tunnel1_preshared_key:
        vpn_args["tunnel1_preshared_key"] = tunnel1_preshared_key
    if tunnel2_preshared_key:
        vpn_args["tunnel2_preshared_key"] = tunnel2_preshared_key
    if local_ipv4_network_cidr:
        vpn_args["local_ipv4_network_cidr"] = local_ipv4_network_cidr
    if remote_ipv4_network_cidr:
        vpn_args["remote_ipv4_network_cidr"] = remote_ipv4_network_cidr

    vpn_connection = aws.ec2.VpnConnection(name, **vpn_args)

    pulumi.log.info(f"Creating VPN Connection: {name} (BGP: {not static_routes_only})")

    return vpn_connection


def create_vpn_connection_route(
    name: str,
    vpn_connection_id: pulumi.Input[str],
    destination_cidr_block: str
) -> aws.ec2.VpnConnectionRoute:
    """
    Create a static route for VPN connection.

    Only used when static_routes_only=True on VPN connection.
    With BGP, routes are learned automatically.

    Args:
        name: Resource name
        vpn_connection_id: VPN connection ID
        destination_cidr_block: Destination CIDR for route (e.g., "10.10.0.0/24")

    Returns:
        aws.ec2.VpnConnectionRoute: The VPN route

    Tutorial Reference:
        - Only needed for static routing
        - Specifies on-premise networks reachable via VPN
        - BGP routing exchanges this automatically
    """
    vpn_route = aws.ec2.VpnConnectionRoute(
        name,
        vpn_connection_id=vpn_connection_id,
        destination_cidr_block=destination_cidr_block
    )

    pulumi.log.info(f"Creating static VPN route: {destination_cidr_block}")

    return vpn_route


def enable_vgw_route_propagation(
    name: str,
    route_table_id: pulumi.Input[str],
    vpn_gateway_id: pulumi.Input[str],
) -> aws.ec2.VpnGatewayRoutePropagation:
    """
    Enable automatic route propagation from VGW to route table.

    When enabled, AWS automatically adds routes for your VPN connection to the
    route table. This means you don't need to manually add static routes for
    your on-premise networks. The routes will show "Propagated: Yes" in the
    route table.

    This is the recommended approach as it simplifies management and ensures
    routes stay in sync with your VPN configuration.

    Args:
        name: Resource name
        route_table_id: Route table ID to enable propagation on
        vpn_gateway_id: VPN Gateway ID to propagate routes from

    Returns:
        aws.ec2.VpnGatewayRoutePropagation: The propagation configuration

    Tutorial Reference:
        - Automatically adds VPN routes to route table
        - Routes show "Propagated: Yes" in AWS console
        - Recommended over manual static routes
        - Routes from both static and BGP VPN connections

    Example:
        If your VPN connection has on-prem network 10.10.0.0/24,
        this route will automatically appear in the route table
        pointing to the VGW.
    """
    route_propagation = aws.ec2.VpnGatewayRoutePropagation(
        name,
        vpn_gateway_id=vpn_gateway_id,
        route_table_id=route_table_id,
    )

    pulumi.log.info(f"Enabling VGW route propagation on route table: {name}")

    return route_propagation


def create_vpn_gateway_attachment(
    name: str,
    vpc_id: pulumi.Input[str],
    vpn_gateway_id: pulumi.Input[str],
) -> aws.ec2.VpnGatewayAttachment:
    """
    Explicitly attach VPN Gateway to VPC.

    Note: If you create VpnGateway with vpc_id parameter, attachment is automatic.
    This function is only needed if you create the VGW without vpc_id and want to
    attach it later, or if you need to manage the attachment lifecycle separately.

    Args:
        name: Resource name
        vpc_id: VPC ID to attach to
        vpn_gateway_id: VPN Gateway ID to attach

    Returns:
        aws.ec2.VpnGatewayAttachment: The attachment
    """
    attachment = aws.ec2.VpnGatewayAttachment(
        name,
        vpc_id=vpc_id,
        vpn_gateway_id=vpn_gateway_id,
    )

    pulumi.log.info(f"Attaching VPN Gateway to VPC: {name}")

    return attachment


def create_complete_vpn_setup(
    name_prefix: str,
    vpc_id: pulumi.Input[str],
    customer_gateway_ip: str,
    customer_bgp_asn: int = 65000,
    amazon_side_asn: Optional[int] = None,
    use_bgp: bool = True,
    on_premise_cidrs: Optional[List[str]] = None,
    tunnel1_inside_cidr: str = "169.254.0.0/30",
    tunnel2_inside_cidr: str = "169.254.0.4/30",
    tags: Optional[dict] = None,
) -> dict:
    """
    Create a complete Site-to-Site VPN setup with all components.

    This is a convenience function that creates:
        1. Virtual Private Gateway (VGW)
        2. Customer Gateway (CGW)
        3. VPN Connection with 2 tunnels
        4. (Optional) Static routes if not using BGP

    Returns all created resources for further configuration.

    Args:
        name_prefix: Prefix for all resource names
        vpc_id: VPC ID to attach VPN to
        customer_gateway_ip: Public IP of your on-premise device
        customer_bgp_asn: BGP ASN for customer side (default: 65000)
        amazon_side_asn: Amazon side BGP ASN (optional)
        use_bgp: Use BGP routing (recommended, default: True)
        on_premise_cidrs: List of on-premise CIDRs (for static routes only)
        tunnel1_inside_cidr: Tunnel 1 inside CIDR
        tunnel2_inside_cidr: Tunnel 2 inside CIDR
        tags: Additional tags for all resources

    Returns:
        dict: Dictionary containing all created resources:
            - vpn_gateway: VPN Gateway resource
            - customer_gateway: Customer Gateway resource
            - vpn_connection: VPN Connection resource
            - static_routes: List of static routes (if using static routing)

    Example:
        vpn_setup = create_complete_vpn_setup(
            name_prefix="lab",
            vpc_id=vpc.id,
            customer_gateway_ip="203.0.113.50",
            use_bgp=True,
        )

        # Access components
        vgw = vpn_setup["vpn_gateway"]
        cgw = vpn_setup["customer_gateway"]
        vpn = vpn_setup["vpn_connection"]
    """
    if tags is None:
        tags = {}

    # 1. Create Virtual Private Gateway
    vpn_gateway = create_vpn_gateway(
        name=f"{name_prefix}-vgw",
        vpc_id=vpc_id,
        amazon_side_asn=amazon_side_asn,
        tags=tags,
    )

    # 2. Create Customer Gateway
    customer_gateway = create_customer_gateway(
        name=f"{name_prefix}-cgw",
        ip_address=customer_gateway_ip,
        bgp_asn=customer_bgp_asn,
        device_name=tags.get("device_name"),
        tags=tags,
    )

    # 3. Create VPN Connection
    vpn_connection = create_vpn_connection(
        name=f"{name_prefix}-vpn",
        vpn_gateway_id=vpn_gateway.id,
        customer_gateway_id=customer_gateway.id,
        static_routes_only=not use_bgp,
        tunnel1_inside_cidr=tunnel1_inside_cidr,
        tunnel2_inside_cidr=tunnel2_inside_cidr,
        tags=tags,
    )

    # 4. Create static routes if not using BGP
    static_routes = []
    if not use_bgp and on_premise_cidrs:
        for i, cidr in enumerate(on_premise_cidrs):
            route = create_vpn_connection_route(
                name=f"{name_prefix}-vpn-route-{i}",
                vpn_connection_id=vpn_connection.id,
                destination_cidr_block=cidr,
            )
            static_routes.append(route)

    pulumi.log.info(
        f"Complete VPN setup created: {name_prefix} "
        f"(BGP: {use_bgp}, Tunnels: 2)"
    )

    return {
        "vpn_gateway": vpn_gateway,
        "customer_gateway": customer_gateway,
        "vpn_connection": vpn_connection,
        "static_routes": static_routes,
    }