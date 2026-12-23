"""Only verified, local sample actions. No feed content or credentials."""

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


def record(entry_id, action):
    path = database()
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path, timeout=0.5)) as db, db:
        db.execute("""CREATE TABLE IF NOT EXISTS activity (
            operation_id TEXT PRIMARY KEY, instance_id TEXT NOT NULL,
            account_id TEXT NOT NULL, entry_id INTEGER NOT NULL,
            action TEXT NOT NULL, occurred_at TEXT NOT NULL)""")
        db.execute(
            "INSERT INTO activity VALUES (?, 'mock', 'owner', ?, ?, ?)",
            (uuid4().hex, entry_id, action, datetime.now(UTC).isoformat()),
        )


def attach(items):
    path = database()
    if not path.exists() or not items:
        return
    index = {item.id: item for item in items}
    placeholders = ",".join("?" for _ in items)
    with closing(sqlite3.connect(path, timeout=0.5)) as db:
        rows = db.execute(
            f"""SELECT entry_id, action, max(occurred_at) FROM activity
            WHERE instance_id='mock' AND account_id='owner' AND entry_id IN ({placeholders})
            GROUP BY entry_id,action""",
            tuple(index),
        )
        for entry_id, action, stamp in rows:
            index[entry_id].activity[action] = datetime.fromisoformat(stamp)
