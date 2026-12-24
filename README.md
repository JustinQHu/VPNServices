# VPNServices

Deploy independent Headscale and AmneziaWG services on a VPS with Docker Compose.
Headscale coordinates Tailscale clients; the separately enrolled VPS host can
provide private SSH and act as a Tailscale exit node. AmneziaWG is an
AmneziaVPN-compatible VPN, not a Headscale client. This uses the community-maintained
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
- Initially allow TCP 22 for setup, as well as TCP 80 and 443 and the selected
  Amnezia UDP port in the VPS and provider firewalls. Restrict SSH access.
  After setup, follow [SSH to the VPS over Tailscale](#ssh-to-the-vps-over-tailscale)
  and [private GitHub deployment](#private-github-deployment) before closing
  public port 22.
  Ports 80 and 443 must be free for bundled Caddy, or use
  [an existing host Nginx proxy](#existing-host-nginx-proxy).
- The VPS must be able to reach the Tailscale public DERP map over HTTPS.
  Headscale uses public DERP relays when direct connections fail.

## First-time GitHub Actions deployment

The `Deploy VPN services` workflow deploys pushes to `main` and can also be
started manually on `main`. Complete these steps before the first deployment:

The workflow initially connects over public SSH. After the first deployment,
enroll the VPS in Headscale and configure
[private GitHub deployment](#private-github-deployment) before closing public
port 22. Private mode enrolls an ephemeral runner in Headscale for each run.

1. **Prepare the repository and VPS.** Put this repository, including
   `.github/workflows/deploy.yml`, on the `main` branch of a GitHub repository
   you can administer. If using a fork, enable Actions in its Actions tab.
   Ensure repository Actions settings permit the workflow and its pinned
   `actions/checkout` and Tailscale actions.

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
   `HEADSCALE_VERSION` to `0.29.8` (or a reviewed compatible stable version),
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

The workflow transfers only Compose and proxy/Headscale configuration, including
the optional access policy, validates the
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
   Keep public TCP 80 reachable for this HTTP-01 renewal setup, even after
   closing public SSH. Redirect ordinary HTTP requests to HTTPS; closing
   port 80 requires a different automated certificate challenge method.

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

Tailscale and AmneziaVPN are separate clients for separate services:

- **Tailscale + Headscale:** connects enrolled devices and, after
  [exit-node setup](#tailscale-full-vpn-with-the-vps-exit-node), can route
  their Internet traffic through the VPS.
- **AmneziaVPN + AmneziaWG:** routes IPv4 Internet traffic through the VPS.
  Import the generated peer configuration; do not use the app's SSH server
  installation wizard against this Compose deployment.

Disconnect the other VPN while setting up and testing each client, especially
on iOS, where activating one personal VPN can disconnect another. Menu labels
can vary slightly between app versions.

Choose either AmneziaVPN or the Tailscale exit node for full-tunnel traffic.
Tailscale also connects enrolled devices, including for SSH. Running
both at once is not guaranteed: another VPN's routing or firewall rules can
block Tailscale, and iOS generally permits only one active personal VPN.
Disconnect AmneziaVPN when using the Tailscale exit node. On macOS, if using
AmneziaVPN alongside Tailscale without an exit node, test both the SSH
connection and public IP before relying on them.
See [Tailscale's other-VPN guidance](https://tailscale.com/docs/reference/faq/other-vpns).
AmneziaWG's IPv6 limitation described below still applies.

### Tailscale: prepare Headscale once

1. Verify that `https://YOUR_HEADSCALE_DOMAIN/health` is reachable with a valid
   HTTPS certificate. Replace `YOUR_HEADSCALE_DOMAIN` throughout this guide with
   the hostname configured on the VPS.
2. SSH into the VPS and create a Headscale user. Run these commands from
   `/opt/vpnservices`:

   ```sh
   cd /opt/vpnservices
   docker compose exec headscale headscale users create alice
   docker compose exec headscale headscale users list
   ```

   If `alice` already exists, use that user instead of creating it again.
   Headscale users here are local records, not Tailscale cloud accounts.
3. Keep an SSH session open for approving each new device. The browser-based
   enrollment below does not require an OAuth provider or a Tailscale account.
   The default Headscale policy allows enrolled nodes to communicate; configure
   an ACL policy before enrolling untrusted devices.

### Tailscale on iOS

1. Install the official [Tailscale app](https://apps.apple.com/app/tailscale/id1470499037)
   from the App Store and open it.
2. Tap the profile icon in the top-right corner, then **Log in**. If an account
   is already present, tap the signed-in user to open the account selection
   screen instead.
3. Open the top-right options menu and select **Use a custom coordination
   server**. Enter `https://YOUR_HEADSCALE_DOMAIN` and tap **Log in**. Do not
   select a Tailscale cloud identity provider for this deployment.
4. The Headscale page opens in the browser and displays a device registration
   command/key. In the VPS SSH session, approve this device using the key from
   that page, replacing `YOUR_MACHINE_KEY`:

   ```sh
   docker compose exec headscale headscale nodes register --user alice --key YOUR_MACHINE_KEY
   ```

   Use the current device's registration key, not a pre-authentication key or
   a key from a different device.
5. Return to Tailscale. Accept the iOS prompt to add a VPN configuration,
   authenticating on the device if requested, and turn the connection on.
   If the permission prompt appeared earlier, it need not appear again.
6. Confirm the app reports connected and shows the Headscale account and this
   device's Tailscale address. Verify registration on the VPS:

   ```sh
   docker compose exec headscale headscale nodes list
   ```

### Tailscale on macOS

1. Install the official Tailscale app from the Mac App Store, open it, and
   approve the requested VPN permissions in macOS. Install only one Tailscale
   variant; do not run the App Store and standalone versions together.
2. Open Terminal on the Mac. For the App Store app installed in `/Applications`,
   define a shortcut for its bundled CLI in this Terminal session:

   ```sh
   alias tailscale="/Applications/Tailscale.app/Contents/MacOS/Tailscale"
   ```

   If you already use Tailscale's standalone macOS app with CLI integration
   enabled, use its existing `tailscale` command instead.
3. Start enrollment against your Headscale server:

   ```sh
   tailscale login --login-server=https://YOUR_HEADSCALE_DOMAIN
   ```

   Open the displayed URL if a browser does not open automatically.
4. In the VPS SSH session, run the registration command shown on the Headscale
   page, using this Mac's key:

   ```sh
   docker compose exec headscale headscale nodes register --user alice --key YOUR_MACHINE_KEY
   ```

5. Return to the Mac and select **Connect** in the Tailscale menu if necessary.
   Check its status and address in Terminal:

   ```sh
   tailscale status
   tailscale ip -4
   ```

   As a GUI alternative for a client with an existing authenticated account,
   open **Tailscale > Settings > Accounts**, use the down-arrow account menu,
   and add `https://YOUR_HEADSCALE_DOMAIN` as a custom server. Then complete
   the same browser approval on the VPS.
6. With both Apple devices connected, use the iPhone's Tailscale IPv4 address
   from the app or `headscale nodes list` to test from the Mac:

   ```sh
   tailscale ping IPHONE_TAILSCALE_IP
   ```

   Replace `IPHONE_TAILSCALE_IP` with that address. MagicDNS is disabled, so use
   Tailscale IP addresses rather than expecting device names to resolve.
   The VPS runs Headscale but is not itself a Tailscale peer in this stack;
   enroll its host separately to [SSH over Tailscale](#ssh-to-the-vps-over-tailscale).

For non-interactive Mac enrollment, create a pre-authentication key on the VPS:

```sh
docker compose exec headscale headscale preauthkeys create --user USER_ID
```

Replace `USER_ID` with the numeric ID from `headscale users list`. On the Mac,
run `tailscale up --login-server=https://YOUR_HEADSCALE_DOMAIN --authkey=YOUR_KEY`
instead of browser enrollment. Treat this key as a secret; by default it
expires after one hour and can enroll only one device. Generate another key
for each additional device. This CLI option is not an iOS Terminal step.

See the [Headscale container guide](https://headscale.net/stable/setup/install/container/),
[Tailscale custom-server instructions](https://tailscale.com/docs/how-to/set-up-custom-coordination-server),
and [macOS CLI instructions](https://tailscale.com/kb/1080/cli) for upstream details.

### SSH to the VPS over Tailscale

This uses the existing Headscale server and ordinary OpenSSH over the encrypted
Tailscale network, not the separate Tailscale SSH feature. The VPS host needs
its own Tailscale client; running Headscale in Docker does not enroll the host.
The example assumes Linux with systemd, OpenSSH listening on port 22, and a
Mac already enrolled in the same Headscale network as above. The workflow and
bundled policy require port 22 on the private interface; a different SSH port
requires adapting both before following this guide.

**Before starting:** Keep your current public SSH session open throughout, and
confirm you can access your provider's out-of-band console for recovery.
Headscale and its HTTPS proxy must remain available, including after a VPS
reboot. If Headscale, Tailscale, or the VPS's node authorization fails, use the
provider console to diagnose or temporarily restore restricted public SSH.
Complete [private GitHub deployment](#private-github-deployment) and verify a
successful run before closing public SSH.

1. **Enroll the VPS host.** In the existing VPS session, install the host
   client using the [official Linux package instructions](https://tailscale.com/docs/install/linux)
   for your distribution. Do not install it inside the Headscale container.
   Start enrollment, replacing the hostname:

   ```sh
   sudo systemctl enable --now tailscaled
   sudo tailscale up --login-server=https://YOUR_HEADSCALE_DOMAIN --accept-dns=false
   ```

   Open the URL printed by the command on your Mac. In a second VPS terminal
   or the provider console, register the displayed machine key with the
   existing Headscale user (here `alice`):

   ```sh
   cd /opt/vpnservices
   docker compose exec headscale headscale nodes register --user alice --key YOUR_MACHINE_KEY
   docker compose exec headscale headscale nodes list
   ```

   The `tailscale up` command should finish successfully. On the VPS, record
   its private address and confirm its status:

   ```sh
   tailscale ip -4
   tailscale status
   systemctl is-active tailscaled
   ```

   Use the VPS's `100.x.y.z` address as `VPS_TAILSCALE_IP` below. The host
   keeps its existing DNS configuration; MagicDNS is disabled in this stack.
   For an already enrolled VPS, apply this preference with
   `sudo tailscale set --accept-dns=false`. Verify host DNS still works, for
   example with `getent ahostsv4 ghcr.io`, before continuing.

2. **Verify SSH privately before changing firewalls.** On the VPS console,
   obtain the existing OpenSSH host-key fingerprint:

   ```sh
   ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub
   ```

   From a new Mac terminal, with Tailscale connected to the same Headscale
   server, define the `tailscale` alias from the macOS section above if using
   the App Store app, then run:

   ```sh
   tailscale ping VPS_TAILSCALE_IP
   ssh -o HostKeyAlgorithms=ssh-ed25519 VPS_USER@VPS_TAILSCALE_IP
   ```

   Replace the placeholders with the VPS address and your existing Linux
   account. On the first connection to this address, compare the SSH host-key
   fingerprint with the one from the trusted console before accepting it.
   Authenticate with your existing SSH key; use `-i /path/to/private_key` if
   needed. Ensure OpenSSH accepts that account and key, and keep public-key
   authentication enabled. A successful ping alone does not test SSH.
   Disconnect this new session and reconnect once to verify it works.

   The initial Headscale configuration allows enrolled devices to communicate.
   Network access is separate from OpenSSH account and key authorization. The
   private deployment instructions enable a more restrictive access policy.

3. **Configure and test private deployment.** Follow
   [private GitHub deployment](#private-github-deployment) now, then return
   here. Do not close public SSH until the private workflow run succeeds.

4. **Close public SSH, without blocking the tunnel.** Keep the original SSH
   session and console available. First review both the provider firewall and
   host firewall, including IPv6, for broad or source-specific rules allowing
   SSH. At the provider, block *all* inbound public TCP 22 access and remove
   conflicting allowances, including broader rules that include port 22, for
   IPv4 and IPv6. Keep TCP 80/443 and the Amnezia UDP port accessible as required.
   Do not block Tailscale's outbound traffic or any UDP rules needed by your
   network; direct connections may otherwise fall back to DERP relays.

   For an existing **UFW-managed Ubuntu/Debian host**, inspect the rules and
   allow SSH on the Tailscale interface before removing public SSH allowances:

   ```sh
   sudo ufw status numbered
   sudo ufw allow in on tailscale0 to any port 22 proto tcp
   sudo ufw status numbered
   sudo ufw status verbose
   ```

   Remove each public SSH allow rule by its current number with
   `sudo ufw delete NUMBER`, checking `sudo ufw status numbered` again after
   every deletion because numbers change. Also review broader allow rules that
   include TCP 22, including IPv6 rules, and replace them with narrower rules
   as appropriate. Confirm UFW is active with a default deny incoming policy
   and that the required public service rules remain. Do not blindly enable or
   reset UFW on a host with an existing firewall: reconcile its rules first.
   If UFW is inactive or you use another firewall, configure equivalent rules
   for that firewall before relying on it. Docker-published ports can bypass
   UFW, so also inspect provider and Docker firewall rules; do not assume UFW
   alone blocks a container publishing port 22.

5. **Test both paths.** From a new Mac terminal, reconnect to
   `VPS_USER@VPS_TAILSCALE_IP` over Tailscale and verify an actual SSH login.
   Separately, from an external network with Tailscale and AmneziaVPN
   disconnected, test every VPS public IPv4 address:

   ```sh
   nc -vz -w 5 VPS_PUBLIC_IPV4 22
   ```

   The connection must fail or time out, not reach SSH. Repeat with
   `nc -6 -vz -w 5 VPS_PUBLIC_IPV6 22` for every public IPv6 address, if
   applicable. If any public connection succeeds, review all provider, host,
   and Docker rules before treating SSH as private. Also verify the Headscale
   HTTPS health endpoint and AmneziaVPN still work.

After confirming console recovery, test again after a planned VPS reboot:
Headscale, its proxy, `tailscaled`, and OpenSSH must all recover. Keep the
provider console as a recovery path, especially if a node expires or requires
re-enrollment. No additional public SSH exception is needed for routine access.

### Private GitHub deployment

Complete the VPS enrollment and private SSH test above first. Keep the public
session and provider console available. The first workflow deployment must
already have copied the current Compose files and `headscale/policy.json` to
the VPS. The steps below switch subsequent runs from public SSH to an ephemeral
Headscale node and ordinary OpenSSH; they do not enable Tailscale SSH.

1. **Enable the bundled access policy.** This is an intentional change from the
   default allow-all policy. Untagged devices can reach one another, access the
   VPS on TCP 22, and use exit nodes; `tag:ci` devices can only initiate TCP 22
   to `tag:vps`. Other tagged devices are not allowed by this example. Review
   and adapt the policy first if you already have tagged nodes, subnet routes,
   or a custom policy. Tag ownership is empty: assign these tags only through
   the Headscale administrator, not client-requested tags.

   From the VPS, validate the deployed policy:

   ```sh
   cd /opt/vpnservices
   docker compose exec headscale headscale policy check --file /etc/headscale/policy.json
   ```

   Add `HEADSCALE_POLICY_PATH=/etc/headscale/policy.json` to
   `/opt/vpnservices/.env`, then recreate only Headscale:

   ```sh
   docker compose up -d --wait headscale
   docker compose logs --tail=50 headscale
   docker compose exec headscale headscale policy get
   docker compose exec headscale headscale nodes list
   ```

   Check for policy errors, confirm `policy get` shows the expected policy,
   and confirm the VPS node's ID. Assign `tag:vps` to
   **only the VPS host node**, replacing `VPS_NODE_ID`:

   ```sh
   docker compose exec headscale headscale nodes tag --identifier VPS_NODE_ID --tags tag:vps
   docker compose exec headscale headscale nodes list
   ```

   Tagging replaces the node's existing tags and removes user ownership; adapt
   this step if it already has tags. Verify private SSH from the Mac again. For recovery, use
   the provider console to remove `HEADSCALE_POLICY_PATH` from `.env` and
   recreate Headscale. That temporarily restores the default allow-all policy.
   Policy changes need a Headscale reload or restart; deployments recreate it.

2. **Create a runner enrollment key.** Choose an existing Headscale user ID
   from `docker compose exec headscale headscale users list`, then create a
   reusable, ephemeral, CI-tagged key, replacing `USER_ID`:

   ```sh
   docker compose exec headscale headscale preauthkeys create \
     --user USER_ID --reusable --ephemeral --tags tag:ci --expiration 720h
   ```

   Copy the resulting secret directly into GitHub repository **Settings >
   Secrets and variables > Actions > Secrets** as `HEADSCALE_AUTH_KEY`.
   Anyone holding it can enroll devices as `tag:ci` until it expires or is
   revoked. Limit who can change workflows and access secrets; rotate the key
   before expiry, and expire a compromised key using `headscale preauthkeys
   expire`. Expiring a key does not remove previously enrolled nodes: inspect
   and delete compromised nodes separately. Ephemeral nodes are removed after
   logout or the configured inactivity timeout.

3. **Update the workflow target.** On the Mac, collect the OpenSSH host key
   for the VPS's Tailscale address:

   ```sh
   ssh-keyscan -t ed25519 VPS_TAILSCALE_IP > ~/.ssh/vpnservices_tailscale_known_hosts
   ssh-keygen -lf ~/.ssh/vpnservices_tailscale_known_hosts
   ```

   Compare the fingerprint with the trusted VPS console fingerprint from the
   SSH setup; stop on a mismatch. Set the existing GitHub secret `VPS_HOST` to
   the VPS's Tailscale IPv4 address and `VPS_KNOWN_HOSTS` to the complete
   verified line from that file. Keep `VPS_USER` and `VPS_SSH_KEY` unchanged.
   Avoid starting a deployment while changing these settings.

   In **Secrets and variables > Actions > Variables**, set `HEADSCALE_URL` to
   `https://YOUR_HEADSCALE_DOMAIN`, `DEPLOY_TRANSPORT` to `tailscale`, and
   `TAILSCALE_VERSION` to `1.106.6`. The runner version must be a stable
   `MAJOR.MINOR.PATCH` value, not `latest`; it is required before enrollment.
   The URL must be HTTPS with a hostname and optional port, without a path.
   With the transport unset or set to `public`, the workflow retains the
   original public SSH behavior; an invalid transport fails. Private mode
   requires a Tailscale IPv4 target and does not fall back to public SSH.
   Set `DEPLOY_TRANSPORT` as an Actions **variable**, not a secret: if it is
   missing, the workflow skips **Join Headscale** and uses public mode.

4. **Test the transition.** Run **Actions > Deploy VPN services > Run
   workflow** on `main`. Confirm the Headscale join and deployment succeed,
   then verify the VPS containers and private SSH again. The action logs out
   the ephemeral runner at job completion; check `headscale nodes list` if
   troubleshooting. If enrollment fails, check the key's expiry, tags, URL,
   Headscale policy, runner logs, and VPS reachability. For SSH timeouts, inspect
   **Check Headscale connectivity**: the target route should use `tailscale0`.
   Discovery ping tests direct/DERP connectivity; TSMP ping tests the encrypted
   data path, not the TCP port 22 ACL. Neither proves TCP
   port 22 is reachable. If both pass but SSH times out, inspect the VPS's
   active Headscale policy and host firewall. Host-key or authentication errors
   instead point to `VPS_KNOWN_HOSTS`, `VPS_SSH_KEY`, or the deployment account.
   Keep recovery access until deployment works. If the run succeeds,
   continue with the hardening step below, then run another deployment to
   verify the closed-port configuration.

5. **Close public SSH after private deployment succeeds (Ubuntu).** Do not
   proceed based on a successful Headscale join or ping alone. Confirm the
   entire private deployment is green, the Headscale HTTPS health check works,
   and a new Mac SSH session to the VPS's Tailscale address succeeds. Keep
   provider-console access and the existing sessions available throughout.

   The recommended public inbound policy for this setup is:

   - **TCP 22: closed** on every public IPv4 and IPv6 address. OpenSSH still
     listens on port 22 and is allowed through `tailscale0`.
   - **TCP 80: open** for Certbot HTTP-01 certificate renewal. Redirect ordinary
     HTTP traffic to HTTPS. Port 80 is not used for private deployment.
   - **TCP 443: open** for Headscale HTTPS and its client coordination protocol.
   - **The configured Amnezia UDP port: open** (51820 by default). Closing it
     would prevent public AmneziaVPN connections.

   This intentionally keeps 80/443, not only 443. With the documented Nginx
   and Certbot setup, closing 80 can silently break renewal and eventually
   break Headscale access when the certificate expires. Bundled Caddy can use
   TLS-ALPN-01 on 443, or Certbot can use automated DNS-01, but changing renewal
   methods is a separate prerequisite before closing 80. Do not rely on an
   already-issued certificate as proof that future renewal will work.

   **On the Ubuntu VPS**, inspect the current UFW rules and add the private
   SSH allowance before deleting any public allowance:

   ```sh
   sudo ufw status numbered
   sudo ufw status verbose
   sudo ufw allow in on tailscale0 to any port 22 proto tcp
   sudo ufw status numbered
   ```

   Preserve or add explicit rules for the public services above. If absent,
   add the TCP rules:

   ```sh
   sudo ufw allow 80/tcp
   sudo ufw allow 443/tcp
   ```

   Preserve the rule for the actual `AMNEZIA_PORT` in the VPS `.env`, not an
   assumed default. Remove each public SSH allow rule using its current
   number with `sudo ufw delete NUMBER`. Re-list the rules after **every**
   deletion because their numbers change. Keep the `tailscale0` SSH rule.
   Review IPv6, source-restricted SSH allowances, and broad port ranges or
   allow-all rules that also permit TCP 22.

   Confirm UFW is active, has a default deny incoming policy, and covers the
   public address families in use. Do not reset or blindly enable an inactive
   firewall; reconcile existing rules first. Preserve exit-node forwarding
   rules and outbound connectivity. Public SSH closure does not require
   disabling `sshd` or changing its port.

   **At the VPS provider firewall**, allow TCP 80/443 and the configured
   Amnezia UDP port, and block unsolicited public TCP 22 for IPv4 and IPv6.
   Remove any conflicting broader allowances. Docker-published ports can
   bypass UFW, so the provider firewall is also important. Tailscale requires
   outbound connectivity; blocking its direct inbound UDP path can make it
   use DERP relays instead, with possible performance impact.

   **Verify from both private and public paths.** First open a new private
   SSH session from the Mac. Separately, use an external network with
   Tailscale and Amnezia disconnected to test every VPS public address:

   ```sh
   nc -vz -w 5 VPS_PUBLIC_IPV4 22
   nc -6 -vz -w 5 VPS_PUBLIC_IPV6 22
   curl -I http://YOUR_HEADSCALE_DOMAIN
   curl --fail https://YOUR_HEADSCALE_DOMAIN/health
   ```

   Skip the IPv6 command only if the VPS has no public IPv6 address. Public
   port 22 must fail or time out; ordinary HTTP should redirect to HTTPS,
   and the HTTPS health check must succeed. For host Nginx with Certbot,
   verify renewal on the VPS after applying the firewall rules:

   ```sh
   sudo certbot renew --dry-run
   ```

   Keep the existing renewal timer enabled. Finally, reconnect Tailscale,
   run a **new private deployment**, and verify AmneziaVPN still connects.
   Repeat private SSH, HTTPS, and deployment checks after a planned reboot
   with provider-console recovery available. If any check fails, stop
   hardening and use the console to recover; do not add an unrestricted
   public SSH exception.

The workflow pins the Tailscale action; the Actions variable `TAILSCALE_VERSION`
selects the runner client version. Review updates and
Headscale client compatibility together. The deployment SSH key and runner
enrollment key are separate credentials; the Docker-enabled deployment account
has effectively root privileges even though the runner's network ACL is narrow.

The VPS `.env` selects the Headscale image through `HEADSCALE_VERSION`, with
**0.29.8** documented in `.env.example`. Existing installations must add this
variable before deploying the updated Compose file; there is no hardcoded image
fallback. Version 0.29.8 fixes mixed-version WireGuard handshakes involving
Tailscale 1.106 clients. Existing 0.27 installations must
follow the [Headscale upgrade guide](https://headscale.net/stable/setup/upgrade/):
back up the stopped data volume and configuration, upgrade through 0.28.0, then
upgrade to 0.29.8 using recovery access before deploying this version. Never run
an older Headscale image against a migrated database. Update `HEADSCALE_VERSION`
in the VPS `.env` when manually upgrading; deployments preserve this file.

Before transferring files or restarting services, **Check deployment compatibility**
reads the desired version using the new Compose template and the VPS `.env`,
and inspects the existing Headscale container and host Tailscale client. It
requires Headscale 0.29.8 or newer and Tailscale 1.80.0 or newer where used,
rejects downgrades and major/minor migrations, and permits reviewed patch
upgrades. Major/minor upgrades must be completed manually with backups first.
Public first-time deployment permits no existing Headscale container only when
there is no existing Headscale data volume; private deployment requires a
running server and both client versions. Missing or invalid configuration fails
the job. These are known version checks, not a guarantee of compatibility with
every future release; review upstream notes and verify the tunnel and deployment.

### Tailscale full VPN with the VPS exit node

Complete VPS enrollment and the private deployment transition first. Tailscale
exit-node traffic is separate from the AmneziaWG container. The example uses
the **Ubuntu Linux VPS host** as the exit node, with the Mac and iPhone as
clients, and requires working public IPv4 **and**
IPv6 egress for dual-stack Internet access. Check with your provider before
proceeding; do not claim dual-stack protection merely because the exit node is
advertised. Enabling forwarding affects the host, not just the VPN. Run steps
1 and 2 on the Ubuntu VPS, not on the Mac or inside the Headscale container.

1. **Enable host IP forwarding on Ubuntu.** Keep console access available.
   First check the host's Tailscale service, existing forwarding settings,
   default routes, and UFW status:

   ```sh
   systemctl is-active tailscaled
   tailscale status
   sysctl net.ipv4.ip_forward net.ipv6.conf.all.forwarding
   ip -4 route show default
   ip -6 route show default
   sudo ufw status verbose
   curl -4 --fail https://icanhazip.com
   curl -6 --fail https://icanhazip.com
   ```

   The service must be active and the VPS must already be enrolled. If the
   installed service is inactive, start it with
   `sudo systemctl enable --now tailscaled`. Record the VPS's public egress
   addresses for comparison with the clients later.

   Check for an
   existing forwarding configuration and firewall rules first; do not overwrite
   them. Ubuntu uses systemd and persistent sysctl files under `/etc/sysctl.d/`.
   Create or edit the dedicated file:

   ```sh
   sudoedit /etc/sysctl.d/99-vpnservices-tailscale.conf
   ```

   Include:

   ```text
   net.ipv4.ip_forward = 1
   net.ipv6.conf.all.forwarding = 1
   ```

   Apply and verify:

   ```sh
   sudo sysctl -p /etc/sysctl.d/99-vpnservices-tailscale.conf
   sysctl net.ipv4.ip_forward net.ipv6.conf.all.forwarding
   ```

   Enabling IPv6 forwarding can disable router-advertisement-based default
   routes. If the provider uses router advertisements, configure the external
   interface to accept them while forwarding according to the provider's
   instructions, then verify the VPS still has working IPv6. On Ubuntu, keep
   any persistent interface changes consistent with the existing Netplan or
   systemd-networkd configuration; do not replace the provider's networking
   configuration. Check host and
   provider firewall forwarding/NAT policies as well; do not reset existing
   firewall or Docker rules. Ensure your firewall denies unintended forwarding
   by default. Tailscale manages its own NAT in normal Linux kernel networking
   mode, but restrictive forwarding rules can still block the exit node.
   UFW's forwarded-traffic policy is separate from its incoming SSH rules:
   allowing SSH on `tailscale0` does not prove exit-node forwarding works.
   Do not disable UFW or globally allow forwarded traffic as a shortcut.
   Repeat the VPS's IPv4/IPv6 egress tests after enabling forwarding.

2. **Advertise and approve the exit node on the Ubuntu VPS.** The host's
   `tailscaled` advertises the routes; the Headscale container approves them:

   ```sh
   sudo tailscale set --accept-dns=false --advertise-exit-node
   cd /opt/vpnservices
   docker compose exec headscale headscale nodes list-routes
   ```

   Find the VPS host's node ID and its advertised `0.0.0.0/0` and `::/0`
   routes. Approve the exit node, replacing `VPS_NODE_ID`:

   ```sh
   docker compose exec headscale headscale nodes approve-routes \
     --identifier VPS_NODE_ID --routes 0.0.0.0/0
   docker compose exec headscale headscale nodes list-routes
   ```

   Headscale approves both default routes together. `approve-routes` replaces
   the node's approved route list: if it already serves subnet routes, include
   those existing routes in the comma-separated list. Confirm both default
   routes are approved and available. The bundled policy permits untagged
   member devices to use exit nodes, not the CI runner.
   Do not set `--exit-node` on the VPS itself; that option is for clients
   consuming another node's exit routes. Public SSH can remain closed.

3. **Select the VPS on the Mac and iPhone.** These are client-side steps.
   Disconnect AmneziaVPN first. On macOS,
   open the Tailscale menu, choose **Exit Nodes**, then select the VPS. On iOS,
   open Tailscale, choose **Exit Node**, and select the VPS. Each device opts
   in separately; selecting **None** stops exit-node routing while preserving
   Tailscale device-to-device access. Leave local-network access off unless
   needed and trusted. See [Tailscale's exit-node client guide](https://tailscale.com/docs/features/exit-nodes/use).

4. **Verify on both Mac and iPhone.** With the exit node selected, browse and
   use an IP-check service that reports both IPv4 and IPv6. IPv4 must be the
   VPS's public egress address; any working IPv6 must be the VPS's egress
   address, not the client network's. On the Mac, also test:

   ```sh
   curl -4 --fail https://icanhazip.com
   curl -6 --fail https://icanhazip.com
   ```

   Compare with the Ubuntu VPS's public egress addresses recorded in step 1.
   Repeat on Wi-Fi and
   cellular where available, including an IPv6-capable network. If IPv6
   fails, leaks, or cannot be verified, do not rely on this as a dual-stack
   full VPN; fix VPS IPv6 and firewall routing first. Check DNS resolution
   and test after reconnecting and rebooting. Exit-node selection, DNS, and
   local-network exceptions can affect privacy; turning Tailscale off or
   choosing **None** stops tunnelling. Do not assume a kill switch without
   testing your particular client and network.

See [Headscale's exit-node instructions](https://headscale.net/stable/ref/routes/#exit-node)
and [Tailscale's Linux forwarding guidance](https://tailscale.com/docs/features/exit-nodes/how-to/setup).

### AmneziaVPN: prepare one configuration per device

1. Install a current official [AmneziaVPN release](https://amnezia.org/downloads)
   for each platform. This stack uses AmneziaWG **2.0**, requiring a compatible
   AmneziaVPN app (4.8.12.9 or later). The standard WireGuard app does not
   support these AmneziaWG settings.
2. Ensure `/opt/vpnservices/.env` on the VPS contains a distinct peer for each
   device, for example `AMNEZIA_PEERS=laptop,phone`, and redeploy after changing
   it. Keep existing peer names when adding devices. Do not import the same
   peer configuration on the iPhone and Mac; they would share an identity and
   can disrupt each other's connection.
3. On the Mac, open Terminal and download the generated files over SSH.
   Replace `VPS_USER` and `VPS_HOST` with your normal VPS SSH login, using its
   verified host key and your usual SSH key/options. After closing public SSH,
   connect Tailscale first and use the VPS's Tailscale IPv4 address as
   `VPS_HOST`. Use new destination
   filenames so you do not overwrite existing configurations:

   ```sh
   umask 077
   ssh VPS_USER@VPS_HOST 'cd /opt/vpnservices && docker compose exec -T amneziawg cat /config/peer_laptop/peer_laptop.conf' > ~/Downloads/amnezia-laptop.conf
   ssh VPS_USER@VPS_HOST 'cd /opt/vpnservices && docker compose exec -T amneziawg cat /config/peer_phone/peer_phone.conf' > ~/Downloads/amnezia-phone.conf
   ```

   These paths correspond to the named peers `laptop` and `phone`; substitute
   your actual peer names if different. Check that each SSH command succeeds
   and each downloaded file is nonempty before importing it.
4. Transfer only `amnezia-phone.conf` to the iPhone, for example with AirDrop,
   and save it in Files, preferably under **On My iPhone** rather than a
   shared/cloud-synced folder. Keep `amnezia-laptop.conf` on the Mac.
   Configurations contain private keys: do not email them, commit them, upload
   them to public QR tools, or include them in logs/screenshots.

### AmneziaVPN on iOS

1. Open AmneziaVPN and tap **Get Started**, or **+** if a connection exists.
2. Choose **Connection settings file** and use the Files picker to select
   `amnezia-phone.conf` saved above.
3. Tap **Continue**, then **Connect**. Accept the iOS request to add a VPN
   configuration and authenticate on the device if requested.
4. Confirm the imported connection uses AmneziaWG and reports connected.
   With Tailscale disconnected, open a website and check your public IPv4
   address using an IPv4 address-check service. It should be the VPS's public
   egress IPv4 address, not your Wi-Fi/mobile provider's address.
5. Disconnect and reconnect once to confirm the saved connection works.
   If it connects but browsing fails, check the VPS UDP firewall, peer DNS,
   and AmneziaWG logs. A VPN icon alone does not prove traffic is flowing.

### AmneziaVPN on macOS

1. Install and open the official macOS AmneziaVPN app. Approve its VPN/network
   permissions when macOS requests them.
2. Click **Get Started** or **+**, choose **Connection settings file**, and
   select `~/Downloads/amnezia-laptop.conf`.
3. Click **Continue**, then **Connect**, and approve any remaining macOS VPN
   configuration prompts. Do not enter VPS SSH credentials into the app;
   this is an imported peer, not an app-managed server installation.
4. With Tailscale disconnected, confirm websites load and an IPv4
   address-check service reports the VPS's public egress IPv4 address.
   Disconnect and repeat the check to confirm traffic returns to the normal
   connection, then reconnect if desired.
5. After verifying both devices, delete temporary exported configuration
   copies from Downloads, AirDrop/Files, and any shared location unless you
   are retaining an encrypted backup. Keep the originals in the VPS Docker
   volume secure; removing an exported file does not revoke a peer.

See Amnezia's [configuration-file import guide](https://docs.amnezia.org/documentation/instructions/connect-via-config/)
for the current app workflow. For peer changes or revocation, consult the
[pinned container documentation](https://github.com/AYastrebov/docker-amneziawg/tree/v3.1.20260812);
do not assume deleting an app profile revokes its server-side access.

**IPv6 warning:** this setup routes IPv4 through AmneziaWG but does **not**
route IPv6. IPv6-capable networks can therefore bypass the VPN. Disable IPv6
on the client/network where supported, use an IPv4-only connection, or deploy
and verify IPv6 tunneling separately before relying on full-tunnel coverage.
iOS has no general per-device IPv6-off switch. An IPv4 address check does not
rule out IPv6 bypass. The workflow's container startup check does not test
end-to-end VPN connectivity.

## Operations

Use `docker compose logs headscale`, `docker compose logs caddy`, or
`docker compose logs amneziawg` for troubleshooting. Back up the
`vpnservices_headscale_data`, `vpnservices_amnezia_data`, `vpnservices_caddy_data`
and `vpnservices_caddy_config` Docker volumes securely, including keys and the
Headscale SQLite database. Stop the services before a filesystem-level backup
to get consistent state. Restore the volumes before restarting the stack. Avoid
`docker compose down -v`, which deletes those volumes and invalidates clients.
Update pinned image versions deliberately and review upstream upgrade notes.
