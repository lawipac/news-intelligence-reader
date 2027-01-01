"""One local owner, isolated source namespaces, immutable WAV versions."""

import hashlib
import io
import json
import os
import re
import shutil
import sqlite3
import threading
import time
import unicodedata
import uuid
import wave
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field, model_validator


class Preferences(BaseModel, extra="forbid"):
    zh_provider: Literal["default", "ko", "17", "06"] = "default"
    zh_voice: str = Field(default="ZH", max_length=40)
    zh_speed: float = Field(default=1, ge=0.75, le=1.25)
    zh_normalize: bool = True
    gap_ms: int = Field(1200, ge=0, le=10000)
    reverse: bool = False
    queue_limit: int = Field(500, ge=1, le=500)
    voice: str = "bf_alice"
    mix: str | None = None
    weight: float = Field(0.5, ge=0, le=1)
    speed: float = Field(1.0, ge=0.65, le=1.4)
    pause_ms: int = Field(320, ge=0, le=1500)
    enhanced: bool = True
    headline: bool = False
    gb: int = Field(10, ge=1, le=100)
    lookahead: int = Field(5, ge=1, le=20)

    @model_validator(mode="before")
    @classmethod
    def legacy_voice(cls, data):
        if isinstance(data, dict):
            if "zh_provider" not in data and str(data.get("zh_voice", "")).startswith(
                ("zm_", "zf_")
            ):
                return {**data, "zh_provider": "ko"}
            if data.get("zh_provider") == "ko" and "zh_voice" not in data:
                return {**data, "zh_voice": "zm_yunyang"}
        return data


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


def signature(article, headline):
    return f"en:{'headline' if headline else 'briefing'}:{article}"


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
        include={"voice", "mix", "weight", "speed", "pause_ms", "enhanced"}
    )
    if not p.mix:
        payload["weight"] = 0.5
    payload["input"] = text
    key = signature(item.id, p.headline)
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
    def __init__(self, folder: Path, *, dev=False, keep_active=False):
        self.keep_active = keep_active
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
        CREATE INDEX IF NOT EXISTS by_article ON clips(article,active,created);
        CREATE INDEX IF NOT EXISTS by_use ON clips(active,used);
        CREATE TABLE IF NOT EXISTS listening(id INTEGER PRIMARY KEY,saved REAL,value TEXT);
        CREATE TABLE IF NOT EXISTS prefs(id INTEGER PRIMARY KEY, value TEXT);
        """)
        row = self.db.execute("SELECT value FROM prefs WHERE id=1").fetchone()
        prefs = json.loads(row[0]) if row else {}
        prefs.pop("days", None)
        # Old clients persisted the default pair even on English-only edits.
        # Resolve that legacy default in memory. A later explicit selection sticks.
        if (
            not self.db.execute("SELECT 1 FROM prefs WHERE id=2").fetchone()
            and prefs.get("zh_provider", "ko") == "ko"
            and prefs.get("zh_voice", "zm_yunyang") == "zm_yunyang"
        ):
            prefs.update(zh_provider="default", zh_voice="ZH")
        self.p = Preferences(**prefs)
        self.checked = {}
        self.lock = threading.Lock()
        self.protected = set()
        self.leases = {}
        for file in self.folder.iterdir():
            if (
                file.suffix in (".part", ".wav")
                and len(file.stem) == 32
                and not self.get(file.stem)
            ):
                file.unlink(missing_ok=True)
        if not keep_active:
            self.prune()

    def save(self, p):
        # Keep row 1 readable by the previous release during rollback.
        default = p.zh_provider == "default"
        stored = (
            p.model_copy(update={"zh_provider": "ko", "zh_voice": "zm_yunyang"})
            if default
            else p
        )
        with self.db:
            if default:
                self.db.execute("DELETE FROM prefs WHERE id=2")
            else:
                self.db.execute("INSERT OR REPLACE INTO prefs VALUES(2, 'manual')")
            self.db.execute(
                "INSERT OR REPLACE INTO prefs VALUES(1,?)",
                (stored.model_dump_json(),),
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

    def adopt(self, item):
        # Reconstruct the original signature when the original text is available.
        legacy = self.db.execute(
            "SELECT * FROM clips WHERE article=? AND active=1 AND signature NOT LIKE 'en:%' AND signature NOT LIKE 'zh:%' ORDER BY created DESC",
            (item.id,),
        ).fetchall()
        for row in legacy:
            mode = False
            for headline in (False, True):
                _, q, _ = briefing(
                    item, Preferences(headline=headline, **json.loads(row["settings"]))
                )
                if (
                    digest(json.dumps([item.id, headline, q], sort_keys=True).encode())
                    == row["signature"]
                ):
                    mode = headline
                    break
            with self.db:
                self.db.execute(
                    "UPDATE OR IGNORE clips SET signature=? WHERE id=?",
                    (signature(item.id, mode), row["id"]),
                )

    def valid(self, row):
        if not row:
            return False
        try:
            path = self.path(row)
            stat = path.stat()
            if stat.st_size != row["bytes"]:
                return False
            stamp = (stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns, row["checksum"])
            now = time.monotonic()
            with self.lock:
                old, expires = self.checked.get(row["id"], (None, 0))
                if old == stamp and expires > now:
                    return True
            if digest(path.read_bytes()) != row["checksum"]:
                return False
            with self.lock:
                if len(self.checked) >= 2048:
                    self.checked.pop(next(iter(self.checked)))
                self.checked[row["id"]] = (stamp, now + 300)
            return True
        except OSError:
            return False

    def pin(self, key, lease=True):
        if lease:
            now = time.monotonic()
            previous = self.leases.get(key, 0)
            self.leases[key] = now + 120
            # Playback admission and HTTP range reads commonly arrive together.
            # Keep full protection without committing another timestamp per range.
            if previous > now + 115:
                return
        with self.db:
            self.db.execute("UPDATE clips SET used=? WHERE id=?", (time.time(), key))

    def stats(self):
        count, size = self.db.execute(
            "SELECT count(*),coalesce(sum(bytes),0) FROM clips"
        ).fetchone()
        return {"count": count, "bytes": size, "limit": self.p.gb * 10**9}

    def queued(self):
        row = self.db.execute(
            "SELECT value FROM listening WHERE id=1 AND saved>?",
            (time.time() - 7 * 86400,),
        ).fetchone()
        if not row:
            return set()
        data = json.loads(row[0])
        return (
            {
                v["id"]
                for v in data.get("rows", [])
                if v.get("state") == "waiting" or v["id"] == data.get("current")
            }
            if not data.get("complete")
            else set()
        )

    def prune(self, clear=False, reserve=0, protect=None, language=None):
        size = self.stats()["bytes"] + reserve
        limit = self.p.gb * 10**9
        try:
            free = shutil.disk_usage(self.folder).free
        except OSError:
            if reserve:
                raise
            if not clear:
                return
            free = 0
        target = int(limit * 0.85) if size >= limit * 0.95 else limit
        now = time.monotonic()
        self.leases = {k: v for k, v in self.leases.items() if v > now}
        queued = self.queued()
        pressure = clear or size > target or free < 5_000_000_000
        sql = (
            "SELECT * FROM clips ORDER BY active,used"
            if pressure
            else "SELECT * FROM clips WHERE active=0"
        )
        for row in self.db.execute(sql).fetchall():
            if not clear and row["active"] and self.keep_active:
                continue
            if language and not row["signature"].startswith(language + ":"):
                continue
            if (
                row["article"] in queued
                or row["id"] in self.leases
                or row["signature"] == protect
                or row["signature"] in self.protected
            ):
                continue
            if not clear and row["active"] and size <= target and free >= 5_000_000_000:
                continue
            try:
                self.path(row).unlink(missing_ok=True)
            except OSError:
                continue
            with self.db:
                self.db.execute("DELETE FROM clips WHERE id=?", (row["id"],))
            size -= row["bytes"]
            free += row["bytes"]
        if reserve and (size > limit or free < 5_000_000_000):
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
