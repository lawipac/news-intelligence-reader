# Reader CI on ubuntu-dev

A push to Gitea main runs .gitea/workflows/reader.yml. GitHub is a mirror. The job waits for the local dispatcher and reports its result. The trusted dispatcher handles [versioned publication](PUBLICATION.md) after testing. No pull request triggers, production secrets or deployment steps are included.

The runner account has one slot. The Actions job stays offline without a Docker socket. Its short-lived token travels through the job's private shared memory into the trusted dispatcher. That service can access rootless Docker, so its scripts and Dockerfile must remain administrator-owned. Only the fixed Gitea API origin receives the token. The dispatcher checks the current branch head and fetches an archive by exact SHA. A superseded run may fail the head check. No repository workflow can update the installed dispatcher automatically. Limit workflow write access to trusted maintainers.

The CI Dockerfile builds with networking disabled and locally staged wheels and npm packages. It checks lint, types, Vitest, the accounts build, Ruff, pytest and deployment snapshot tests. The final Linux AMD64 image runs as 10001:10001. A disconnected, read-only smoke container imports the factory and checks the bundled HTML. This does not exercise browser automation or live accounts.

## Maintenance

1. Review dependencies and operator code outside the runner. Run `python3 stage.py /path/to/reviewed/repo /path/to/empty/staging` as the staging operator. Preserve the matching backend/uv.lock, backend/pyproject.toml and frontend/package-lock.json under their relative paths in staging. Never merge wheel directories across lock revisions.
2. Run `python3 images.py python` and `python3 images.py node` separately. Pipe each binary stream to the dedicated runner's rootless `docker load` with shell pipefail enabled. Do not use the system engine.
3. When idle, install the reviewed staging tree, dispatcher.py and Dockerfile as administrator-owned, runner-readable files in /opt/gitea-runner/ci. Install reader-ci.service in /etc/systemd/user. Reload the runner user manager and enable and start reader-ci.service. For a rehearsal use verify/reader-ci in both the installed service argument and the temporary branch workflow trigger. Revert both to main for activation.
4. Check Actions and the user service journal for failures. Review lock changes and restage before retrying. Images remain local as `news-intelligence-reader:ci-<full SHA>`. Monitor storage and retire reviewed obsolete CI tags only. Disk protection stops jobs at the existing reserve.
5. To pause, disable the workflow in Gitea and let the current job finish. Stop and disable reader-ci.service as the runner user. Keep the original runner, Docker service, network restrictions and existing images. Restore the prior reviewed kit before re-enabling.

Offline helper checks run with `python -B -m unittest discover -s deploy/ci` from the repository root.
