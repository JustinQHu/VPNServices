# VPNServices

Deploy independent Headscale and AmneziaWG services on a VPS with Docker Compose.
Headscale coordinates Tailscale clients; AmneziaWG is an AmneziaVPN-compatible
VPN, not a Headscale client. This uses the community-maintained
[docker-amneziawg](https://github.com/AYastrebov/docker-amneziawg/tree/v3.1.20260812)
image, not the official AmneziaVPN app's SSH installer. Only AmneziaWG is
provided, not the other protocols managed by that app. Headscale's container
and reverse proxy setup is community-supported rather than officially supported.

## Prerequisites

- An amd64 or arm64 Linux VPS with Docker, Compose v2, `/dev/net/tun`, and
  working outbound DNS and HTTPS. The deployment user must be able to run
  Docker without sudo; Docker access is effectively root access.
- A public DNS A record (and AAAA only if IPv6 works) for the Headscale domain
  pointing to the VPS. Caddy obtains and renews its HTTPS certificate.
- Allow TCP 22, 80 and 443 and the selected Amnezia UDP port in the VPS and
  provider firewalls. Ports 80 and 443 must be free. Restrict SSH access.
- The VPS must be able to reach the Tailscale public DERP map over HTTPS.
  Headscale uses public DERP relays when direct connections fail.

## Configure and deploy

On the VPS, clone this repository, then create the server's private configuration:

```sh
mkdir -p ~/vpnservices
cp /path/to/VPNServices/.env.example ~/vpnservices/.env
chmod 600 ~/vpnservices/.env
```

Edit `~/vpnservices/.env`: set `HEADSCALE_DOMAIN` to the public DNS name,
`AMNEZIA_SERVER` to the public IP or DNS name clients should use, and
`AMNEZIA_PEERS` to a comma-separated list of peer names. `AMNEZIA_PORT` is the
public UDP port; it defaults to 51820. Do not commit `.env`, keys, or generated
client configurations.

For a manual deployment, copy the Compose file and Headscale configuration:

```sh
cp /path/to/VPNServices/compose.yaml ~/vpnservices/
cp -r /path/to/VPNServices/headscale ~/vpnservices/
cd ~/vpnservices
docker compose config --quiet
docker compose up -d
docker compose ps
```

### GitHub Actions

The `Deploy VPN services` workflow deploys pushes to `main` and can also be
started manually from Actions on `main`. Before enabling it, create
`~/vpnservices/.env` on the VPS as above and configure these repository secrets:

| Secret | Value |
| --- | --- |
| `VPS_HOST` | VPS hostname or IPv4 address |
| `VPS_USER` | SSH user whose home contains `vpnservices` |
| `VPS_SSH_KEY` | Private SSH key authorized for that user |
| `VPS_KNOWN_HOSTS` | Verified SSH host key entry for `VPS_HOST` |

Use a dedicated deployment key. Obtain the host key independently and verify
its fingerprint against the VPS console before putting the complete known-hosts
line in the secret; do not blindly trust `ssh-keyscan` output. SSH uses port 22.
The workflow transfers only Compose and Headscale configuration, validates the
Compose file, pulls images and recreates containers. It leaves `.env` and
Docker volumes on the VPS; recreation causes a brief interruption. Protect
the `main` branch and deployment secrets, since changes to this workflow or
Compose file can execute with Docker privileges on the VPS.

## Connect clients

On the VPS, from `~/vpnservices`:

```sh
docker compose exec headscale headscale users create alice
docker compose exec headscale headscale users list
docker compose exec headscale headscale preauthkeys create --user <USER_ID>
```

On a Tailscale client, use the displayed single-use key:

```sh
tailscale up --login-server https://YOUR_HEADSCALE_DOMAIN --authkey YOUR_KEY
```

See the [Headscale v0.27.1 guide](https://github.com/juanfont/headscale/blob/v0.27.1/docs/usage/getting-started.md)
for interactive registration and other clients. The default Headscale policy
allows enrolled nodes to communicate; configure an ACL policy before enrolling
untrusted devices. MagicDNS is disabled in this configuration.

For AmneziaWG, display a peer's configuration and QR code on the VPS:

```sh
docker compose exec amneziawg /app/show-peer laptop
```

Import it into an AmneziaVPN client that supports AmneziaWG 2.0 (version
4.8.12.9 or later). Peer configurations contain private keys: use a secure
terminal and transfer method, and never post them or container volumes publicly.
Edit `AMNEZIA_PEERS` and redeploy to change peers; consult the image's
documentation for peer management and configuration regeneration.
After deployment, verify a peer can connect and reach the Internet; the
workflow's container startup check does not test end-to-end VPN connectivity.
This setup routes IPv4 traffic through AmneziaWG but does **not** route IPv6;
disable IPv6 on clients or configure IPv6 separately to avoid traffic bypassing
the tunnel. Headscale does not automatically make this server an exit node.

## Operations

Use `docker compose logs headscale`, `docker compose logs caddy`, or
`docker compose logs amneziawg` for troubleshooting. Back up the
`vpnservices_headscale_data`, `vpnservices_amnezia_data`, `vpnservices_caddy_data`
and `vpnservices_caddy_config` Docker volumes securely, including keys and the
Headscale SQLite database. Stop the services before a filesystem-level backup
to get consistent state. Restore the volumes before restarting the stack. Avoid
`docker compose down -v`, which deletes those volumes and invalidates clients.
Update pinned image versions deliberately and review upstream upgrade notes.
