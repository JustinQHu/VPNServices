# VPNServices

VPNServices runs two independent VPN services on a Linux VPS using Docker
Compose: Headscale for managing a private network of devices, and AmneziaWG
for a traditional client-to-server VPN that routes Internet traffic through
the VPS. Host Nginx deployments can add Headplane as a management UI.

## Headscale and Tailscale

[Headscale](https://headscale.net/) is a self-hosted coordination server for
[Tailscale](https://tailscale.com/). Install Tailscale clients on your devices
and enroll them with Headscale to connect them in a private network. The VPS
host can also be enrolled for remote SSH access and private GitHub Actions
deployments. Optionally, it can act as an exit node, routing participating
clients' Internet traffic through the VPS. Headplane provides a web interface
for managing Headscale devices; it is available at `/admin/` on the Headscale
hostname when deployed with the host Nginx proxy.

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

## Recommended clients

Choose the client for the service you want to use. PC includes Windows and
Linux; all downloads below are from the respective project's official sites.

| Platform | Headscale private network | AmneziaWG VPN |
| --- | --- | --- |
| Windows PC | [Tailscale for Windows](https://tailscale.com/download/windows) | [AmneziaVPN for Windows](https://amnezia.org/downloads) |
| Linux PC | [Tailscale for Linux](https://tailscale.com/download/linux) | [AmneziaVPN for Linux](https://amnezia.org/downloads) |
| Mac | [Tailscale for macOS](https://tailscale.com/download/mac) | [AmneziaVPN for macOS](https://amnezia.org/downloads) |
| iOS | [Tailscale for iOS](https://tailscale.com/download/ios) | [AmneziaVPN for iOS](https://amnezia.org/downloads) |
| Android | [Tailscale for Android](https://tailscale.com/download/android) | [AmneziaVPN for Android](https://amnezia.org/downloads) |

- In Tailscale, configure your Headscale URL as a
  [custom coordination server](https://tailscale.com/docs/how-to/set-up-custom-coordination-server)
  and enroll the device. On Windows and Linux, use the Tailscale CLI to set
  the server URL; on Android, select **Use an alternate server** in the app.
- Use an AmneziaVPN release compatible with AmneziaWG 2.0 (4.8.12.9 or later)
  and import a different generated peer configuration for each device. The
  standard WireGuard client does not support this configuration.
- The two services are separate; switching between them may require
  disconnecting the other VPN, especially on mobile devices.

## Deployment

See [DEPLOYMENT.md](DEPLOYMENT.md) for prerequisites, GitHub Actions and manual
deployment, client setup, private SSH, exit-node configuration, and operations.
The Headscale container and reverse proxy setup is community-supported rather
than officially supported.
