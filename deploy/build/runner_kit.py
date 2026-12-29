"""Export a deterministic, source-only review kit. Never walk the runner home."""

import hashlib
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

FILES = [
    "README.md",
    "INSTALL.md",
    "SECURITY.md",
    "OPERATIONS.md",
    "UNINSTALL.md",
    "VERIFICATION.md",
    "admin.sh",
    "guard.sh",
    "install.sh",
    "runner.py",
    "apparmor.profile",
    "config.example.yaml",
    "lock.example.json",
    "systemd/reader-budget.conf",
    "systemd/reader-disk.service",
    "systemd/reader-disk.timer",
    "systemd/reader-docker.service",
    "systemd/reader-runner.service",
    "tests/guard-test.sh",
    "tests/smoke.yaml.example",
    "tests/test_kit.py",
]
BASE = Path(__file__).resolve().parents[1]
PREFIX = "reader-runner-kit/"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def package(target):
    entries = {}
    source = BASE / "runner"
    for name in FILES:
        p = source / name
        if p.is_symlink() or not p.resolve().is_relative_to(source.resolve()):
            raise ValueError(name)
        entries[name] = p.read_bytes().replace(b"\r\n", b"\n")
    entries["SHA256SUMS"] = "".join(
        f"{digest(data)}  {name}\n" for name, data in sorted(entries.items())
    ).encode()
    with ZipFile(target, "x") as archive:
        for name, data in sorted(entries.items()):
            info = ZipInfo(PREFIX + name)
            info.create_system = 3
            info.external_attr = (0o100755 if name.endswith(".sh") else 0o100644) << 16
            archive.writestr(info, data, compress_type=ZIP_DEFLATED)
    with ZipFile(target) as archive:
        if archive.testzip() or len(archive.namelist()) != len(entries):
            raise ValueError("Invalid archive")
        for name, data in entries.items():
            if archive.read(PREFIX + name) != data:
                raise ValueError(name)
    print(digest(target.read_bytes()), target)


if __name__ == "__main__":
    folder = BASE / "releases"
    folder.mkdir(exist_ok=True)
    package(folder / "ubuntu-dev-runner-3i.12d.4.zip")
