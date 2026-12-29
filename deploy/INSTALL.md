# Install and privately review the Reader

For the active installation use [production operations](README.md) and the [signed deployment agent](agent/README.md). The steps below describe a fresh installation. Do not replace the existing public Miniflux route during private review. Use an x86-64 Linux host with Docker Engine, Compose 2.24.4 or newer for !override, Bash, util-linux, GNU coreutils and tar. Allow space for recordings and a second full snapshot. Confirm the selected host port is free. Use trusted release files, never an unverified tarball.

## 1. Prepare a separate project

Verify the ZIP digest against the separately supplied hash. Extract news-reader-3i.12a-linux-amd64.zip into an empty staging area under /opt/releases using unzip. The expected directory is /opt/releases/3i.12a. Preserve current backups of PostgreSQL, the Reader, private keys, both Compose files, the original Miniflux .env and the Traefik configuration outside watched directories. Confirm www’s actual LAN source address before publishing anything. Run the following as root from that directory. Compare the SHA256SUMS file with the digest supplied separately by the builder. A checksum stored next to a file alone does not authenticate it.

```bash
set -eu
cd /opt/releases/3i.12a
umask 077
docker version
docker compose version
test "$(uname -m)" = x86_64
test -z "${COMPOSE_FILE:-}${COMPOSE_PROJECT_NAME:-}"
ss -lnt | grep -E ":(8080|8086) " || true
docker network ls
df -h /opt
sha256sum -c SHA256SUMS
release="$PWD"
test ! -e /opt/news-reader
install -d -m 700 /opt/news-reader
tar -xzf deployment-kit.tar.gz -C /opt/news-reader
cd /opt/news-reader
cp .env.example .env
chmod 600 .env
install -d -o 10001 -g 10001 -m 700 data secrets
docker compose config -q
```

Retain the release directory for rollback. Review .env and [configuration](CONFIGURATION.md). Choose a new private HTTPS hostname covered by the existing wildcard for review, for example reader-review.lawipac.com. Set READER_PUBLIC_URL to the exact browser origin. Keep MINIFLUX_INSTANCE_ID unchanged. Confirm the proxy restricts review access to authorized clients. For a host-only smoke test keep the default origin and use the built-in probes. Plain HTTP login by VPS IP will fail intentionally.

## 2. Plan the application network

Stop if port 8080, the network name or the Reader project is already in use. Check for Compose overrides in the upstream .env and shell. Use a clean root shell throughout. With separate approval, create a dedicated bridge once.

```bash
docker network create reader-miniflux
```

Review examples/miniflux.override.yaml against the actual Miniflux project. Preserve every existing network and the database connection. Attach only the Miniflux service to reader-miniflux with alias miniflux. Do not attach PostgreSQL. The override example assumes the existing service uses the default network. Merge with any existing overrides and inspect the resolved configuration before applying it. No proxy route or port change is required to start the Reader privately.

After approval schedule a brief Miniflux interruption. Its existing startup migration settings still apply. Stop if an override already exists and merge it manually. Leave compose.yaml, compose.ai.yaml, .env and pgdata intact.

~~~bash
cd /opt/news-intel
test ! -e compose.override.yaml
test ! -e compose.override.yml
test ! -e docker-compose.override.yml
test ! -e docker-compose.override.yaml
docker compose ps
install -m 600 /opt/news-reader/examples/miniflux.override.yaml compose.override.yaml
docker compose config -q
docker compose -f compose.yaml -f compose.ai.yaml -f compose.override.yaml config -q
docker compose up -d --no-deps --pull never --wait miniflux
docker compose ps
docker port "$(docker compose ps -q miniflux)"
cd /opt/news-reader
~~~

Expect all three original 8086 addresses. Check the optional worker configuration only where its existing environment is installed. Never start the worker as part of this procedure. Future explicit -f invocations must include compose.override.yaml last. Omitting it can restore old port bindings.

## 3. Choose fresh installation or migration

For a fresh deployment leave data empty. For an existing Windows Reader complete [migration](MIGRATION.md) **before starting**. Install protected Studio keys when available. The Reader can start without them. Check the AI PC has approved LAN listeners before expecting generation. If you use a private review hostname, edit .env with an editor before starting. Existing Windows loopback listeners alone cannot accept VPS connections.

For this existing installation choose migration. Check for a conflicting local image tag before migration and stop if its ID differs from IMAGE_ID. Keep the old scheduler stopped. After migration run

~~~bash
cd /opt/news-reader
release=/opt/releases/3i.12a
./install.sh "$release"
./scripts/verify.sh
./scripts/status.sh
~~~

Confirm readiness on loopback before allowing proxy traffic.

## 4. Private review through www

Keep the current news.lawipac.com route on 8086. First restrict TCP 8080 to the verified www proxy address using Docker-aware ingress controls. Confirm no public NAT or IPv6 route exposes the backend. The Windows client address 192.168.1.78 is distinct from the proxy. After approval run on news

~~~bash
cd /opt/news-reader
test ! -e compose.override.yaml
install -m 600 examples/lan.override.yaml compose.override.yaml
docker compose config -q
./scripts/start.sh
./scripts/verify.sh
docker network inspect reader-miniflux --format '{{range .Containers}}{{println .Name}}{{end}}'
~~~

Expect only Reader and Miniflux. From www check readiness

~~~bash
curl -fsS -H 'Host: reader-review.lawipac.com' http://192.168.1.56:8080/api/ready
~~~

Use examples/traefik-review.yaml manually on www only after verifying private name resolution, wildcard coverage and the client IP seen by Traefik. Require the authorized workstation to reach https://reader-review.lawipac.com and a second client to be denied. Preserve Host and all paths. Keep TLS termination on websecure. If the source address is ambiguous, stop at local probes.

## 5. Public cutover requires separate approval

Confirm private Miniflux administration first. Inventory mobile clients and any Windows Reader still targeting the old hostname. The public Miniflux API will disappear. Remove the temporary review router. On news change only the Reader browser origin

~~~bash
cd /opt/news-reader
sed -i 's|^READER_PUBLIC_URL=https://reader-review.lawipac.com$|READER_PUBLIC_URL=https://news.lawipac.com|' .env
grep -Fx 'READER_PUBLIC_URL=https://news.lawipac.com' .env
docker compose config -q
./scripts/start.sh
./scripts/verify.sh
~~~

Repeat the www readiness command using Host news.lawipac.com. In /mnt/data/traefik/config/news-lawipac.yml manually change the existing news service URL from http://192.168.1.56:8086 to **http://192.168.1.56:8080**. See examples/traefik-file.yaml. Keep one router and the existing TLS settings. Verify HTTPS login, authenticated access and the absence of any public route to native Miniflux.

## 6. Alternative native administration bindings

**Do not apply the following alternatives to the active www route.** The private Miniflux hostname currently depends on the News LAN binding on port 8086. Removing it would interrupt private administration. The current signed deployment uses host sockets and a loopback container. The manual release scripts above belong to the standalone kit.

Default to SSH only. Verify the tunnel from your workstation first and open http://localhost:8086 using an unused local port 8086. This matches the existing Miniflux BASE_URL.

~~~bash
ssh -N -L 127.0.0.1:8086:127.0.0.1:8086 sp@192.168.1.56
~~~

If 100.127.254.35 is confirmed as your private overlay address, available at boot and restricted to your devices by tested access rules, optionally substitute miniflux.private.yaml below. Both choices replace all published ports. Use exactly one in place of the initial override after confirming it has no other edits.

~~~bash
cd /opt/news-intel
cmp compose.override.yaml /opt/news-reader/examples/miniflux.override.yaml
install -m 600 /opt/news-reader/examples/miniflux.ssh.yaml compose.override.yaml
docker compose config -q
docker compose up -d --no-deps --pull never --wait miniflux
docker port "$(docker compose ps -q miniflux)"
~~~

Expect only loopback 8086 plus the optional approved overlay. Verify personal access again, denial from other devices, Reader login and RSS polling. Check reboot persistence in a maintenance window.

## 7. Recovery

If review fails, stop the new Reader with ./scripts/stop.sh from /opt/news-reader. Keep data and keys. To undo only the new upstream network attachment, move the kit-created override outside the project and repeat the Miniflux-only config and up steps. This restores the original bindings. After public cutover, restoring the original public service requires explicit authorization to expose Miniflux again. Restore examples/miniflux.override.yaml to /opt/news-intel/compose.override.yaml first, recreate only Miniflux, verify 8086 from www, then revert the Traefik URL. Otherwise keep the private bindings and use a maintenance page. See [rollback](ROLLBACK.md).

- [ ] Confirm HTTPS, certificate, Reader badge and administrator access. Check provider diagnostics under Administration.
- [ ] Check login, account isolation, saved search, counts, cached bilingual playback and session recovery using approved review accounts. Complete playback can mark articles read. Use synthetic entries until live writes are approved.
- [ ] Check upgrade and rollback on a disposable copy, and verify host reboot recovery.
- [ ] Inventory existing mobile API clients, bookmarks, integrations, shared links and Miniflux-generated URLs. Preserve an authenticated private administrative route.
- [ ] With separate approval replace the old news.lawipac.com router, set the final Reader HTTPS origin and remove direct public Miniflux exposure on IPv4 and IPv6. Avoid two competing routers for the same host. Check published ports including 8086 and any NAT forwarding.
- [ ] Confirm the public host reaches the Reader, unauthorized requests cannot access Miniflux directly and RSS collection still works. Keep the old route configuration and the Windows installation available for rollback.
