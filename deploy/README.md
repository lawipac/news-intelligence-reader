# News Intelligence Reader · Linux deployment kit

Application v3H.26 · package 1.0.1 · Phase 3I.12A · Linux AMD64 · one FastAPI worker serving Vue and the API. No model weights, inference servers, GPU runtime, Miniflux or PostgreSQL in the image.

[Installation](INSTALL.md) · [Configuration](CONFIGURATION.md) · [Migration](MIGRATION.md) · [Upgrades](UPGRADE.md) · [Rollback](ROLLBACK.md) · [Security](SECURITY.md) · [Troubleshooting](TROUBLESHOOTING.md) · [Test record](VERIFICATION.md)

## Network plan

Traefik terminates HTTPS for news.lawipac.com. The Reader on 192.168.1.56 reaches Miniflux by Docker DNS on a dedicated application network. Keep PostgreSQL only on the database network. Miniflux still needs outbound RSS access. The Studios stay on 192.168.1.78. Only the Reader contacts them.

The default configuration publishes the Reader on host loopback and disables Traefik discovery. Nothing here edits the existing proxy, certificates, firewall, DNS or Miniflux configuration automatically.

## Release engineering

Use a clean reviewed checkout, Git, Docker Engine with Buildx, uv, Python 3.12 and a Linux AMD64 build target. Check deploy/VERSION, the frontend badge and the backend health version together. Select a new immutable tag even for a packaging-only rebuild. Build from the repository root.

```sh
bash deploy/build/package.sh
```

On a Windows builder with Docker configured for Linux use deploy/build/package.ps1. The Dockerfile uses a restricted context, the accounts build, npm ci and a frozen uv export. Keep local secrets outside the allowlist. The package scripts run backend tests and lint, then build and export the image. Verify the release separately before publication.

```sh
sudo env DURATION=14400 sh deploy/tests/container.sh "news-intelligence-reader:$(cat deploy/VERSION)"
```

For subsequent upgrades also set PREVIOUS_IMAGE to the previous local tag. The isolated tests use empty storage, no networking and no published ports. They leave a disposable synthetic Docker volume for inspection. The container test requires Docker volume subpaths and performs ownership changes inside a fresh volume. See deploy/runner in the repository for the separate ubuntu-dev installation kit. Inspect the generated manifest, dependency inventory and checksums. Transfer the release directory via a trusted private channel. Never include a migration archive. No registry push or remote deployment is part of these commands.

Generated releases live under deploy/releases and stay outside Git. Production requires only Docker with Compose v2, Bash, standard Linux utilities and the release files. The tools that export and verify data run inside the supplied image on Linux.
