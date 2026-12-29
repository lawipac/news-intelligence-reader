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

If a public cutover must be reversed, restore the previous Traefik routing under separate approval, remove competing routers, and confirm legitimate client access. Stop the VPS Reader before resuming Windows background work. No Miniflux database restoration is involved.
