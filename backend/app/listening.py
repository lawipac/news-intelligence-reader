"""Queue snapshots and recovery. Only IDs, states and timing survive restart."""

import time
from typing import Literal

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, Field, model_validator

from .meaning import require_text


class Ref(BaseModel, extra="forbid"):
    id: int = Field(gt=0, lt=2**53)
    state: Literal["waiting", "played", "skipped", "failed"] = "waiting"


class Progress(BaseModel, extra="forbid"):
    rows: list[Ref] = Field(max_length=500)
    current: int | None
    position: float = Field(ge=0, le=86400)
    listened: float = Field(ge=0, le=1e9)
    complete: bool = False
    language: Literal["en", "zh"] = "en"
    mode: Literal["en", "zh", "en-zh", "zh-en"] = "en"
    override: Literal["en", "zh", "en-zh", "zh-en"] | None = None
    covered: float = Field(default=0, ge=0, le=86400)
    heard: list[Literal["en", "zh"]] = Field(default_factory=list, max_length=2)
    done: list[Literal["en", "zh"]] = Field(default_factory=list, max_length=2)
    recording: str = Field(default="", pattern="^([a-f0-9]{32})?$")

    @model_validator(mode="after")
    def consistent(self):
        ids = {row.id for row in self.rows}
        if len(ids) != len(self.rows) or (
            self.current not in ids if ids else self.current is not None
        ):
            raise ValueError("Invalid queue")
        return self


def restore(db):
    row = db.execute("SELECT saved,value FROM listening WHERE id=1").fetchone()
    if row and row[0] > time.time() - 7 * 86400:
        return Progress.model_validate_json(row[1])
    if row:
        with db:
            db.execute("DELETE FROM listening")
    return None


def routes(current, read_page, read_entry):
    router = APIRouter(prefix="/listening")

    @router.get("/snapshot")
    async def snapshot(
        request: Request,
        view: Literal["all", "unread", "starred"],
        category: int | None = Query(None, gt=0),
    ):
        a = current()
        limit = a.cache.p.queue_limit
        seen = {}
        offset = 0
        total = None
        changed = False
        omitted = 0
        for _ in range(6):
            page = await read_page(
                request, view, category, min(100, limit - len(seen)), offset
            )
            if total is None:
                total = page.total
            changed |= total != page.total
            for item in page.items:
                seen.setdefault(item.id, item.title)
            omitted += getattr(page, "omitted", 0)
            consumed = len(page.items) + getattr(page, "omitted", 0)
            offset += consumed
            if not consumed or offset >= total or len(seen) >= limit:
                break
        return {
            "rows": [{"id": i, "title": title} for i, title in seen.items()],
            "total": max(0, total - omitted),
            "partial": changed or len(seen) != total - omitted,
            "limit": limit,
        }

    @router.get("/session")
    async def session():
        c = current().cache
        return {
            "queue": restore(c.db),
            "gap": c.p.gap_ms,
            "lookahead": c.p.lookahead,
            "reverse": c.p.reverse,
            "limit": c.p.queue_limit,
        }

    @router.put("/session")
    async def save(progress: Progress):
        a = current()
        db = a.cache.db
        prior = restore(db)
        allowed = set(a.items)
        if prior:
            allowed.update(row.id for row in prior.rows)
        if any(row.id not in allowed for row in progress.rows):
            raise HTTPException(409, "Reload the queue before saving")
        with db:
            if progress.rows:
                db.execute(
                    "INSERT OR REPLACE INTO listening VALUES(1,?,?)",
                    (time.time(), progress.model_dump_json()),
                )
            else:
                db.execute("DELETE FROM listening")
        return {"saved": True}

    @router.get("/resolve/{entry_id}")
    async def resolve(request: Request, entry_id: int):
        a = current()
        saved = restore(a.cache.db)
        if not saved or not any(row.id == entry_id for row in saved.rows):
            raise HTTPException(404, "Article unavailable")
        item = await read_entry(request, entry_id)
        require_text(item)
        return {"id": item.id, "title": item.title}

    return router
