# Reader build host · 3I.12D.3–4

**Offline review kit. No workflow is installed by copying this directory.** This kit targets ubuntu-dev (192.168.1.41), Ubuntu 26.04 AMD64. It does not need a Gitea token to stage or test. Use an operator-controlled copy outside any runner workspace.

| Step | Guide | Outcome |
|---|---|---|
| Review | [Security](SECURITY.md) | Inspect host, trust and resource boundaries |
| Rehearse | [Verification](VERIFICATION.md) | Synthetic tests with no access to services |
| Stage and install after approval | [Installation](INSTALL.md) | Rootless engine and inactive runner |
| Operate | [Operations](OPERATIONS.md) | Status, pause, maintenance and incident response |
| Retire | [Rollback](UNINSTALL.md) | Stop the new services and preserve runner state |

The reviewed design keeps the News VPS deployment agent independent. This host builds and tests one trusted Reader revision at a time. Future publication requires a separate CI workflow and a scoped credential. Gitea runner registration, live verification, production deployment and upgrades are separate approval gates.

No live artifacts or credentials ship here. Supply trusted Linux binaries and a reviewed lock file through the later staging process. The example manifest intentionally fails validation. The ZIP contains the installation scripts and templates, not a bootable VM or an installed runner.

For a local rehearsal on Linux from this directory use

~~~sh
python3 -IB runner.py plan
python3 -B -m unittest discover -s tests -v
bash tests/guard-test.sh
~~~

For the Windows repository use backend's virtual environment for the Python checks and Git Bash for the shell checks. Never run an install command during rehearsal.
