"""Only verified Reader actions. No feed content or credentials."""

import os
import sqlite3
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4


def database():
    return (
        Path(__file__).resolve().parents[2]
        / os.getenv("READER_DATA_DIR", "data")
        / "reader.sqlite3"
    )


def scoped(scope):
    if isinstance(scope, Path):
        return scope / "activity.sqlite3", "mock", scope.name
    if scope is None:
        return database(), "mock", "owner"
    mode, account = scope
    return (
        database().parent
        / "miniflux"
        / "news.lawipac.com"
        / str(account)
        / mode
        / "activity.sqlite3",
        "news.lawipac.com",
        str(account),
    )


def record(entry_id, action, scope=None, occurred_at=None):
    path, instance, account = scoped(scope)
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path, timeout=0.5)) as db, db:
        db.execute("""CREATE TABLE IF NOT EXISTS activity (
            operation_id TEXT PRIMARY KEY, instance_id TEXT NOT NULL,
            account_id TEXT NOT NULL, entry_id INTEGER NOT NULL,
            action TEXT NOT NULL, occurred_at TEXT NOT NULL)""")
        db.execute(
            "INSERT INTO activity VALUES (?, ?, ?, ?, ?, ?)",
            (
                uuid4().hex,
                instance,
                account,
                entry_id,
                action,
                (occurred_at or datetime.now(UTC)).isoformat(),
            ),
        )


def attach(items, scope=None):
    path, instance, account = scoped(scope)
    if not path.exists() or not items:
        return
    index = {item.id: item for item in items}
    placeholders = ",".join("?" for _ in items)
    with closing(sqlite3.connect(path, timeout=0.5)) as db:
        rows = db.execute(
            f"""SELECT entry_id, action, max(occurred_at) FROM activity
            WHERE instance_id=? AND account_id=? AND entry_id IN ({placeholders})
            GROUP BY entry_id,action""",
            (instance, account, *index),
        )
        for entry_id, action, stamp in rows:
            index[entry_id].activity[action] = datetime.fromisoformat(stamp)
