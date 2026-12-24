"""One local owner, isolated source namespaces, immutable WAV versions."""

import hashlib
import io
import json
import os
import re
import sqlite3
import time
import unicodedata
import uuid
import wave
from pathlib import Path

from pydantic import BaseModel, Field


class Preferences(BaseModel, extra="forbid"):
    gap_ms: int = Field(1200, ge=0, le=10000)
    reverse: bool = False
    queue_limit: int = Field(500, ge=1, le=500)
    voice: str = "bf_emma"
    mix: str | None = None
    weight: float = Field(0.5, ge=0, le=1)
    speed: float = Field(1.0, ge=0.65, le=1.4)
    pause_ms: int = Field(320, ge=0, le=1500)
    enhanced: bool = True
    headline: bool = False
    gb: int = Field(10, ge=1, le=100)
    days: int = Field(30, ge=1, le=365)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def spoken_text(text):
    """Skip unsupported scripts only in narration. Keep accents, units and numbers."""
    parts = []
    skipped = False
    for char in unicodedata.normalize("NFC", text):
        if char.isalpha() and "LATIN" not in unicodedata.name(char, ""):
            skipped = True
            parts.append(" ")
        elif not (skipped and unicodedata.category(char).startswith("M")):
            skipped = False
            parts.append(char)
    clean = " ".join("".join(parts).split())
    clean = re.sub(r"^(?:[·•|:;,。！？、，：；—–]\s*)+", "", clean)
    clean = re.sub(r"(?:\s*[·•|:;,。！？、，：；—–])+$", "", clean)
    return clean if any(c.isalnum() for c in clean) else ""


def briefing(item, p):
    title = spoken_text(item.title)
    excerpt = spoken_text(item.excerpt)
    if excerpt.startswith(title) and excerpt[len(title) : len(title) + 1] in (
        "",
        " ",
        ".",
        "\n",
        ":",
    ):
        excerpt = excerpt[len(title) :].lstrip(" .:\n")
    fallback = not excerpt and not p.headline
    text = title
    if not title and not p.headline:
        text = excerpt
    elif excerpt and not p.headline:
        text += ("" if title.endswith((".", "?", "!", "…")) else ".") + "\n" + excerpt
    payload = p.model_dump(
        exclude={"gb", "days", "headline", "gap_ms", "reverse", "queue_limit"}
    )
    if not p.mix:
        payload["weight"] = 0.5
    payload["input"] = text
    key = digest(json.dumps([item.id, p.headline, payload], sort_keys=True).encode())
    return key, payload, fallback


def validate(data):
    if data[:4] != b"RIFF" or int.from_bytes(data[4:8], "little") + 8 != len(data):
        raise ValueError
    with wave.open(io.BytesIO(data), "rb") as f:
        frames = f.getnframes()
        if (f.getnchannels(), f.getsampwidth(), f.getframerate()) != (
            1,
            2,
            24000,
        ) or frames < 2400:
            raise ValueError
        pcm = f.readframes(frames)
        if len(pcm) != frames * 2 or not pcm.strip(b"\0"):
            raise ValueError
        return frames / 24000


class Cache:
    def __init__(self, folder: Path, *, dev=False):
        self.folder = (
            folder / "audio" / ("news-lawipac-dev-3-v1" if dev else "sample-owner-v1")
        )
        self.folder.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(self.folder / "index.sqlite3")
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS clips(
        id TEXT PRIMARY KEY, article INTEGER, signature TEXT, identity TEXT, revision TEXT,
        checksum TEXT, bytes INTEGER, duration REAL, created REAL, used REAL,
        active INTEGER, settings TEXT, source TEXT);
        CREATE UNIQUE INDEX IF NOT EXISTS current ON clips(signature) WHERE active=1;
        CREATE TABLE IF NOT EXISTS listening(id INTEGER PRIMARY KEY,saved REAL,value TEXT);
        CREATE TABLE IF NOT EXISTS prefs(id INTEGER PRIMARY KEY, value TEXT);
        """)
        row = self.db.execute("SELECT value FROM prefs WHERE id=1").fetchone()
        self.p = Preferences.model_validate_json(row[0]) if row else Preferences()
        self.leases = {}
        for file in self.folder.iterdir():
            if (
                file.suffix in (".part", ".wav")
                and len(file.stem) == 32
                and not self.get(file.stem)
            ):
                file.unlink(missing_ok=True)
        self.prune()

    def save(self, p):
        with self.db:
            self.db.execute(
                "INSERT OR REPLACE INTO prefs VALUES(1,?)", (p.model_dump_json(),)
            )
        self.p = p
        self.prune()

    def get(self, key):
        return self.db.execute("SELECT * FROM clips WHERE id=?", (key,)).fetchone()

    def lookup(self, signature):
        return self.db.execute(
            "SELECT * FROM clips WHERE active=1 AND signature=?", (signature,)
        ).fetchone()

    def path(self, row):
        return self.folder / (row["id"] + ".wav")

    def valid(self, row):
        try:
            return bool(
                row
                and self.path(row).stat().st_size == row["bytes"]
                and digest(self.path(row).read_bytes()) == row["checksum"]
            )
        except OSError:
            return False

    def pin(self, key):
        self.leases[key] = time.monotonic() + 120
        with self.db:
            self.db.execute("UPDATE clips SET used=? WHERE id=?", (time.time(), key))

    def stats(self):
        count, size = self.db.execute(
            "SELECT count(*),coalesce(sum(bytes),0) FROM clips"
        ).fetchone()
        return {"count": count, "bytes": size, "limit": self.p.gb * 10**9}

    def prune(self, clear=False, reserve=0, protect=None):
        size = self.stats()["bytes"] + reserve
        now = time.monotonic()
        self.leases = {k: v for k, v in self.leases.items() if v > now}
        for row in self.db.execute(
            "SELECT * FROM clips ORDER BY active,used"
        ).fetchall():
            if row["id"] in self.leases or row["signature"] == protect:
                continue
            if (
                not clear
                and row["active"]
                and row["used"] > time.time() - 86400 * self.p.days
                and size <= self.p.gb * 10**9
            ):
                continue
            try:
                self.path(row).unlink(missing_ok=True)
            except OSError:
                continue
            with self.db:
                self.db.execute("DELETE FROM clips WHERE id=?", (row["id"],))
            size -= row["bytes"]
        if reserve and size > self.p.gb * 10**9:
            raise OSError("Cache busy")

    def publish(self, article, key, q, identity, revision, data):
        duration = validate(data)
        uid = uuid.uuid4().hex
        temp = self.folder / (uid + ".part")
        final = temp.with_suffix(".wav")
        now = time.time()
        try:
            with temp.open("xb") as f:
                f.write(data)
                f.flush()
                os.fsync(f.fileno())
            self.prune(reserve=len(data), protect=key)
            temp.replace(final)
            with self.db:
                self.db.execute("UPDATE clips SET active=0 WHERE signature=?", (key,))
                self.db.execute(
                    "INSERT INTO clips VALUES(?,?,?,?,?,?,?,?,?,?,1,?,?)",
                    (
                        uid,
                        article,
                        key,
                        identity,
                        revision,
                        digest(data),
                        len(data),
                        duration,
                        now,
                        now,
                        json.dumps({k: v for k, v in q.items() if k != "input"}),
                        digest(q["input"].encode()),
                    ),
                )
        except Exception:
            final.unlink(missing_ok=True)
            raise
        finally:
            temp.unlink(missing_ok=True)
        return uid
