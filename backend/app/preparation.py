"""Persistent owner-scoped preparation. Never store session credentials or text."""

import asyncio
import json
import sqlite3
import time
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from . import deployment
from .asset_work import ASSETS, SCHEMA, AssetWork, Mode
from .audio_cache import signature
from .meaning import REASON, skipped
from .scheduling import Schedule, Scheduling
from .studio_status import probe


class Selection(BaseModel, extra="forbid"):
    ids: list[int] = Field(min_length=1, max_length=500)
    force: bool = False
    confirmed: int = 0

    mode: Mode = "english"
    replacement: (
        Literal["english", "translation", "mandarin", "both", "bilingual"] | None
    ) = None
    grouping: Literal[1, 5, 10] = 5


def profile(p):
    return p.model_dump_json(
        exclude={"gb", "lookahead", "queue_limit", "gap_ms", "reverse"}
    )


class Preparation(AssetWork, Scheduling):
    def __init__(self, audio):
        self.a = audio
        self.db = db = audio.cache.db
        self.tasks = {}
        self.source = None
        self.timer = None
        self.owner = None
        db.executescript("""
        PRAGMA foreign_keys=ON;
        CREATE TABLE IF NOT EXISTS batches(
          id TEXT PRIMARY KEY,created REAL,state TEXT,force INTEGER,priority INTEGER,profile TEXT,reason TEXT);
        CREATE TABLE IF NOT EXISTS work(
          batch TEXT REFERENCES batches(id) ON DELETE CASCADE,article INTEGER,state TEXT,lease REAL,prior TEXT,error TEXT,
          PRIMARY KEY(batch,article));
        CREATE TABLE IF NOT EXISTS schedule(id INTEGER PRIMARY KEY,value TEXT,due REAL);
        UPDATE batches SET state='paused',reason='Interrupted. Resume to continue.' WHERE state='running';
        """)
        with db:
            db.execute(
                "DELETE FROM batches WHERE created<? AND state IN ('done','cancelled')",
                (time.time() - 30 * 86400,),
            )
            for row in db.execute(
                "SELECT work.*,profile FROM work JOIN batches ON batch=batches.id WHERE work.state='working'"
            ).fetchall():
                clip = audio.cache.lookup(
                    signature(row["article"], json.loads(row["profile"])["headline"])
                )
                published = (
                    clip and clip["id"] != row["prior"] and audio.cache.valid(clip)
                )
                self.mark(
                    row["batch"],
                    row["article"],
                    "ready" if published else "failed",
                    None if published else "Interrupted. Check before retrying.",
                )
        db.executescript(SCHEMA)
        with db:
            db.execute(
                "UPDATE stages SET state='waiting' WHERE state='working' AND batch IN (SELECT id FROM batches WHERE force=0)"
            )
            db.execute(
                "UPDATE stages SET state='failed',error='Interrupted replacement. Check before retrying.' WHERE state='working'"
            )
            db.execute(
                "UPDATE work SET state='failed',error='Interrupted replacement' WHERE EXISTS(SELECT 1 FROM stages s WHERE s.batch=work.batch AND s.article=work.article AND s.error='Interrupted replacement. Check before retrying.') AND state='waiting'"
            )
        self.recover_schedule = True
        self.finish_published()
        row = db.execute("SELECT * FROM schedule").fetchone()
        self.plan = Schedule.model_validate_json(row["value"]) if row else Schedule()
        self.due = row["due"] if row else 0

    def finish_published(self):
        # A pause or crash may land between publishing the final file and
        # marking the batch complete. Do not leave an empty Resume action.
        with self.db:
            self.db.execute("""
                UPDATE batches SET state='done', reason=''
                WHERE state='paused' AND NOT EXISTS (
                  SELECT 1 FROM work WHERE batch=batches.id
                  AND state NOT IN ('cached','ready')
                )
            """)

    def bind(
        self, source, authorized, *, read=None, translations=None, unattended=None
    ):
        self.translations = translations
        self.unattended = unattended
        if translations and not self.db.execute("SELECT 1 FROM schedule").fetchone():
            self.plan = Schedule(mode="bilingual", persistent=bool(unattended))
        if unattended and self.plan.enabled and self.plan.persistent:
            self.owner = self.service_key
            self.due = max(self.due, time.time() + 30)
        self.read = read
        self.source = source
        self.authorized = authorized
        self.timer = asyncio.create_task(self.tick())

    async def fetch(self, key, action):
        if not self.permitted(key):
            raise HTTPException(403, "Session ended")
        result = await self.read(action) if self.read else await action()
        if not self.permitted(key):
            raise HTTPException(403, "Session ended")
        return result

    async def close(self):
        tasks = list(self.tasks.values())
        if self.timer:
            tasks.append(self.timer)
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)

    def change(self, b, state, reason=""):
        with self.db:
            self.db.execute(
                "UPDATE batches SET state=?,reason=? WHERE id=?", (state, reason, b)
            )

    def settings(self, p):
        if profile(p) != profile(self.a.cache.p):
            with self.db:
                self.db.execute(
                    "UPDATE batches SET state='paused',reason='Voice settings changed. Resume with new settings.' WHERE state='running'"
                )

    def mark(self, b, i, state, error=None):
        with self.db:
            self.db.execute(
                "UPDATE work SET state=?,lease=NULL,error=? WHERE batch=? AND article=?",
                (state, error, b, i),
            )

    def get(self, b):
        row = self.db.execute("SELECT * FROM batches WHERE id=?", (b,)).fetchone()
        if not row:
            raise HTTPException(404, "Unknown batch")
        return row

    def capacity(self):
        if self.db.execute(
            "SELECT count(*) FROM batches WHERE state='running'"
        ).fetchone()[0] >= getattr(self, "batch_limit", 2):
            raise HTTPException(409, "Pause a batch first")

    def enqueue_schedule(self, ids, key, plan):
        self.create(Selection(ids=ids, mode=plan.mode, grouping=plan.grouping), key, 4)

    def create(self, selection, key, priority=3):
        ids = list(dict.fromkeys(selection.ids))
        if selection.force and selection.confirmed != len(ids):
            raise HTTPException(422, "Confirm replacement count")
        if any(i not in self.a.items for i in ids):
            raise HTTPException(409, "Reload articles first")
        ids = [i for i in ids if not skipped(self.a.items[i])]
        if not ids:
            raise HTTPException(422, REASON)
        if selection.mode != "english" and not self.translations:
            raise HTTPException(403, "Bilingual preparation unavailable")
        replacement = selection.replacement or selection.mode
        if selection.force and (
            priority == 4
            or (
                replacement != selection.mode
                and not (selection.mode == "mandarin" and replacement == "both")
            )
        ):
            raise HTTPException(422, "Invalid replacement")
        self.capacity()
        b = uuid4().hex
        with self.db:
            self.db.execute(
                "INSERT INTO batches VALUES(?,?,'running',?,?,?,'')",
                (b, time.time(), selection.force, priority, profile(self.a.cache.p)),
            )
            self.db.executemany(
                "INSERT INTO work(batch,article,state) VALUES(?,?,'waiting')",
                [(b, i) for i in ids],
            )
            if self.translations:
                self.db.execute(
                    "INSERT INTO plans VALUES(?,?,?,?)",
                    (
                        b,
                        selection.mode,
                        replacement if selection.force else None,
                        selection.grouping,
                    ),
                )
                self.db.executemany(
                    "INSERT INTO stages(batch,article,asset) VALUES(?,?,?)",
                    [(b, i, k) for i in ids for k in ASSETS[selection.mode]],
                )
        self.launch(b, key)
        return b

    def launch(self, b, key):
        task = asyncio.create_task(self.run(b, key))
        self.tasks[b] = task
        task.add_done_callback(
            lambda t: self.tasks.pop(b, None) if self.tasks.get(b) is t else None
        )

    def control(self, b, action, key):
        state = self.get(b)["state"]
        if action in ("pause", "cancel"):
            if state in ("done", "cancelled"):
                raise HTTPException(409, "Batch already finished")
            self.change(b, "paused" if action == "pause" else "cancelled")
            return
        if state == "cancelled" or (b in self.tasks and not self.tasks[b].done()):
            raise HTTPException(409, "Wait for the current article to finish")
        self.capacity()
        with self.db:
            if action == "retry":
                self.db.execute(
                    "UPDATE stages SET state='waiting',error=NULL WHERE batch=? AND state='failed'",
                    (b,),
                )
                self.db.execute(
                    "UPDATE work SET state='waiting',error=NULL WHERE batch=? AND state='failed'",
                    (b,),
                )
            if not self.db.execute(
                "SELECT 1 FROM work WHERE batch=? AND state='waiting'", (b,)
            ).fetchone():
                raise HTTPException(409, "No pending articles")
            self.db.execute(
                "UPDATE batches SET state='running',reason='',profile=? WHERE id=?",
                (profile(self.a.cache.p), b),
            )
        self.launch(b, key)

    def allowed(self, b, key):
        if self.get(b)["state"] != "running":
            return False
        if self.permitted(key):
            return True
        self.change(b, "paused", "Session ended")
        return False

    async def reuse(self, b, key):
        # One transaction per page instead of committing three times per hit.
        ids = [
            r[0]
            for r in self.db.execute(
                "SELECT article FROM work WHERE batch=? AND state='waiting'", (b,)
            )
        ]
        cache = self.a.cache
        for offset in range(0, len(ids), 100):
            rows = [
                cache.lookup(signature(i, cache.p.headline))
                for i in ids[offset : offset + 100]
            ]
            good = await asyncio.gather(*(self.a.valid(row) for row in rows))
            if not self.allowed(b, key):
                return
            hits = [
                r
                for r, ok in zip(rows, good, strict=True)
                if ok and cache.lookup(r["signature"]) == r
            ]
            if hits:
                with self.db:
                    self.db.executemany(
                        "UPDATE work SET state='cached' WHERE batch=? AND article=?",
                        [(b, r["article"]) for r in hits],
                    )
                    self.db.executemany(
                        "UPDATE clips SET used=? WHERE id=?",
                        [(time.time(), r["id"]) for r in hits],
                    )

    async def run(self, b, key):
        try:
            batch = self.get(b)
            plan = self.db.execute("SELECT * FROM plans WHERE batch=?", (b,)).fetchone()
            if plan:
                if not self.translations:
                    raise HTTPException(403, "Bilingual preparation unavailable")
                await self.run_assets(b, key, plan)
                return
            if not batch["force"] and self.allowed(b, key):
                await self.reuse(b, key)
            while self.allowed(b, key):
                row = self.db.execute(
                    "SELECT article FROM work WHERE batch=? AND state='waiting' ORDER BY rowid LIMIT 1",
                    (b,),
                ).fetchone()
                if not row:
                    self.change(b, "done")
                    return
                i = row[0]
                if i not in self.a.items:
                    self.a.remember(
                        [await self.fetch(key, lambda i=i: self.source.entry(i))]
                    )
                if not self.allowed(b, key):
                    return
                prior = self.a.cache.lookup(signature(i, self.a.cache.p.headline))
                with self.db:
                    self.db.execute(
                        "UPDATE work SET state='working',lease=?,prior=? WHERE batch=? AND article=?",
                        (time.time() + 120, prior["id"] if prior else None, b, i),
                    )
                try:
                    await self.process(batch, i, key)
                except HTTPException as e:
                    self.mark(b, i, "failed", str(e.detail))
                await asyncio.sleep(0)
        except (
            ValueError,
            KeyError,
            OSError,
            sqlite3.Error,
            RuntimeError,
            HTTPException,
        ):
            with self.db:
                self.db.execute(
                    "UPDATE work SET state='failed',error='Interrupted' WHERE batch=? AND state='working'",
                    (b,),
                )
            self.change(b, "paused", "Preparation interrupted")
        finally:
            if self.get(b)["state"] == "paused":
                self.finish_published()

    async def process(self, batch, i, key):
        b = batch["id"]
        delay = 0
        while True:
            if delay:
                await asyncio.sleep(max(delay, self.a.backoff - time.monotonic()))
            if not self.allowed(b, key):
                self.mark(b, i, "waiting")
                return
            job = self.a.submit(
                self.a.items[i], bool(batch["force"]), batch["priority"]
            )
            self.a.guards.setdefault(job["id"], []).append(lambda: self.allowed(b, key))
            task = self.a.pending[job["signature"]]
            while not task.done():
                await asyncio.wait({task}, timeout=15)
                if task.done():
                    break
                with self.db:
                    self.db.execute(
                        "UPDATE work SET lease=? WHERE batch=? AND article=?",
                        (time.time() + 120, b, i),
                    )
            if job["state"] == "withdrawn":
                self.mark(b, i, "waiting")
                return
            if not job.get("retryable"):
                break
            if delay < 20:
                delay = 5 if delay == 0 else 20
                continue
            if not batch["force"] and await deployment.wait_available(
                "en",
                self.a,
                self.translations,
                lambda: self.allowed(b, key),
                lambda msg: self.mark(b, i, "waiting", msg),
            ):
                delay = 0
                continue
            if not self.allowed(b, key):
                return
            break
        self.mark(b, i, "cached" if job.get("hit") else job["state"], job.get("error"))
        if job.get("unavailable") and self.allowed(b, key):
            self.change(b, "paused", "Check storage and Kokoro, then retry")

    def summary(self):
        metrics = self.a.worker.metrics()
        batches = []
        for row in self.db.execute("""SELECT id,created,b.state,force,priority,reason,count(*) total,
            sum(w.state='cached') cached,sum(w.state='ready') ready,sum(w.state='failed') failed,
            sum(w.state IN ('working','waiting')) remaining,max(error) error
            FROM batches b JOIN work w ON id=batch GROUP BY id
            ORDER BY b.state IN ('running','paused') DESC,created DESC LIMIT 30"""):
            data = dict(row)
            data["eta"] = (
                round(row["remaining"] * metrics["synthesis"]["median"] / 1000)
                if "synthesis" in metrics and row["state"] == "running"
                else None
            )
            data.update(self.progress(row["id"]))
            if data.get("assets"):
                estimates = [
                    (x["total"] - x["completed"] - x["failed"])
                    * metrics.get(x["asset"] + " generation", {}).get("median", 0)
                    for x in data["assets"]
                ]
                data["eta"] = (
                    round(sum(estimates) / 1000)
                    if sum(estimates) > 0 and row["state"] == "running"
                    else None
                )
            batches.append(data)
        return {
            "batches": batches,
            "bilingual": bool(self.translations),
            "persistent": bool(self.unattended),
            "cycles": [
                dict(r)
                for r in self.db.execute(
                    "SELECT * FROM cycles ORDER BY started DESC LIMIT 10"
                )
            ],
            "storage": self.storage(),
            "metrics": metrics,
            "cache": self.a.cache.stats(),
            "schedule": self.plan,
            "armed": bool(self.owner and self.permitted(self.owner)),
            "due": self.due,
        }


def preparation_routes(current):
    router = APIRouter(prefix="/preparation")

    def service():
        s = current().preparation
        if not s or not s.source:
            raise HTTPException(404, "Preparation unavailable")
        return s

    @router.get("")
    async def summary():
        return service().summary()

    @router.post("")
    async def create(request: Request, data: Selection):
        return {
            "id": service().create(
                data,
                getattr(request.state, "session_hash", None)
                or request.cookies["reader"],
            )
        }

    @router.put("/schedule")
    async def schedule(request: Request, data: Schedule):
        service().schedule(
            data,
            getattr(request.state, "session_hash", None) or request.cookies["reader"],
            time.time(),
        )
        return data

    @router.post("/readiness")
    async def readiness(data: Selection):
        return await service().readiness(data.ids)

    @router.get("/status")
    async def status():
        s = service()
        if not s.translations:
            raise HTTPException(404, "Bilingual preparation unavailable")
        return await asyncio.gather(
            *(
                probe(k, s.a, s.translations)
                for k in ("English", "Translation", "Mandarin")
            )
        )

    @router.post("/report")
    async def report(data: Selection):
        s = service()
        ids = list(dict.fromkeys(data.ids))
        rows = await s.readiness(ids)
        latest = {}
        placeholders = ",".join("?" for _ in ids)
        for stage in s.db.execute(
            f"""SELECT article,asset,state FROM stages WHERE article IN ({placeholders})
            ORDER BY rowid DESC""",
            ids,
        ):
            latest.setdefault((stage["article"], stage["asset"]), stage["state"])
        return [
            dict(
                row,
                failed=[
                    key
                    for key in ASSETS["bilingual"]
                    if not row[key] and latest.get((row["id"], key)) == "failed"
                ],
            )
            for row in rows
        ]

    @router.get("/{batch}/details")
    async def details(batch: str):
        return service().details(batch)

    @router.post("/run")
    async def run():
        await service().cycle(time.time(), manual=True)
        return {"ok": True}

    @router.post("/{batch}/{action}")
    async def control(
        request: Request,
        batch: str,
        action: Literal["pause", "cancel", "resume", "retry"],
    ):
        service().control(
            batch,
            action,
            getattr(request.state, "session_hash", None) or request.cookies["reader"],
        )
        return {"ok": True}

    return router
