"""One deployment transaction per invocation. No remote commands or data restores."""

import json
import os
import subprocess
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path

from release import eligible, validate, verify


def atomic(path, value, public=False):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as f:
        json.dump(value, f)
        f.flush()
        os.fsync(f.fileno())
        if public:
            os.chmod(f.name, 0o644)
    os.replace(f.name, path)
    if os.name == "posix":
        fd = os.open(path.parent, os.O_RDONLY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)


@contextmanager
def exclusive(path):
    with path.open("a+b") as file:
        if os.name == "nt":
            import msvcrt

            msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


class Agent:
    def __init__(self, root, key, host, clock=time.time):
        self.root = Path(root)
        self.file = self.root / "state.json"
        self.key = key
        self.host = host
        self.clock = clock

    def initialize(self, envelope):
        # Explicit one-time bootstrap for an already verified installation.
        if self.file.exists():
            raise FileExistsError(self.file)
        release = verify(envelope, self.key)
        self.host.health(release)
        self.s = {
            "current": release,
            "previous": None,
            "retained": [],
            "sequence": release["sequence"],
            "phase": "idle",
            "paused": True,
            "blocked": False,
            "failed": [],
            "history": [],
            "pending": None,
            "since": None,
        }
        self.record("paused")

    def record(self, state):
        now = int(self.clock())
        s = self.s
        item = {"state": state, "at": now, "revision": s["current"]["revision"]}
        if not s["history"] or any(
            item[k] != s["history"][-1][k] for k in ("state", "revision")
        ):
            s["history"].append(item)
        s["history"] = [e for e in s["history"] if now - e["at"] < 180 * 86400]
        s["last"] = item
        atomic(self.file, s)
        atomic(
            self.root / "view/status.json",
            dict(
                **item,
                automatic=not s["paused"],
                rollback=bool(s["previous"]),
                update=bool(s["pending"]),
                dependencies=s.get("dependencies", {}),
                history=s["history"][-8:],
            ),
            True,
        )
        return state

    def run(self, action, envelope=None):
        with exclusive(self.root.parent / ".maintenance.lock"):
            self.s = s = json.loads(self.file.read_text())
            validate(s["current"])
            if action == "status":
                return s
            if action == "history":
                return s["history"]
            if action == "verify":
                self.host.health(s["current"])
                return self.availability()
            if action in ("dry-run", "check"):
                return self.check(envelope)
            if s["blocked"]:
                return "blocked"
            if s["phase"] != "idle":
                return self.recover()
            if action in ("pause", "resume"):
                s["paused"] = action == "pause"
                return self.record("paused" if s["paused"] else "checking")
            if action not in ("update", "poll", "rollback"):
                raise ValueError("Unknown operation")
            if s["paused"] and action == "poll":
                return "paused"
            manual = action == "rollback"
            if manual:
                if not s["previous"] or not s["current"]["rollback_compatible"]:
                    return "unavailable"
                target = validate(s["previous"])
            else:
                result = self.check(envelope)
                if result != "eligible":
                    if result == "healthy":
                        s.update(pending=None, since=None)
                        result = self.availability()
                    return self.record(result)
                target = verify(envelope, self.key)
            if s["pending"] != target:
                s.update(pending=target, since=int(self.clock()))
            try:
                self.host.preflight(s["current"], target)
            except (OSError, RuntimeError, ValueError, subprocess.SubprocessError):
                return self.record("failed")
            s["prior_dependencies"] = self.availability()
            if not self.host.idle():
                return self.defer()
            s.update(phase="draining", manual=manual)
            self.record("updating")
            try:
                self.host.drain(True)
                if not self.host.idle():
                    self.host.drain(False)
                    s["phase"] = "idle"
                    return self.defer()
                s["phase"] = "backing-up"
                self.record("updating")
                self.host.backup()
                s["phase"] = "switching"
                self.record("updating")
                self.host.start(target)
                self.host.health(target)
                self.host.drain(False)
                self.host.observe(target)
            except Exception:  # noqa: BLE001 - all interrupted operations use the same durable journal
                return self.recover()
            old = s["current"]
            s["retained"] = list(dict.fromkeys([old["digest"], *s["retained"]]))[:3]
            if manual:
                s["failed"].append(old["digest"])
            s.update(
                phase="idle",
                current=target,
                previous=None if manual else old,
                sequence=max(s["sequence"], target["sequence"]),
                pending=None,
                since=None,
            )
            return self.record("rolled-back" if manual else self.availability())

    def availability(self):
        try:
            checks = self.host.dependencies()
        except (
            OSError,
            RuntimeError,
            TypeError,
            ValueError,
            subprocess.SubprocessError,
        ):
            checks = {}
        self.s["dependencies"] = checks
        return "healthy" if checks and all(checks.values()) else "degraded"

    def check(self, envelope):
        target = verify(envelope, self.key)
        s = self.s
        if target == s["current"]:
            self.host.health(target)
            return "healthy"
        if target["digest"] in s["failed"]:
            return "failed"
        if (
            target["sequence"] <= s["sequence"]
            or target["digest"] == s["current"]["digest"]
        ):
            raise ValueError("Release replay")
        if not eligible(s["current"], target):
            return "blocked"
        return "eligible"

    def defer(self):
        return self.record(
            "overdue" if self.clock() - self.s["since"] >= 1800 else "deferred"
        )

    def recover(self):
        s = self.s
        try:
            if s["phase"] != "draining":
                self.host.drain(True)
                self.host.start(s["current"])
                self.host.health(s["current"])
            self.host.drain(False)
        except Exception:  # noqa: BLE001 - never continue after a failed recovery
            s.update(paused=True, blocked=True)
            return self.record("blocked")
        switched = s["phase"] == "switching"
        if switched:
            s["failed"].append(s["pending"]["digest"])
        s.update(phase="idle", pending=None, since=None)
        return self.record("rolled-back" if switched else "failed")
