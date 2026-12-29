# Move Reader state from Windows to Linux

Use a separate maintenance window after approval. No live files are in the deployment kit. Keep the old installation available but do not run two background schedulers against the same accounts. This procedure never exports Miniflux or PostgreSQL.

1. Confirm the source runs the matching Reader build. Record the current data path, secret root, active workspace counts and stable identity privately. Finish current work and stop the source Reader. Do not stop Miniflux or the Studios.
2. From the Windows repository root use Python 3.12. Choose a new directory outside Git with a private ACL. For example, with an existing private parent directory run

```powershell
$bundle = Join-Path $env:LOCALAPPDATA 'NewsIntelligenceReader/reader-transfer-01'
.\\backend\\.venv\\Scripts\\python.exe deploy/migration/snapshot.py export $bundle --data .\\data
.\\backend\\.venv\\Scripts\\python.exe deploy/migration/snapshot.py verify $bundle
```

3. The tool snapshots SQLite with the backup API, checks SQLite integrity and recording digests, and records file checksums and table counts. Data paths inside this bundle are relative. A stopped source is essential for consistency across databases and audio files. Treat the bundle as sensitive. Verify the manifest hash through a trusted channel. Transfer the bundle to a fresh protected directory such as /opt/reader-transfer via encrypted transport.
4. Transfer the **matching** master.v1 from the secrets subdirectory of the configured Windows account secret root separately. Put it at /opt/news-reader/secrets/secrets/master.v1. It must remain the original 32 binary bytes. Do not generate a replacement. Keep MINIFLUX_INSTANCE_ID equal to the original HTTPS origin. Install provider key files separately if available. Never package the Windows .env. Keep credentials out of command lines and logs.
5. After verifying the release checksums, load the supplied image into a clean Docker host and verify its ID. From /opt/news-reader as root, with the release variable pointing to the verified release directory, run

```bash
set -eu
docker load -i "$release/reader-linux-amd64.tar.gz"
tag=$(cat "$release/IMAGE")
test "$(docker image inspect -f '{{.Id}}' "$tag")" = "$(cat "$release/IMAGE_ID")"
test "$(stat -c %s secrets/secrets/master.v1)" = 32
test -z "$(ls -A data)"
chown -R 10001:10001 /opt/reader-transfer data secrets
chmod -R u=rwX,go= /opt/reader-transfer data secrets
docker run --rm --network none -v /opt/reader-transfer:/bundle:ro "$tag" python /app/migration/snapshot.py verify /bundle
docker run --rm --network none -v /opt/reader-transfer:/bundle:ro -v "$PWD/data:/data" "$tag" python /app/migration/snapshot.py restore /bundle
```

6. Start with the private review route. The application validates existing encrypted credentials before serving. Retain the backup if startup fails. Compare counts and sample cached playback with permission. Re-authenticate in the new HTTPS origin. Browser-local preferences or storage that never reached the Reader server cannot be recovered by copying SQLite. Keep old device sessions in mind and revoke them via the account controls if needed.
7. When approved, perform the cutover. Keep the Windows service stopped while the VPS scheduler is active. Store the backup and encryption key securely in separate locations. Restore only from trusted, authenticated copies.
