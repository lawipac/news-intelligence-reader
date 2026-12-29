"""Durable, per-asset preparation using the existing playback dispatcher."""

import asyncio
import shutil
import time
from typing import Literal

from fastapi import HTTPException

from . import deployment, mandarin
from .audio_cache import signature
from .meaning import require_text
from .translation import Job

Mode = Literal["english", "translation", "mandarin", "bilingual"]
ASSETS = {
    "english": ["en"],
    "translation": ["text"],
    "mandarin": ["text", "zh"],
    "bilingual": ["en", "text", "zh"],
}
REPLACE = {
    "english": ["en"],
    "translation": ["text"],
    "mandarin": ["zh"],
    "both": ["text", "zh"],
    "bilingual": ["en", "text", "zh"],
}
SCHEMA = """
CREATE TABLE IF NOT EXISTS plans(
 batch TEXT PRIMARY KEY REFERENCES batches(id) ON DELETE CASCADE, mode TEXT, replacement TEXT, grouping INTEGER);
CREATE TABLE IF NOT EXISTS stages(
 batch TEXT REFERENCES batches(id) ON DELETE CASCADE, article INTEGER, asset TEXT,
 state TEXT DEFAULT 'waiting', attempts INTEGER DEFAULT 0, error TEXT, elapsed REAL,
 PRIMARY KEY(batch,article,asset));
CREATE TABLE IF NOT EXISTS cycles(
 started REAL PRIMARY KEY, outcome TEXT, selected INTEGER DEFAULT 0);
"""


class AssetWork:
    translations = None

    async def readiness(self, ids):
        a = self.a
        t = self.translations
        rows = []
        for i in ids:
            if i not in a.items:
                raise HTTPException(409, "Refresh articles first")
            en = a.cache.lookup(signature(i, a.cache.p.headline))
            state = t.status(i) if t and i in t.items else None
            v = state and state["active"]
            zh = (
                a.cache.lookup(mandarin.signature(i, state, a.cache.p.headline))
                if v
                else None
            )
            rows.append(
                {
                    "id": i,
                    "en": await a.valid(en),
                    "text": bool(v),
                    "zh": await a.valid(zh),
                }
            )
        return rows

    def storage(self):
        c = self.a.cache
        try:
            free = shutil.disk_usage(c.folder).free
        except OSError:
            free = None
        data = {
            "free": free,
            "protected": 0,
            "reclaimable": 0,
            "en": 0,
            "zh": 0,
            "enCount": 0,
            "zhCount": 0,
            "text": 0,
            "textCount": 0,
        }
        queued = c.queued()
        for r in self.db.execute("SELECT id,article,signature,bytes FROM clips"):
            lang = "zh" if r["signature"].startswith("zh:") else "en"
            data[lang] += r["bytes"]
            data[lang + "Count"] += 1
            locked = (
                r["article"] in queued
                or r["signature"] in c.protected
                or c.leases.get(r["id"], 0) > time.monotonic()
            )
            data["protected" if locked else "reclaimable"] += r["bytes"]
        if self.translations:
            data["text"] = self.translations.path.stat().st_size
            data["textCount"] = self.translations.db.execute(
                "SELECT COUNT(*) FROM versions WHERE active=1"
            ).fetchone()[0]
        return data

    def details(self, b):
        self.get(b)
        return [
            dict(r)
            for r in self.db.execute(
                "SELECT * FROM stages WHERE batch=? ORDER BY article, rowid", (b,)
            )
        ]

    def progress(self, b):
        plan = self.db.execute("SELECT * FROM plans WHERE batch=?", (b,)).fetchone()
        if not plan:
            return {}
        stats = [
            dict(r)
            for r in self.db.execute(
                """SELECT asset,count(*) total,
         sum(state IN ('cached','ready')) completed,sum(state='failed') failed,
         sum(state='cached') hits,sum(max(0,attempts-1)) retries,avg(elapsed) mean
         FROM stages WHERE batch=? GROUP BY asset""",
                (b,),
            )
        ]
        return {
            "mode": plan["mode"],
            "replacement": plan["replacement"],
            "assets": stats,
        }

    def stage(self, b, i, asset, state, error=None, elapsed=None):
        with self.db:
            self.db.execute(
                "UPDATE stages SET state=?,error=?,elapsed=? WHERE batch=? AND article=? AND asset=?",
                (state, error, elapsed, b, i, asset),
            )

    async def generate_asset(self, i, asset, force, priority, allowed):
        a = self.a
        require_text(a.items[i])
        t = self.translations
        if asset == "text":
            state = t.status(i)
            if not force and state["active"]:
                return True
            if force and i in t.pending:
                raise HTTPException(409, "Translation busy")
            try:
                await t.submit(
                    i,
                    Job(source=state["source"], force=force),
                    allowed,
                    admission=priority,
                )
            except HTTPException as exc:
                if exc.status_code == 422:
                    raise HTTPException(422, "Translation failed validation") from None
                raise
            return False
        if asset == "zh":
            state = t.status(i)
            if not state["active"]:
                raise HTTPException(409, "Needs translation")
            k, q, fallback = mandarin.briefing(i, state, a.cache.p)
            if not force and await a.valid(a.cache.lookup(k)):
                return True
            job = a.enqueue(a.items[i], force, priority, k, q, fallback, allowed)
        else:
            job = a.submit(a.items[i], force, priority)
        a.guards.setdefault(job["id"], []).append(allowed)
        await asyncio.shield(a.pending[job["signature"]])
        if job.get("storage_error"):
            raise HTTPException(507, "Check storage before resuming")
        if job["state"] != "ready":
            raise HTTPException(
                503 if job.get("retryable") else 409,
                job.get("error", "Preparation stopped"),
            )
        return bool(job.get("hit"))

    async def step(self, b, key, row, priority, force):
        i, asset = row["article"], row["asset"]

        def allowed():
            return self.allowed(b, key)

        if (
            asset == "zh"
            and self.db.execute(
                "SELECT state FROM stages WHERE batch=? AND article=? AND asset='text'",
                (b, i),
            ).fetchone()[0]
            == "failed"
        ):
            self.stage(b, i, asset, "failed", "Needs translation")
            return
        start = time.perf_counter()
        delay = 0
        while True:
            if delay:
                await asyncio.sleep(
                    max(delay, self.a.backoff - time.monotonic())
                    if asset == "en"
                    else delay
                )
            if not allowed():
                return
            with self.db:
                self.db.execute(
                    "UPDATE stages SET state='working',attempts=attempts+1 WHERE batch=? AND article=? AND asset=?",
                    (b, i, asset),
                )
            try:
                if i not in self.a.items:
                    item = await self.fetch(key, lambda: self.source.entry(i))
                    self.a.remember([item])
                    self.translations.remember([item])
                if not allowed():
                    return
                hit = await self.generate_asset(i, asset, force, priority, allowed)
                ms = self.a.worker.record(
                    asset + (" cached" if hit else " generation"), start
                )
                self.stage(b, i, asset, "cached" if hit else "ready", elapsed=ms)
                return
            except HTTPException as exc:
                if exc.status_code == 507:
                    self.stage(b, i, asset, "waiting", "Storage unavailable")
                    self.change(b, "paused", "Check storage before resuming")
                    return
                if not allowed():
                    self.stage(b, i, asset, "waiting")
                    return
                if exc.status_code == 503:
                    if delay < 8:
                        delay = 2 if delay == 0 else 8
                        continue
                    if not force and await deployment.wait_available(
                        asset,
                        self.a,
                        self.translations,
                        allowed,
                        lambda msg: self.stage(b, i, asset, "waiting", msg),
                    ):
                        delay = 0
                        continue
                    if not allowed():
                        return
                self.stage(b, i, asset, "failed", str(exc.detail)[:160])
                return

    async def run_assets(self, b, key, plan):
        priority = self.get(b)["priority"]
        replace = REPLACE.get(plan["replacement"], [])
        size = plan["grouping"]
        while self.allowed(b, key):
            ids = [
                r[0]
                for r in self.db.execute(
                    "SELECT article FROM work WHERE batch=? AND state='waiting' ORDER BY rowid LIMIT ?",
                    (b, size),
                )
            ]
            if not ids:
                self.change(b, "done")
                return
            for asset in ASSETS[plan["mode"]]:
                for i in ids:
                    if not self.allowed(b, key):
                        return
                    row = self.db.execute(
                        "SELECT * FROM stages WHERE batch=? AND article=? AND asset=?",
                        (b, i, asset),
                    ).fetchone()
                    if row["state"] not in ("waiting", "working"):
                        continue
                    await self.step(b, key, row, priority, asset in replace)
                    if not self.allowed(b, key):
                        return
                    await asyncio.sleep(0)
            # Reconcile a pause just after the final publication.
            for i in ids:
                parts = self.db.execute(
                    "SELECT state,error FROM stages WHERE batch=? AND article=?", (b, i)
                ).fetchall()
                if all(r[0] in ("ready", "cached", "failed") for r in parts):
                    self.mark(
                        b,
                        i,
                        "failed"
                        if any(r[0] == "failed" for r in parts)
                        else "cached"
                        if all(r[0] == "cached" for r in parts)
                        else "ready",
                        next((r[1] for r in parts if r[1]), None),
                    )
