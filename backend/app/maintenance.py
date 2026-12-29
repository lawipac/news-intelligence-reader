"""Single-worker deployment barrier. The app only reads the host control mount."""

import json
import os
import re
from pathlib import Path

from fastapi import HTTPException

STATES = {
    "healthy",
    "degraded",
    "paused",
    "deferred",
    "overdue",
    "checking",
    "updating",
    "rolled-back",
    "blocked",
    "failed",
    "unavailable",
}


def directory():
    value = os.getenv("READER_OPERATIONS_DIR")
    return Path(value) if value else None


def draining():
    root = directory()
    if not root:
        return False
    try:
        return (root / "drain").is_file()
    except OSError:
        return True


def status():
    root = directory()
    unavailable = {"state": "unavailable", "history": []}
    if not root:
        return unavailable
    try:
        with (root / "status.json").open("rb") as f:
            data = json.loads(f.read(16384))

        def event(row):
            state = row["state"]
            stamp = row["at"]
            rev = row.get("revision", "")
            if (
                state not in STATES
                or type(stamp) is not int
                or not 0 < stamp < 10**11
                or not re.fullmatch(r"(?:[0-9a-f]{40})?", rev)
            ):
                raise ValueError
            return {"state": state, "at": stamp, "revision": rev}

        return {
            **event(data),
            "automatic": data["automatic"] is True,
            "rollback": data["rollback"] is True,
            "update": data["update"] is True,
            "dependencies": {
                k: data.get("dependencies", {}).get(k) is True
                for k in ("Miniflux", "English", "Translation", "Mandarin")
                if k in data.get("dependencies", {})
            },
            "history": [event(e) for e in data["history"][-8:]],
        }
    except (OSError, KeyError, TypeError, ValueError):
        return unavailable


def busy(spaces, lane, now):
    return bool(
        lane.busy
        or lane.waiting
        or any(
            w.until > now
            or getattr(w, "grace", 0) > now
            or w.lock.locked()
            or w.audio.pending
            or w.translation.pending
            or w.audio.preparation.tasks
            or w.audio.preparation.cycling
            for w in spaces.values()
        )
    )


def storage(root, db):
    import sqlite3
    import tempfile

    try:
        db.execute("SELECT uid FROM accounts LIMIT 1").fetchone()
        if directory():
            if (
                len(
                    (
                        Path(os.environ["READER_SECRET_DIR"]) / "secrets/master.v1"
                    ).read_bytes()
                )
                != 32
            ):
                raise ValueError
            with tempfile.TemporaryFile(dir=root) as f:
                f.write(b"ok")
                f.flush()
    except (OSError, KeyError, ValueError, sqlite3.Error) as exc:
        raise HTTPException(503, "Storage unavailable") from exc
