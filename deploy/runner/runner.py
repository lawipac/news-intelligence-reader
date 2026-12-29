"""Local-only Ubuntu provisioning. No downloads, tokens or registration on install."""

import hashlib
import ipaddress
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

KIT = Path(__file__).resolve().parent
ACCOUNT = "gitea-runner"
HOME = Path("/var/lib/gitea-runner")
BASE = Path("/opt/gitea-runner")
TOOLS = [
    "act_runner",
    "docker",
    "dockerd",
    "dockerd-rootless.sh",
    "containerd",
    "containerd-shim-runc-v2",
    "ctr",
    "docker-init",
    "docker-proxy",
    "runc",
    "rootlesskit",
    "docker-buildx",
    "docker-compose",
]
FORBIDDEN = {"192.168.1.41", "192.168.1.56", "192.168.1.78"}
MIN_FREE = 30 * 1024**3
PROFILE = "reader-rootlesskit"
UNITS = (
    "reader-docker.service",
    "reader-runner.service",
    "reader-disk.service",
    "reader-disk.timer",
)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def validate(lock):
    require(
        set(lock) == {"versions", "sha256", "image", "allow_ipv4"},
        "Unexpected manifest fields",
    )
    require(
        set(lock["versions"]) == {"runner", "engine", "buildx", "compose"},
        "Missing versions",
    )
    for version in lock["versions"].values():
        require(
            re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version),
            "Use exact stable versions",
        )
    require(len(set(lock["image"].split(":")[-1])) > 1, "Placeholder image digest")
    require(set(lock["sha256"]) == set(TOOLS), "Incomplete binary inventory")
    for h in lock["sha256"].values():
        require(
            re.fullmatch("[0-9a-f]{64}", h) and len(set(h)) > 1, "Missing SHA256 pin"
        )
    require(
        re.fullmatch(
            r"git\.lawipac\.com/lawipac/[a-z0-9._-]+@sha256:[0-9a-f]{64}", lock["image"]
        ),
        "Use a digest-pinned job image",
    )
    addresses = lock["allow_ipv4"]
    require(
        isinstance(addresses, list) and 1 <= len(addresses) <= 12,
        "Explicit egress addresses required",
    )
    for addr in addresses:
        ip = ipaddress.IPv4Address(addr)
        require(
            isinstance(addr, str)
            and str(ip) == addr
            and addr not in FORBIDDEN
            and not addr.startswith("0.")
            and not (
                ip.is_loopback
                or ip.is_unspecified
                or ip.is_link_local
                or ip.is_multicast
                or ip.is_reserved
            ),
            "Unsafe egress address",
        )


def render(stage, target):
    lock = json.loads((stage / "lock.json").read_text())
    validate(lock)
    target.mkdir(mode=0o755)
    (target / "bin").mkdir()
    (target / "cli-plugins").mkdir()
    for tool in TOOLS:
        src = stage / tool
        require(
            src.is_file() and not src.is_symlink(), "Missing or linked binary: " + tool
        )
        dest = (
            target
            / ("cli-plugins" if tool in ("docker-buildx", "docker-compose") else "bin")
            / tool
        )
        shutil.copyfile(src, dest)
        with dest.open("rb") as f:
            require(
                hashlib.file_digest(f, "sha256").hexdigest() == lock["sha256"][tool],
                "Digest mismatch: " + tool,
            )
        dest.chmod(0o755)
    (target / "lock.json").write_text(json.dumps(lock, indent=2))
    (target / "config.yaml").write_text(
        (KIT / "config.example.yaml").read_text().replace("@IMAGE@", lock["image"])
    )
    (target / "budget.conf").write_text(
        (KIT / "systemd/reader-budget.conf")
        .read_text()
        .replace("@ALLOW@", " ".join(lock["allow_ipv4"]))
    )
    for name in UNITS:
        shutil.copyfile(KIT / "systemd" / name, target / name)
    shutil.copyfile(KIT / "apparmor.profile", target / PROFILE)
    shutil.copyfile(KIT / "guard.sh", target / "bin/guard.sh")
    (target / "bin/guard.sh").chmod(0o755)


def run(*args):
    return subprocess.run(
        args, cwd="/", check=True, text=True, stdout=subprocess.PIPE
    ).stdout.strip()


def preflight():
    require(
        platform.system() == "Linux" and platform.machine() == "x86_64",
        "Linux AMD64 only",
    )
    require(
        platform.freedesktop_os_release().get("VERSION_ID") == "26.04"
        and platform.freedesktop_os_release()["ID"] == "ubuntu",
        "Ubuntu 26.04 required",
    )
    require(platform.node().split(".")[0] == "ubuntu-dev", "Wrong machine")
    require(Path("/sys/fs/cgroup/cgroup.controllers").exists(), "cgroup v2 required")
    require(
        Path("/proc/sys/kernel/apparmor_restrict_unprivileged_userns")
        .read_text()
        .strip()
        == "1",
        "Preserve AppArmor restrictions",
    )
    require(not Path("/var/run/reboot-required").exists(), "Pending reboot")
    require(shutil.disk_usage("/var/lib").free >= MIN_FREE, "Insufficient disk reserve")
    missing = [
        x
        for x in [
            "newuidmap",
            "newgidmap",
            "slirp4netns",
            "iptables",
            "useradd",
            "loginctl",
            "systemctl",
            "runuser",
            "apparmor_parser",
            "bpftool",
        ]
        if not shutil.which(x)
    ]
    require(not missing, "Missing prerequisites: " + ", ".join(missing))


def files(uid):
    return {
        **{name: Path("/etc/systemd/user") / name for name in UNITS},
        PROFILE: Path("/etc/apparmor.d") / PROFILE,
        "budget.conf": Path(
            f"/etc/systemd/system/user-{uid}.slice.d/90-reader-budget.conf"
        ),
    }


def account():
    import pwd

    entry = pwd.getpwnam(ACCOUNT)
    require(
        entry.pw_dir == str(HOME)
        and entry.pw_shell == "/usr/sbin/nologin"
        and entry.pw_uid >= 1000,
        "Unexpected account",
    )
    require(
        os.getgrouplist(ACCOUNT, entry.pw_gid) == [entry.pw_gid],
        "Unexpected group grants",
    )
    for mapping in ("subuid", "subgid"):
        rows = Path("/etc", mapping).read_text().splitlines()
        require(
            any(
                r.startswith(ACCOUNT + ":") and int(r.split(":")[-1]) >= 65536
                for r in rows
            ),
            "Missing " + mapping,
        )
    return entry.pw_uid


def provision(stage):
    import pwd

    require(not any(e.pw_name == ACCOUNT for e in pwd.getpwall()), "Account exists")
    for path in [HOME, BASE, *(v for k, v in files(0).items() if k != "budget.conf")]:
        require(not os.path.lexists(path), "Existing path: " + str(path))
    with tempfile.TemporaryDirectory(dir=BASE.parent) as tmp:
        tree = Path(tmp) / "install"
        render(stage, tree)
        run("apparmor_parser", "-Q", tree / PROFILE)
        run("useradd", "-m", "-U", "-d", HOME, "-s", "/usr/sbin/nologin", ACCOUNT)
        uid = account()
        HOME.chmod(0o700)
        require(not os.path.lexists(files(uid)["budget.conf"]), "Existing slice policy")
        tree.rename(BASE)
        user("mkdir", "-m", "700", HOME / ".docker")
        user("ln", "-s", BASE / "cli-plugins", HOME / ".docker/cli-plugins")
        for name, path in files(uid).items():
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("xb") as dest:
                dest.write((BASE / name).read_bytes())
        run("apparmor_parser", "-a", files(uid)[PROFILE])
        run("systemctl", "daemon-reload")
        run("loginctl", "enable-linger", ACCOUNT)
        run("systemctl", "start", f"user@{uid}.service")
        user("systemctl", "--user", "daemon-reload")
        try:
            user("systemctl", "--user", "enable", "--now", UNITS[0])
            verify()
            user("systemctl", "--user", "enable", "--now", "reader-disk.timer")
        except Exception:
            try:
                user(
                    "systemctl",
                    "--user",
                    "disable",
                    "--now",
                    "reader-disk.timer",
                    UNITS[0],
                )
            finally:
                run("loginctl", "disable-linger", ACCOUNT)
            raise
        print("Rootless engine ready. Runner remains disabled and unregistered.")


def user(*args):
    uid = account()
    return run(
        "runuser",
        "-u",
        ACCOUNT,
        "--",
        "env",
        "-i",
        f"HOME={HOME}",
        f"USER={ACCOUNT}",
        f"PATH={BASE}/bin:/usr/sbin:/usr/bin:/bin",
        f"XDG_RUNTIME_DIR=/run/user/{uid}",
        f"DOCKER_HOST=unix:///run/user/{uid}/docker.sock",
        *args,
    )


def limits(cg, uid):
    quota, period = (cg / "cpu.max").read_text().split()
    require(quota != "max" and int(quota) == 3 * int(period), "CPU limit missing")
    for name, expected in [
        ("memory.max", 6 * 1024**3),
        ("memory.swap.max", 0),
        ("pids.max", 2048),
    ]:
        require(
            (cg / name).read_text().strip() == str(expected), "Limit missing: " + name
        )
    # systemd can attach the slice policy to its descendant user manager.
    filters = run("bpftool", "cgroup", "show", cg / f"user@{uid}.service", "effective")
    require("cgroup_inet_egress" in filters, "No egress BPF filter")
    require("cgroup_inet_ingress" in filters, "No ingress BPF filter")


def verify():
    uid = account()
    lock = json.loads((BASE / "lock.json").read_text())
    validate(lock)
    for tool, h in lock["sha256"].items():
        path = (
            BASE
            / ("cli-plugins" if tool in ("docker-buildx", "docker-compose") else "bin")
            / tool
        )
        with path.open("rb") as f:
            require(
                hashlib.file_digest(f, "sha256").hexdigest() == h,
                "Installed binary drift: " + tool,
            )
    for name, path in files(uid).items():
        require(
            path.read_bytes() == (BASE / name).read_bytes(), "Policy drift: " + name
        )
    cg = Path(f"/sys/fs/cgroup/user.slice/user-{uid}.slice")
    limits(cg, uid)
    user(BASE / "bin/guard.sh")
    for key, command in {
        "engine": ["docker", "version", "--format", "{{.Server.Version}}"],
        "runner": ["act_runner", "--version"],
        "buildx": ["docker", "buildx", "version"],
        "compose": ["docker", "compose", "version"],
    }.items():
        output = user(*command)
        require(
            re.search(
                r"(?<![0-9.])" + re.escape(lock["versions"][key]) + r"(?![0-9.])",
                output,
            ),
            "Version mismatch: " + key,
        )
        print(key, lock["versions"][key])


def main(args):
    os.umask(0o022)
    if args == ["plan"]:
        print(
            "ubuntu-dev only | gitea-runner | 3 CPU | 6 GiB | 30 GiB reserve | no registration"
        )
    elif args == ["preflight"]:
        preflight()
    elif len(args) == 2 and args[0] == "validate":
        with tempfile.TemporaryDirectory() as tmp:
            render(Path(args[1]).resolve(), Path(tmp) / "preview")
        print("Bundle verified offline")
    else:
        require(
            os.name == "posix" and os.geteuid() == 0,
            "Root required for host operations",
        )
        preflight()
        if len(args) == 2 and args[0] == "install":
            provision(Path(args[1]).resolve())
        elif args == ["verify"]:
            verify()
        else:
            raise ValueError("Use plan, preflight, validate DIR, install DIR or verify")


if __name__ == "__main__":
    main(sys.argv[1:])
