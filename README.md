# VPNServices

VPNServices runs two independent VPN services on a Linux VPS using Docker
Compose: Headscale for managing a private network of devices, and AmneziaWG
for a traditional client-to-server VPN that routes Internet traffic through
the VPS.

## Headscale and Tailscale

[Headscale](https://headscale.net/) is a self-hosted coordination server for
[Tailscale](https://tailscale.com/). Install Tailscale clients on your devices
and enroll them with Headscale to connect them in a private network. The VPS
host can also be enrolled for remote SSH access and private GitHub Actions
deployments. Optionally, it can act as an exit node, routing participating
clients' Internet traffic through the VPS.

Headscale coordinates connections; it does not automatically enroll the VPS
host as a device. Connections may use public DERP relays when direct connections
are unavailable.

## AmneziaVPN and AmneziaWG

[AmneziaVPN](https://amnezia.org/) is a VPN client that supports several VPN
protocols. This project provides **AmneziaWG**, an AmneziaVPN-compatible
protocol based on WireGuard, for routing IPv4 Internet traffic through the VPS.
It uses the community-maintained
[docker-amneziawg](https://github.com/AYastrebov/docker-amneziawg/tree/v3.1.20260812)
image, not the AmneziaVPN app's server installer, and does not provide the
app's other protocols. AmneziaVPN clients import a separate configuration for
each device; they do not enroll in Headscale.

The supplied AmneziaWG configuration does **not** tunnel IPv6. IPv6 traffic
can bypass the VPN, so an IPv4 address check alone does not establish
full-tunnel coverage.

## Deployment

See [DEPLOYMENT.md](DEPLOYMENT.md) for prerequisites, GitHub Actions and manual
deployment, client setup, private SSH, exit-node configuration, and operations.
The Headscale container and reverse proxy setup is community-supported rather
than officially supported.
