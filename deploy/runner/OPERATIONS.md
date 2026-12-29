# Operator guide

Use these commands from the trusted kit only after installation approval. The runner identity is never printed by these helpers. Do not paste full logs into tickets. Status uses systemctl and may include recent job messages.

~~~bash
sudo bash admin.sh status
sudo bash install.sh verify
sudo bash admin.sh pause
sudo bash admin.sh maintenance
sudo bash admin.sh maintenance trim-cache
~~~

Pause after active work finishes. The maintenance trim targets only the dedicated rootless daemon's unused builder cache older than 48 hours with a 25 GB keep target. It is a manual operation, not a hard quota. Inspect the named synthetic volume printed by container.sh and delete only that individual volume after the test if no longer needed. Never use a global prune.

The disk timer checks every minute and requests a runner stop when the guard fails. It is not a per-job admission hook. A single write can cross the 30 GiB reserve between checks. Use a dedicated filesystem or project quotas before unbounded workloads. If space is already too low for the maintenance guard, first review disk consumers and free approved disposable artifacts manually. Investigate daemon connectivity and disk health before restarting with the documented activation command. Monitor an initial 15 GiB workspace target, 25 GB build cache and 30 GiB free reserve. Production job retention, 48-hour failure diagnostics, 14-day test artifacts and 30-day log retention need separate validation. Do not change host-wide journald retention.

For upgrades pause the runner, save the operator kit, current versions, lock, existing root-owned binaries and unit files outside the workspace. Preserve the identity separately with restrictive permissions. Validate a new input directory and rehearse on a disposable copy first. The installer is intentionally first-install only. Replace approved versioned components during a maintenance window, verify against the new lock, repeat isolation checks and resume only on success. Restore previous matching files and policy on failure. Do not automatically update binaries or reuse an existing image tag.

If the News VPS is unavailable, builds may queue for later delivery. The runner has no deployment or rollback access to that VPS.
