# Troubleshooting

| Symptom | Check |
|---|---|
| Image missing | Load the correct verified release. Compose deliberately disallows pulls |
| Network not found | Confirm the external network exists and only the correct Miniflux alias is present |
| HTTP 403 | Confirm HTTPS origin, port and Host. Never disable CSRF to work around a proxy mismatch |
| Login loop | Check cookie scope, Traefik routing, service identity and the private Miniflux endpoint. Do not point the Reader at its own public hostname |
| Missing key or startup failure | Restore the matching master key and original identity. Confirm UID 10001 permissions and the expected data root. Do not erase credentials |
| Studio unavailable | Check private routing, key files and the Windows listener settings. A localhost-only listener cannot accept the VPS. Check Administration → Reader build and AI services |
| High disk usage | Check per-account audio limits, old private backups and log rotation. Avoid deleting SQLite or live media files manually |
| Docker unhealthy | Run scripts/status.sh, scripts/verify.sh and docker compose logs --tail 50 reader. Redact logs before sharing. Health checks do not restart an otherwise running process by themselves |
| Private testing by IP fails | Use the approved HTTPS review hostname behind Traefik. For a process check only, use the built-in local probe |
