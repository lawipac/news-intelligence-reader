"""Fixed Reader-only Compose adapter. No arbitrary release commands."""

import hashlib
import json
import os
import shutil
import subprocess
import tempfile
import time
from datetime import UTC, datetime
from pathlib import Path

from agent import atomic
from release import IMAGE, validate


def reference(record):
    return IMAGE + "@" + validate(record)["digest"]


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def entries(root):
    for name in ("data", "secrets", ".env", "compose.yaml", "compose.override.yaml"):
        base = root / name
        if name == "compose.override.yaml" and not base.exists():
            continue
        if base.is_symlink() or not base.exists():
            raise ValueError("Unsafe backup path")
        for file in base.rglob("*") if base.is_dir() else [base]:
            if (
                file.is_symlink()
                or file.is_junction()
                or not (file.is_file() or file.is_dir())
            ):
                raise ValueError("Unsafe storage")
            if file.is_file():
                yield file


def snapshot(root):
    # Reader must be stopped. Include SQLite sidecars, metadata and every key.
    parent = root / "backups"
    parent.mkdir(mode=0o700, exist_ok=True)
    past = sorted(parent.glob("agent-*/checksums.json"))
    old = past[-1].parent if past else None
    dest = parent / ("agent-" + str(time.time_ns()))
    dest.mkdir(mode=0o700)
    hashes = {}
    for src in entries(root):
        rel = src.relative_to(root)
        target = dest / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        checksum = sha(src)
        if (
            old
            and src.suffix == ".wav"
            and (old / rel).is_file()
            and sha(old / rel) == checksum
        ):
            os.link(old / rel, target)
        else:
            shutil.copy2(src, target)
        if sha(target) != checksum:
            raise ValueError("Backup verification failed")
        hashes[rel.as_posix()] = checksum
    atomic(dest / "checksums.json", hashes)
    atomic(
        parent / "retention-review.json",
        backup_review([p.parent for p in past] + [dest]),
    )
    return dest


def backup_review(paths):
    """Never prune automatically. Protect seven recent and four older weekly points."""
    ordered = sorted(paths, reverse=True)
    weeks = set()
    review = []
    for path in ordered[7:]:
        stamp = int(path.name.removeprefix("agent-")) / 1e9
        week = datetime.fromtimestamp(stamp, UTC).isocalendar()[:2]
        if week not in weeks and len(weeks) < 4:
            weeks.add(week)
        else:
            review.append(path.name)
    return review


class Compose:
    def __init__(self, root):
        self.root = Path(root)
        self.view = self.root / "deployment/view"

    def docker(self, *args, timeout=120):
        return (
            subprocess.run(
                ["docker", *args],
                cwd=self.root,
                check=True,
                capture_output=True,
                timeout=timeout,
                env={
                    "PATH": "/usr/bin:/bin",
                    "HOME": "/root",
                    "DOCKER_CONFIG": "/etc/reader-deploy/registry",
                },
            )
            .stdout.decode()
            .strip()
        )

    def compose(self, *args, **kwargs):
        return self.docker("compose", "--project-name", "news-reader", *args, **kwargs)

    def probe(self, flag):
        return self.compose(
            "exec", "-T", "reader", "python", "/app/probe.py", flag, timeout=22
        )

    def idle(self):
        return self.probe("--idle") == "idle"

    def dependencies(self):
        report = json.loads(self.probe("--dependencies"))
        if not isinstance(report, dict):
            raise TypeError("Invalid dependency response")
        return {
            name: report.get(name) is True
            for name in ("Miniflux", "English", "Translation", "Mandarin")
        }

    def drain(self, on):
        marker = self.view / "drain"
        if on:
            atomic(marker, True, True)
        else:
            marker.unlink(missing_ok=True)

    def health(self, record):
        cid = self.compose("ps", "-q", "reader")
        if not cid:
            raise RuntimeError("Reader missing")
        state = json.loads(self.docker("inspect", "--format", "{{json .State}}", cid))
        if not state["Running"] or state["Health"]["Status"] != "healthy":
            raise RuntimeError("Reader unhealthy")
        if self.docker("inspect", "--format", "{{.Config.Image}}", cid) != reference(
            record
        ):
            raise RuntimeError("Wrong running release")
        self.probe("--ready")

    def observe(self, record):
        cid = self.compose("ps", "-q", "reader")
        for _ in range(10):
            time.sleep(30)
            self.health(record)
            if (
                self.compose("ps", "-q", "reader") != cid
                or self.docker("inspect", "--format", "{{.RestartCount}}", cid) != "0"
            ):
                raise RuntimeError("Reader restarted")

    def space(self):
        size = sum(p.stat().st_size for p in entries(self.root))
        if shutil.disk_usage(self.root).free < size + 10 * 1024**3:
            raise RuntimeError("Insufficient disk space")

    def preflight(self, current, target):
        self.space()
        self.health(current)
        self.compose("config", "-q")
        self.docker("image", "inspect", "--format", "{{.Id}}", reference(current))
        ref = reference(target)
        self.docker("pull", "--platform", "linux/amd64", ref, timeout=600)
        info = json.loads(self.docker("image", "inspect", ref))[0]
        cfg = info["Config"]
        if (
            info["Os"],
            info["Architecture"],
            cfg["User"],
            cfg["Labels"]["org.opencontainers.image.revision"],
        ) != ("linux", "amd64", "10001:10001", target["revision"]):
            raise RuntimeError("Candidate identity mismatch")
        self.docker(
            "run",
            "--rm",
            "--network=none",
            "--read-only",
            "--cap-drop=ALL",
            "--security-opt=no-new-privileges",
            "--pids-limit=512",
            "--tmpfs=/tmp",
            "--memory=512m",
            ref,
            "python",
            "-c",
            "from app.deployment import create; from pathlib import Path; assert Path('../frontend/dist/index.html').is_file()",
        )
        self.space()

    def backup(self):
        self.compose("stop", "reader")
        snapshot(self.root)

    def start(self, record):
        ref = reference(record)
        env = self.root / ".env"
        lines = env.read_text().splitlines()
        if sum(line.startswith("READER_IMAGE=") for line in lines) != 1:
            raise ValueError("Ambiguous image setting")
        with tempfile.NamedTemporaryFile("w", dir=self.root, delete=False) as f:
            for line in lines:
                print(
                    "READER_IMAGE=" + ref if line.startswith("READER_IMAGE=") else line,
                    file=f,
                )
            f.flush()
            os.fsync(f.fileno())
        os.replace(f.name, env)
        if self.compose("config", "--images") != ref:
            raise ValueError("Unexpected Compose image")
        self.compose(
            "up",
            "-d",
            "--no-deps",
            "--pull",
            "never",
            "--wait",
            "--wait-timeout",
            "120",
            "reader",
            timeout=165,
        )
