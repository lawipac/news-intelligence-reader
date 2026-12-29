# Rollback and restoration

First restrict traffic and stop all writers. Confirm a known good backup and matching previous image are available. If the image was pruned, verify the retained release and load the original image. Review data created since the backup before restoring. Restoring a snapshot replaces the active Reader data and secrets together. It does not undo upstream account, subscription or read/star changes.

```bash
cd /opt/news-reader
./scripts/stop.sh
ls -lt backups
./scripts/rollback.sh backups/REPLACE-WITH-APPROVED-SNAPSHOT
./scripts/verify.sh
```

Only use a trusted local backup made by scripts/backup.sh or the upgrade script. Verify checksums against an independent copy and allow space for staging and a second backup. The rollback script invokes restore.sh. It checks the archived image ID, stages the archive, snapshots the current installation and retains its previous directories, then restores the archived data, secrets, environment and Compose configuration. It leaves the scripts in place. Never merge databases or substitute a new master key. A failed operation requires reviewing the active directories and the last backup path before starting again.

## Production origin rollback

For an image regression follow the [agent recovery procedure](agent/README.md). For an origin failure, restrict public requests at Traefik first. Keep native Miniflux private. The pre-cutover public route returned 403.

Under separate approval, record timer state, suspend deployments, wait for idle and verify the protected pre-cutover manifests and current image. Follow the root-only ROLLBACK.md in the News pre-cutover backup. Restore only READER_PUBLIC_URL to the private review origin after confirming the restricted review route. Validate Compose and recreate only the Reader with its current digest and data. Confirm review access from the authorized workstation, anonymous admin denial, private Miniflux access and public rejection over both protocols. Resume previously active timers after validation. Never revert DNS to the stale direct VPS address or restore databases for an origin change.

Stop the VPS Reader before resuming Windows background work. No Miniflux database restoration is involved.
