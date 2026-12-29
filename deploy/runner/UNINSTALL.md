# Stop, rollback and retire

1. Pause new work in Gitea and wait for active jobs. Revoke the runner registration through repository settings only after separate approval. For suspected compromise immediately revoke affected credentials and keep logs private.
2. From a trusted kit run the following after approval. It stops and disables only the Reader runner, its disk timer and its private Docker user service, then disables lingering for this account.

~~~bash
sudo bash admin.sh retire preserve-state
~~~

3. Confirm no runner job or nested daemon remains. Check unrelated service status against the pre-install inventory. Keep the rootless engine data, registration identity and policy protected. Retirement retains files and user account for investigation or reactivation.
4. On an incomplete setup, inspect the recorded progress first. When startup verification fails the installer attempts to disable the engine, disk timer and lingering. Earlier failures can leave the service user, files, a loaded AppArmor profile or lingering. If the user manager never started, inspect it before issuing disable commands. Never restart unrelated services. Do not rerun over existing paths.
5. For complete removal after separate authorization, record the dedicated numeric UID. Compare the installed unit files and profile against this kit. After all tasks stop, unload only the reader-rootlesskit profile with apparmor_parser -R using its installed path. Archive the four reader-* units listed in this kit from /etc/systemd/user, /etc/apparmor.d/reader-rootlesskit, /etc/systemd/system/user-UID.slice.d/90-reader-budget.conf and /opt/gitea-runner. Remove only verified kit files and reload systemd. Remove the dedicated account only after preserving its required data and checking subordinate mappings. Preserve unrelated drop-ins, shared packages, existing services and other users. Never recycle the UID while any policy or files still reference it.

Before reactivation inspect credentials, restore any lost policy and validate updated binaries. Restore lingering for the dedicated account and start its user manager. Enable only reader-docker.service and reader-disk.timer first, run verification and repeat the live approval checklist before enabling reader-runner.service.
