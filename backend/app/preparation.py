"""Persistent owner-scoped preparation. Never store session credentials or text."""

import asyncio
import json
import sqlite3
import time
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from .audio_cache import signature


class Selection(BaseModel, extra="forbid"):
    ids: list[int] = Field(min_length=1, max_length=500)
    force: bool = False
    confirmed: int = 0


class Schedule(BaseModel, extra="forbid"):
    enabled: bool = False
    view: Literal["unread", "starred", "union"] = "unread"
    category: int | None = Field(None, gt=0)
    minutes: int = Field(15, ge=15, le=1440)
    cycle: int = Field(50, ge=1, le=50)
    daily: int = Field(500, ge=1, le=500)


def profile(p):
    return p.model_dump_json(
        exclude={"gb", "lookahead", "queue_limit", "gap_ms", "reverse"}
    )


class Preparation:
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

    def bind(self, source, authorized, *, read=None):
        self.read = read
        self.source = source
        self.authorized = authorized
        self.timer = asyncio.create_task(self.tick())

    async def fetch(self, key, action):
        if not self.authorized(key):
            raise HTTPException(403, "Session ended")
        result = await self.read(action) if self.read else await action()
        if not self.authorized(key):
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
        if (
            self.db.execute(
                "SELECT count(*) FROM batches WHERE state='running'"
            ).fetchone()[0]
            >= 2
        ):
            raise HTTPException(409, "Pause a batch first")

    def create(self, selection, key, priority=3):
        ids = list(dict.fromkeys(selection.ids))
        if selection.force and selection.confirmed != len(ids):
            raise HTTPException(422, "Confirm replacement count")
        if any(i not in self.a.items for i in ids):
            raise HTTPException(409, "Reload articles first")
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
        if self.authorized(key):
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
        for delay in (0, 5, 20):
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
            batches.append(data)
        return {
            "batches": batches,
            "metrics": metrics,
            "cache": self.a.cache.stats(),
            "schedule": self.plan,
            "armed": bool(self.owner and self.authorized(self.owner)),
            "due": self.due,
        }

    def schedule(self, plan, key, now):
        self.plan = plan
        self.owner = key if plan.enabled else None
        self.due = now + plan.minutes * 60
        with self.db:
            self.db.execute(
                "INSERT OR REPLACE INTO schedule VALUES(1,?,?)",
                (plan.model_dump_json(), self.due),
            )

    async def cycle(self, now):
        plan = self.plan
        key = self.owner
        if not key or not self.authorized(key) or now < self.due:
            return
        self.schedule(plan, key, now)
        used = self.db.execute(
            "SELECT count(*) FROM work JOIN batches ON id=batch WHERE priority=4 AND created>=?",
            (now - now % 86400,),
        ).fetchone()[0]
        limit = min(plan.cycle, plan.daily - used)
        if limit <= 0:
            return
        if self.read:
            await self.fetch(key, self.source.identify)
        ids = {}
        for view in ["unread", "starred"] if plan.view == "union" else [plan.view]:
            for offset in range(0, 500, 100):
                if not self.authorized(key) or plan is not self.plan:
                    return
                page = await self.fetch(
                    key,
                    lambda view=view, offset=offset: self.source.entries(
                        view, plan.category, 100, offset
                    ),
                )
                self.a.remember(page.items)
                for item in page.items:
                    if not await self.a.valid(
                        self.a.cache.lookup(signature(item.id, self.a.cache.p.headline))
                    ):
                        ids[item.id] = None
                    if len(ids) >= limit:
                        break
                if len(ids) >= limit or offset + 100 >= page.total:
                    break
            if len(ids) >= limit:
                break
        if ids and self.authorized(key) and plan is self.plan:
            self.create(Selection(ids=list(ids)), key, 4)

    async def tick(self):
        while True:
            await asyncio.sleep(10)
            try:
                await self.cycle(time.time())
            except (HTTPException, ValueError, KeyError, OSError):
                continue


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
        return {"id": service().create(data, request.cookies["reader"])}

    @router.put("/schedule")
    async def schedule(request: Request, data: Schedule):
        service().schedule(data, request.cookies["reader"], time.time())
        return data

    @router.post("/{batch}/{action}")
    async def control(
        request: Request,
        batch: str,
        action: Literal["pause", "cancel", "resume", "retry"],
    ):
        service().control(batch, action, request.cookies["reader"])
        return {"ok": True}

    return router
