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
  pointing to the VPS. By default, Caddy obtains and renews its HTTPS certificate.
- Allow TCP 22, 80 and 443 and the selected Amnezia UDP port in the VPS and
  provider firewalls. Ports 80 and 443 must be free for bundled Caddy, or use
  [an existing host Nginx proxy](#existing-host-nginx-proxy). Restrict SSH access.
- The VPS must be able to reach the Tailscale public DERP map over HTTPS.
  Headscale uses public DERP relays when direct connections fail.

## First-time GitHub Actions deployment

The `Deploy VPN services` workflow deploys pushes to `main` and can also be
started manually on `main`. Complete these steps before the first deployment:

1. **Prepare the repository and VPS.** Put this repository, including
   `.github/workflows/deploy.yml`, on the `main` branch of a GitHub repository
   you can administer. If using a fork, enable Actions in its Actions tab.
   Ensure repository Actions settings permit the workflow and its pinned
   `actions/checkout` action.

   Provision the VPS described in [Prerequisites](#prerequisites), including
   DNS and firewall rules. Install Docker Engine and the Compose v2 plugin
   using [Docker's installation instructions](https://docs.docker.com/engine/install/).
   Create or choose a Linux deployment user with a home directory and SSH
   access on port 22. Its SSH login shell must support the workflow's shell
   commands and the VPS must have `tar`. From that user's account, confirm:

   ```sh
   docker version
   docker compose version
   test -c /dev/net/tun
   ```

   Docker must work without `sudo`; see Docker's
   [Linux post-installation instructions](https://docs.docker.com/engine/install/linux-postinstall/).
   Granting Docker access is effectively granting root access. The VPS needs
   outbound access to container registries as well as DNS and HTTPS. The
   firewall must allow GitHub-hosted runners to reach SSH on port 22; account
   for their changing IP ranges if restricting SSH by source.

2. **Create the VPS configuration.** Log in as the deployment user. If
   `/opt/vpnservices` does not already exist, create it and give that user
   ownership:

   ```sh
   sudo mkdir /opt/vpnservices
   sudo chown "$(id -u):$(id -g)" /opt/vpnservices
   ```

   If it already exists, ensure the deployment user owns it and can write to
   it before continuing. Then run:

   ```sh
   chmod 700 /opt/vpnservices
   touch /opt/vpnservices/.env
   chmod 600 /opt/vpnservices/.env
   ```

   Edit `/opt/vpnservices/.env`, using [`.env.example`](.env.example) as a
   template. Set `HEADSCALE_DOMAIN` to the public DNS name for Headscale,
   `AMNEZIA_SERVER` to the public IP or DNS name clients should use, and
   `AMNEZIA_PEERS` to a comma-separated list of peer names. `AMNEZIA_PORT`
   is the public UDP port and defaults to 51820. Open the selected UDP port
   in both firewalls. Keep `.env`, keys, and generated client configurations
   out of Git. If Nginx already owns ports 80/443, set up
   [Nginx mode](#existing-host-nginx-proxy) before deployment.

3. **Create a dedicated SSH key on your computer.** Do not overwrite an
   existing key. For example:

   ```sh
   ssh-keygen -t ed25519 -f ~/.ssh/vpnservices_deploy -N ""
   cat ~/.ssh/vpnservices_deploy.pub
   ```

   The workflow cannot enter a passphrase, so this dedicated key has none;
   protect its private half. From an existing trusted login or the VPS console,
   sign in as the deployment user and prepare the authorized-keys file:

   ```sh
   mkdir -p ~/.ssh
   chmod 700 ~/.ssh
   touch ~/.ssh/authorized_keys
   chmod 600 ~/.ssh/authorized_keys
   ```

   Append the displayed **public** key as a new line in `authorized_keys`.
   Preserve existing keys and ensure SSH public-key authentication is enabled.

4. **Verify the VPS host key.** From the trusted VPS console, obtain the
   fingerprint of its Ed25519 host public key:

   ```sh
   ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub
   ```

   On your computer, replace `VPS_HOST` with the exact hostname or IPv4 address
   the workflow will use:

   ```sh
   ssh-keyscan -t ed25519 VPS_HOST > ~/.ssh/vpnservices_known_hosts
   ssh-keygen -lf ~/.ssh/vpnservices_known_hosts
   ```

   Compare the fingerprints through the trusted console. Stop if they do not
   match; do not trust `ssh-keyscan` output without verification. The file's
   complete host key line, not just its fingerprint, is needed below.

5. **Test unattended SSH.** On your computer, substitute the deployment user
   and the same host as above:

   ```sh
   ssh -i ~/.ssh/vpnservices_deploy -o IdentitiesOnly=yes -o BatchMode=yes \
     -o StrictHostKeyChecking=yes -o UserKnownHostsFile=~/.ssh/vpnservices_known_hosts \
     VPS_USER@VPS_HOST 'cd /opt/vpnservices && test -w . && test -f .env && docker compose version'
   ```

   This must succeed without a password or host-key prompt. It also checks
   that the workflow's target directory and `.env` exist.

6. **Add GitHub repository secrets.** In the repository, open **Settings >
   Secrets and variables > Actions > Secrets > New repository secret** and
   create these four secrets:

   | Secret | Value |
   | --- | --- |
   | `VPS_HOST` | The verified VPS hostname or IPv4 address, without a port |
   | `VPS_USER` | The deployment user with access to `/opt/vpnservices` |
   | `VPS_SSH_KEY` | The entire **private** key from `~/.ssh/vpnservices_deploy`, including header and footer |
   | `VPS_KNOWN_HOSTS` | The complete verified line from `~/.ssh/vpnservices_known_hosts` for `VPS_HOST` |

   Preserve the private key's line breaks. The workflow accepts only port 22
   and its host and user values must match the patterns in the workflow.
   Protect the private key and secrets; never commit them.

7. **Run and verify the deployment.** In GitHub, open **Actions > Deploy VPN
   services > Run workflow**, select `main`, and run it. Check the run's logs
   for success. Pushes to `main` also trigger deployment; a push before setup
   is complete may fail, and the workflow can be run again after setup.
   On the VPS, verify the containers:

   ```sh
   cd /opt/vpnservices
   docker compose ps
   ```

   Then follow [Connect clients](#connect-clients) and test both VPNs. If a
   run fails, check its Actions logs, SSH access and host key, `.env`, firewall
   rules, and the service logs described in [Operations](#operations).

The workflow transfers only Compose and proxy/Headscale configuration, validates the
Compose file, pulls images and recreates containers. It leaves `.env` and
Docker volumes on the VPS; recreation causes a brief interruption. Changes to
`.env` require another deployment. Protect the `main` branch and deployment
secrets, since changes to the workflow or Compose file can execute with Docker
privileges on the VPS.

## Existing host Nginx proxy

If Nginx already serves ports 80 and 443 directly on the VPS, keep it running.
Use the Compose override to disable bundled Caddy and publish Headscale only at
`127.0.0.1:18080`. Do not open port 18080 in the firewall. This mode is for
host Nginx, not a containerized proxy.

1. In `/opt/vpnservices/.env`, add:

   ```dotenv
   COMPOSE_FILE=compose.yaml:compose.nginx.yaml
   ```

   Keep `HEADSCALE_DOMAIN` set to the public Headscale hostname. Leave
   `COMPOSE_PROFILES` unset; do not enable the `bundled-caddy` profile.
   If bundled Caddy was previously deployed or failed to start, stop only
   that service using the base file (this leaves Nginx and VPN data untouched):

   ```sh
   cd /opt/vpnservices
   docker compose -f compose.yaml stop caddy
   ```

2. Deploy the updated repository through Actions. The workflow now transfers
   `compose.nginx.yaml` and the Nginx template as well. Compose reads
   `COMPOSE_FILE` from the VPS `.env` automatically, including for subsequent
   `docker compose` commands. Confirm Headscale is available locally:

   ```sh
   cd /opt/vpnservices
   docker compose ps
   curl --fail http://127.0.0.1:18080/health
   ```

3. Add a **new**, dedicated Nginx virtual host for the Headscale domain; do not
   overwrite existing sites. For a Debian/Ubuntu Nginx installation using
   `sites-available` and `sites-enabled`, first check that neither destination
   below already exists. Copy the template, then edit its `server_name` to
   exactly match `HEADSCALE_DOMAIN`:

   ```sh
   sudo cp -i /opt/vpnservices/headscale/nginx.conf /etc/nginx/sites-available/headscale
   sudoedit /etc/nginx/sites-available/headscale
   sudo ln -s /etc/nginx/sites-available/headscale /etc/nginx/sites-enabled/headscale
   sudo nginx -t && sudo systemctl reload nginx
   ```

   Other distributions may use `/etc/nginx/conf.d/headscale.conf` instead;
   place the server block in the directory included by your Nginx installation.
   If the domain already has a virtual host, merge the template's `location /`
   into that host instead of creating a duplicate. Preserve its TLS settings.
   The proxy configuration includes the HTTP/1.1 upgrade headers required by
   Headscale's client protocol.

4. With DNS pointing to the VPS and port 80 reachable, use the existing Certbot
   Nginx plugin to enable HTTPS. Replace the example hostname:

   ```sh
   sudo certbot --nginx -d headscale.example.com --redirect
   sudo nginx -t
   curl --fail https://headscale.example.com/health
   sudo certbot renew --dry-run
   ```

   Certbot manages the certificate and adds TLS configuration to this virtual
   host. Keep its renewal timer enabled. If the domain already has a valid
   certificate and renewal setup, retain that configuration instead.

An Actions startup success checks the containers, not host Nginx or TLS.
Complete the HTTPS health check above before connecting clients. If an earlier
deployment failed with `address already in use` on port 80/443, rerunning the
old workflow alone will not resolve it: deploy the override and set
`COMPOSE_FILE` as described above.

## Manual deployment

Create `/opt/vpnservices/.env` on the VPS as described above, then clone this
repository and copy its Compose file and Headscale configuration:

```sh
cp /path/to/VPNServices/compose.yaml /opt/vpnservices/
cp /path/to/VPNServices/compose.nginx.yaml /opt/vpnservices/
cp -r /path/to/VPNServices/headscale /opt/vpnservices/
cd /opt/vpnservices
docker compose config --quiet
docker compose up -d
docker compose ps
```

## Connect clients

On the VPS, from `/opt/vpnservices`:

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
