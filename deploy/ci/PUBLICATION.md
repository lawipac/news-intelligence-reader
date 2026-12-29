# Versioned Reader images

## Publication boundary

Only the trusted dispatcher with the main argument and --publish flag calls publisher.py. The workflow checks the receipt. No credential enters the checkout, job, Docker build context or image. The service account can read its package credential. Treat this account and the administrator-installed dispatcher as trusted. Keep write access to workflows restricted. The temporary Gitea job token continues to fetch source only.

The registry path is git.lawipac.com/lawipac/news-intelligence-reader. Tags combine v, deploy/VERSION and the full main commit separated by a hyphen. No floating tag is updated. The publisher serializes requests and checks the remote manifest before uploading. A recorded release is reused only after rechecking its original digest. Use a new commit for a replacement. Administrators with package write rights can still change tags outside this publisher. Trust verified digest references for rollback.

Gitea uses organization visibility for packages even when the source repository is private. A limited organization permits unrestricted signed-in users to download packages. The image contains Python source. Review visibility before enabling uploads. A write:package credential can affect other packages writable by its owner. Revoke it in Gitea if the host is compromised.

## Operator setup

1. Verify deploy/ci with the offline tests in README.md. Install the reviewed dispatcher.py and publisher.py together in /opt/gitea-runner/ci as administrator-owned files. Use a separate trusted operator process for provisioning credentials.
2. The runner account owns /var/lib/gitea-runner/reader-publication with mode 0700. Its auth file contains a registry username and package-only token separated by a colon, mode 0600. Never put it in a command argument or workflow. The publisher uses HTTPS for ranged 512 KiB OCI uploads and digest downloads. It checks every layer and loads an OCI archive into rootless Docker. No Docker login is persisted.
3. When the runner is idle, install publication.conf in /etc/systemd/user/reader-ci.service.d/ and reload the runner user manager. Restart just reader-ci.service. Install the matching workflow. Confirm a successful main run returns both the tag and the digest. A missing receipt fails the workflow.
4. To suspend publication, disable the workflow, let the running task finish and restore the previous build-only service and workflow together. Revoking the package credential leaves stored releases intact.

## Retention and rollback

The service keeps releases.json in its private state directory with SHA, platform manifest ID, tag, registry digest and publication time. Back up this ledger separately from the credential. Export verified digest references to the release record. To protect a production, rollback or audit image, list its sha256 digest in pins, one per line.

After each publication or verification the service refreshes retention-review.json. Keep the newest ten verified releases, all releases younger than 30 days and pinned digests. Older unpinned tags are review candidates. The publisher never deletes packages. Check references and backups before any operator retirement. Monitor registry storage and local Docker cache independently.

To rehearse a rollback, run the following in the same restricted runner user environment with its rootless DOCKER_HOST, PATH and private TMPDIR. Use a previously recorded full commit.

~~~sh
python3 -IB /opt/gitea-runner/ci/publisher.py verify "$PREVIOUS_COMMIT"
~~~

Verification refuses an absent or altered release, pulls the recorded digest, checks its configuration, architecture, runtime user and revision, and imports the Reader factory in a read-only container without a network or persistent volumes. It never starts the Reader service. Each layer is downloaded and checked before the local import. This is an image rehearsal only.

The deployment kit uses pull_policy never. A future approved deployment must pre-pull the digest with separate read-only credentials and verify the recorded image ID before setting READER_IMAGE. Check data migration compatibility and retain the matching data backup and environment. Follow [the restoration guide](../ROLLBACK.md) if a data restore is required. A previous image alone cannot reverse a database migration.
