"""Opt-in scheduler. Never reuse an interactive credential as an unattended grant."""

import asyncio
import sqlite3
import time
from datetime import datetime
from typing import Literal

from fastapi import HTTPException
from pydantic import BaseModel, Field, model_validator

from .asset_work import ASSETS, Mode
from .meaning import skipped


class Schedule(BaseModel, extra="forbid"):
    enabled: bool = False
    persistent: bool = False
    mode: Mode = "english"
    view: Literal["unread", "starred", "union"] = "unread"
    category: int | None = Field(None, gt=0)
    categories: list[int] = Field(default_factory=list, max_length=100)
    minutes: int = Field(15, ge=5, le=1440)
    cycle: int = Field(50, ge=1, le=50)
    daily: int = Field(500, ge=1, le=500)
    days: int | None = Field(None, ge=1, le=3650)
    start: int | None = Field(None, ge=0, lt=24)
    end: int | None = Field(None, ge=0, lt=24)
    grouping: Literal[1, 5, 10] = 5

    @model_validator(mode="after")
    def valid(self):
        if (
            (self.start is None) != (self.end is None)
            or self.start is not None
            and self.start == self.end
        ):
            raise ValueError("Choose different start and end hours")
        if any(i <= 0 for i in self.categories):
            raise ValueError("Invalid category")
        return self

    def inside(self, now):
        if self.start is None:
            return True
        hour = datetime.fromtimestamp(now).hour
        return (hour - self.start) % 24 < (self.end - self.start) % 24


class Scheduling:
    unattended = None
    service_key = object()
    cycling = False

    def permitted(self, key):
        if key is self.service_key:
            return bool(
                self.plan.enabled
                and self.plan.persistent
                and self.unattended
                and self.unattended()
            )
        return bool(key and self.authorized(key))

    def persist(self):
        with self.db:
            self.db.execute(
                "INSERT OR REPLACE INTO schedule VALUES(1,?,?)",
                (self.plan.model_dump_json(), self.due),
            )

    def schedule(self, plan, key, now):
        if plan.enabled and (
            (plan.persistent and not self.unattended)
            or (plan.mode != "english" and not self.translations)
        ):
            raise HTTPException(403, "This preparation mode is disabled")
        self.plan = plan
        self.owner = (
            (self.service_key if plan.persistent else key) if plan.enabled else None
        )
        self.due = now + plan.minutes * 60
        self.persist()

    async def cycle(self, now, manual=False):
        plan = self.plan
        key = self.owner
        if not self.permitted(key) or not manual and now < self.due:
            if manual:
                raise HTTPException(409, "Enable and save the schedule first")
            return
        if (
            self.cycling
            or self.db.execute(
                "SELECT 1 FROM batches WHERE priority=4 AND state='running'"
            ).fetchone()
        ):
            if manual:
                raise HTTPException(409, "A scheduled batch is running")
            return
        self.cycling = True
        self.due = now + plan.minutes * 60
        outcome = "Interrupted"
        selected = 0
        try:
            self.persist()
            if not manual and not plan.inside(now):
                outcome = "Outside hours"
                return
            if self.read:
                await self.fetch(key, self.source.identify)
                if plan.persistent and self.source.account_id != getattr(
                    self, "schedule_uid", 3
                ):
                    raise HTTPException(403, "Invalid preparation account")
            if self.recover_schedule:
                self.recover_schedule = False
                for (b,) in self.db.execute(
                    "SELECT id FROM batches WHERE priority=4 AND state='paused' AND reason='Interrupted. Resume to continue.'"
                ).fetchall():
                    self.control(b, "resume", key)
                    outcome = "Resumed"
                    return
            midnight = (
                datetime.fromtimestamp(now)
                .replace(hour=0, minute=0, second=0, microsecond=0, fold=0)
                .timestamp()
            )
            used = self.db.execute(
                "SELECT count(*) FROM work JOIN batches ON id=batch WHERE priority=4 AND created>=?",
                (midnight,),
            ).fetchone()[0]
            limit = min(plan.cycle, plan.daily - used)
            if limit <= 0:
                outcome = "Daily limit reached"
                return
            items = {}
            for view in ["unread", "starred"] if plan.view == "union" else [plan.view]:
                for offset in range(0, 5000, 100):
                    if plan is not self.plan or not self.permitted(key):
                        return
                    page = await self.fetch(
                        key,
                        lambda view=view, offset=offset: self.source.entries(
                            view, plan.category, 100, offset
                        ),
                    )
                    for item in page.items:
                        if plan.categories and item.categoryId not in plan.categories:
                            continue
                        if plan.days and (
                            not item.publishedAt
                            or item.publishedAt.timestamp() < now - plan.days * 86400
                        ):
                            continue
                        items[item.id] = item
                    if not page.items or offset + len(page.items) >= page.total:
                        break
                    await asyncio.sleep(0.1)
            ordered = sorted(
                items.values(),
                key=lambda item: (
                    item.publishedAt.timestamp() if item.publishedAt else 0
                ),
                reverse=True,
            )
            self.a.remember(ordered)
            if self.translations:
                self.translations.remember(ordered)
            ids = []
            for item in ordered:
                if skipped(item):
                    continue
                if plan is not self.plan or not self.permitted(key):
                    return
                ready = (await self.readiness([item.id]))[0]
                if all(ready[k] for k in ASSETS[plan.mode]):
                    continue
                if self.db.execute(
                    """SELECT 1 FROM work w JOIN batches b ON b.id=w.batch LEFT JOIN plans p ON p.batch=b.id
                 WHERE article=? AND priority=4 AND (b.state='paused' OR (created>=? AND w.state IN ('failed','ready') AND coalesce(p.mode,'english')=?))""",
                    (item.id, midnight, plan.mode),
                ).fetchone():
                    continue
                ids.append(item.id)
                if len(ids) >= limit:
                    break
            if plan is not self.plan or not self.permitted(key):
                return
            if ids:
                self.enqueue_schedule(ids, key, plan)
                selected = len(ids)
            outcome = "Queued" if ids else "No eligible work"
        except HTTPException as exc:
            if exc.status_code in (401, 403) and plan is self.plan:
                self.schedule(plan.model_copy(update={"enabled": False}), None, now)
                outcome = "Authorization lost"
            else:
                outcome = "Check failed"
            raise
        finally:
            self.cycling = False
            with self.db:
                self.db.execute(
                    "INSERT OR REPLACE INTO cycles VALUES(?,?,?)",
                    (now, outcome, selected),
                )
                self.db.execute(
                    "DELETE FROM cycles WHERE started<?", (now - 30 * 86400,)
                )

    async def tick(self):
        from .maintenance import draining

        while True:
            await asyncio.sleep(2)
            if draining():
                continue
            try:
                await self.cycle(time.time())
            except (
                HTTPException,
                ValueError,
                KeyError,
                OSError,
                sqlite3.Error,
                RuntimeError,
            ):
                continue
