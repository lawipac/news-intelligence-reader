# Upgrade

Production uses the [signed deployment agent](agent/README.md). The procedure below is for standalone packages. Do not run manual replacement alongside an active deployment agent.

Keep immutable image tags and release folders. Verify the new SHA256SUMS via a trusted channel. Review release notes, migration compatibility, changes in scripts and Compose, available storage and the last tested rollback. A first install and a routine image update are different operations.

From /opt/news-reader as root, with a new release under a separate path

```bash
./scripts/backup.sh
./scripts/upgrade.sh /opt/releases/next
./scripts/verify.sh
./scripts/status.sh
```

The upgrade helper supports compatible deployment layouts. It checks digests, loads the new image without reusing a tag, stops only the Reader, snapshots state and settings, updates READER_IMAGE, then starts and checks readiness. It does not replace local scripts, change routing or update a Compose schema. For layout changes stage and review the new kit separately before switching. Stop on any error. If a backup fails the application may remain stopped. Inspect before restarting. Keep the backup path printed by the script.

Run the acceptance checklist in INSTALL.md. Do not prune the previous image. The unattended test and backup drill must use isolated storage. The pipeline does not automatically publish to a registry or deploy to a host.
