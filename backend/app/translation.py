"""Account-local Reader translations, including ephemeral mobile article chunks."""

import asyncio
import json
import os
import re
import sqlite3
import time
from hashlib import sha256
from pathlib import Path
from typing import Literal

import httpx
from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, Field, PositiveInt

from . import deployment
from .dispatch import Dispatcher
from .meaning import REASON, meaningless

PRIMARY = "Qwen3-8B"
Model = Literal["Qwen3-8B", "HY-MT1.5-7B"]


class Result(BaseModel, extra="forbid"):
    title: str = Field(min_length=1, max_length=400)
    excerpt: str = Field(max_length=800)
    model: Model
    policy: str = Field(min_length=1, max_length=80)
    version: str = Field(pattern="^[a-f0-9]{64}$")
    glossary: str = Field(pattern="^[a-f0-9]{64}$")
    ms: int = Field(ge=0)
    validated: Literal[True]
    target: Literal["zh-Hans"]


class Selection(BaseModel, extra="forbid"):
    ids: list[PositiveInt] = Field(max_length=500)


# Only stable categories may leave Studio. Never echo raw errors or subscriber text.
PARAGRAPH_REASONS = {
    "Check numeric values": "numbers",
    "Check currency": "currency",
    "Check glossary term": "terminology",
    "Incomplete": "incomplete",
    "Missing Chinese text": "language",
    "Unexpected formatting": "format",
    "Unbalanced quotation marks": "quotes",
}


def paragraph_reason(response):
    try:
        data = response.json()
    except ValueError:
        return "validation"
    reason = data.get("detail") if isinstance(data, dict) else None
    return (
        PARAGRAPH_REASONS.get(reason, "validation")
        if isinstance(reason, str)
        else "validation"
    )


class ArticleChunk(BaseModel, extra="forbid"):
    source: str = Field(pattern="^[a-f0-9]{64}$")
    text: str = Field(min_length=1, max_length=480)


class Job(BaseModel, extra="forbid"):
    source: str = Field(pattern="^[a-f0-9]{64}$")
    model: Model = PRIMARY
    force: bool = False
    priority: int = Field(default=0, ge=0, le=5)


class Edit(BaseModel, extra="forbid"):
    action: Literal["restore", "remove"]
    version: PositiveInt
    source: str


def digest(value):
    return sha256(
        json.dumps(value, ensure_ascii=False, sort_keys=True).encode()
    ).hexdigest()


class Translations:
    def __init__(self, dev=False, worker=None, transport=None, *, folder=None):
        root = folder or Path(
            os.getenv("READER_DATA_DIR") or Path(__file__).resolve().parents[2] / "data"
        )
        folder = root / "translation" / ("dev-news-lawipac-3" if dev else "sample")
        folder.mkdir(parents=True, exist_ok=True)
        self.path = folder / "translations.sqlite"
        self.db = sqlite3.connect(self.path)
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS meaningless_entries(
          article INTEGER PRIMARY KEY, source TEXT NOT NULL,
          detected INTEGER NOT NULL, removed INTEGER NOT NULL DEFAULT 0);
        CREATE TABLE IF NOT EXISTS translation_failures(
          article INTEGER PRIMARY KEY, source TEXT NOT NULL,
          failed INTEGER NOT NULL, reason TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS versions(
          id INTEGER PRIMARY KEY AUTOINCREMENT, article INTEGER NOT NULL,
          source TEXT NOT NULL, fingerprint TEXT NOT NULL, created INTEGER NOT NULL,
          active INTEGER NOT NULL, payload TEXT NOT NULL);
        CREATE INDEX IF NOT EXISTS lookup ON versions(article,source,id);
        CREATE UNIQUE INDEX IF NOT EXISTS current ON versions(article,source) WHERE active=1;
        """)
        self.worker = worker or Dispatcher()
        self.client = httpx.AsyncClient(
            base_url=deployment.studio("TRANSLATION"),
            trust_env=False,
            # Windows Proactor can raise WSAECONNRESET when an idle Studio
            # socket is reused after the server's keep-alive timeout.
            limits=httpx.Limits(max_keepalive_connections=0 if os.name == "nt" else 20),
            transport=transport,
            timeout=30,
        )
        self.items = {}
        self.pending = {}
        self.chunk_lock = asyncio.Lock()
        self.chunk_window = time.monotonic()
        self.chunk_count = 0

    def studio_key(self):
        key = (
            "x" * 40
            if getattr(self, "synthetic", False)
            else Path(os.environ["READER_TRANSLATION_KEY_FILE"])
            .read_text("ascii")
            .strip()
        )
        if len(key) < 32:
            raise ValueError
        return key

    async def article_chunk(self, i, chunk, authorized):
        # Mobile publisher sessions stay on the device. Never persist their text in
        # the headline history or send it to an alternative provider.
        def check():
            if not authorized():
                raise HTTPException(403)
            self.check_visible(i)
            return self.current(i, chunk.source)[0]

        check()
        if time.monotonic() - self.chunk_window >= 60:
            self.chunk_window = time.monotonic()
            self.chunk_count = 0
        if self.chunk_lock.locked() or self.chunk_count >= 120:
            raise HTTPException(429, "Article translation busy")
        self.chunk_count += 1
        try:
            async with (
                self.chunk_lock,
                asyncio.timeout(60),
                self.worker.slot({"priority": 3.5}),
            ):
                key = self.studio_key()
                # A headline can introduce unrelated numbers or glossary terms.
                # As in the long-form reader, allow one independent Qwen pass
                # within the same admission slot, timeout and validation policy.
                reason = "validation"
                for standalone in (False, True):
                    if standalone and len(chunk.text) > 400:
                        break
                    title = check()
                    response = await self.client.post(
                        "/v1/translate",
                        headers={"Authorization": "Bearer " + key},
                        json={
                            "model": PRIMARY,
                            "target": "zh-Hans",
                            "title": chunk.text if standalone else title[:400],
                            "excerpt": "" if standalone else chunk.text,
                        },
                        timeout=45,
                    )
                    if response.status_code == 422:
                        reason = paragraph_reason(response)
                        continue
                    response.raise_for_status()
                    result = Result.model_validate(response.json())
                    if result.model != PRIMARY:
                        reason = "validation"
                        break
                    text = (result.title if standalone else result.excerpt).strip()
                    if not re.search(r"[\u3400-\u9fff]", text):
                        reason = "language"
                        continue
                    if re.search(r"</?\w|[{}]", text):
                        reason = "format"
                        continue
                    check()
                    return {"text": text, "model": PRIMARY, "target": "zh-Hans"}
                raise HTTPException(
                    422,
                    "Paragraph failed validation",
                    headers={"X-Reader-Validation": reason},
                )
        except (KeyError, OSError, ValueError, httpx.HTTPError):
            raise HTTPException(503, "Local article translation unavailable") from None

    def remember(self, items):
        items = list(items)
        for item in items:
            pair = (item.title.strip(), item.excerpt.strip())
            self.items[item.id] = (digest(["en", "zh-Hans", *pair]), pair)

        stubs = [
            (item.id, self.items[item.id][0], int(time.time() * 1000))
            for item in items
            if meaningless(*self.items[item.id][1])
        ]
        with self.db:
            if self.db.execute("SELECT 1 FROM meaningless_entries LIMIT 1").fetchone():
                self.db.executemany(
                    "DELETE FROM meaningless_entries WHERE article=? AND source<>?",
                    [(item.id, self.items[item.id][0]) for item in items],
                )
            if stubs:
                self.db.executemany(
                    "INSERT OR IGNORE INTO meaningless_entries(article,source,detected) VALUES(?,?,?)",
                    stubs,
                )
                self.db.executemany(
                    "DELETE FROM translation_failures WHERE article=?",
                    [(i,) for i, _, _ in stubs],
                )
        if self.db.execute("SELECT 1 FROM translation_failures LIMIT 1").fetchone():
            with self.db:
                self.db.executemany(
                    "DELETE FROM translation_failures WHERE article=? AND source<>?",
                    ((item.id, self.items[item.id][0]) for item in items),
                )

    def check_visible(self, i):
        if self.db.execute(
            "SELECT 1 FROM meaningless_entries WHERE article=? AND removed=1", (i,)
        ).fetchone():
            raise HTTPException(404, "Deleted from Reader")

    def current(self, i, source):
        if i not in self.items or self.items[i][0] != source:
            raise HTTPException(409, "Source changed. Refresh articles.")
        return self.items[i][1]

    def status(self, i, history=False):
        if i not in self.items:
            raise HTTPException(409, "Refresh articles")
        source = self.items[i][0]
        data = {"source": source, "versions": [], "active": None, "outdated": False}
        for row in self.db.execute(
            "SELECT * FROM versions WHERE article=? ORDER BY id DESC", (i,)
        ):
            stale = row["source"] != source
            if stale:
                data["outdated"] = True
            if history or (row["active"] and not stale):
                record = dict(
                    id=row["id"],
                    created=row["created"],
                    stale=stale,
                    **json.loads(row["payload"]),
                )
                if history:
                    data["versions"].append(record)
                if row["active"] and not stale:
                    data["active"] = record
                    if not history:
                        break
        if meaningless(*self.items[i][1]):
            data["failure"] = REASON
            data["meaningless"] = True
        elif not data["active"]:
            failure = self.db.execute(
                "SELECT reason FROM translation_failures WHERE article=? AND source=?",
                (i, source),
            ).fetchone()
            if failure:
                data["failure"] = failure[0]
        return data

    def edit(self, i, e):
        self.current(i, e.source)
        if i in self.pending:
            raise HTTPException(409, "Article busy")
        row = self.db.execute(
            "SELECT source,active FROM versions WHERE article=? AND id=?",
            (i, e.version),
        ).fetchone()
        if not row:
            raise HTTPException(404)
        with self.db:
            if e.action == "remove":
                self.db.execute("DELETE FROM versions WHERE id=?", (e.version,))
            else:
                if row["source"] != e.source:
                    raise HTTPException(409, "Outdated source")
                self.db.execute(
                    "UPDATE versions SET active=0 WHERE article=? AND source=?",
                    (i, e.source),
                )
                self.db.execute("UPDATE versions SET active=1 WHERE id=?", (e.version,))
                self.db.execute(
                    "DELETE FROM translation_failures WHERE article=?", (i,)
                )
        return self.status(i, True)

    async def generate(self, i, j, slot, authorized):
        try:
            return await self._generate(i, j, slot, authorized)
        except HTTPException as exc:
            # Failed regeneration must never displace a usable translation.
            if (
                (
                    exc.status_code == 422
                    or (exc.status_code == 503 and not deployment.enabled())
                )
                and authorized()
                and self.items.get(i, (None,))[0] == j.source
                and not self.status(i)["active"]
            ):
                with self.db:
                    self.db.execute(
                        "INSERT OR REPLACE INTO translation_failures VALUES(?,?,?,?)",
                        (i, j.source, int(time.time() * 1000), exc.detail),
                    )
            raise

    async def _generate(self, i, j, slot, authorized):
        try:
            async with asyncio.timeout(60), self.worker.slot(slot):
                title, excerpt = self.current(i, j.source)
                if not authorized():
                    raise HTTPException(403)
                key = self.studio_key()
                # Only a recognized Studio validation failure permits one model switch.
                candidates = (
                    (PRIMARY, "HY-MT1.5-7B") if j.model == PRIMARY else (j.model,)
                )
                for requested in candidates:
                    response = await self.client.post(
                        "/v1/translate",
                        json={
                            "title": title,
                            "excerpt": excerpt,
                            "model": requested,
                            "target": "zh-Hans",
                        },
                        headers={"Authorization": "Bearer " + key},
                    )
                    if response.status_code != 422:
                        break
                    else:
                        try:
                            body = response.json()
                        except ValueError:
                            body = None
                        reason = body.get("detail") if isinstance(body, dict) else None
                        messages = {
                            "Check numeric values": "A number or amount could not be verified.",
                            "Check currency": "The currency could not be verified.",
                            "Check glossary term": "A required glossary term is missing.",
                            "Incomplete": "The translation is incomplete.",
                            "Missing Chinese text": "Chinese text is missing.",
                            "Unexpected formatting": "Unexpected formatting was detected.",
                            "Unbalanced quotation marks": "Quotation marks are unbalanced.",
                        }
                        hint = messages.get(reason) if isinstance(reason, str) else None
                        if requested == PRIMARY and (
                            hint or reason == "Invalid output"
                        ):
                            if not authorized():
                                raise HTTPException(403)
                            self.current(i, j.source)
                            continue
                        raise HTTPException(
                            422,
                            "Translation failed validation. "
                            + (hint + " " if hint else "")
                            + "Retry or choose another model.",
                        )
                response.raise_for_status()
                result = Result.model_validate(response.json())
                combined = result.title + "\n" + result.excerpt
                if not re.search("[一-鿿]", combined) or re.search(
                    r'```|\{\s*"(?:title|excerpt)"\s*:|\]\s*\}\s*$',
                    combined,
                    re.MULTILINE,
                ):
                    raise HTTPException(
                        422,
                        "Invalid Chinese text or formatting. Retry or choose another model.",
                    )
                if (
                    result.model != requested
                    or bool(excerpt) != bool(result.excerpt.strip())
                    or not result.title.strip()
                ):
                    raise ValueError
                if not authorized():
                    raise HTTPException(403)
                self.current(i, j.source)
                fingerprint = digest(
                    [
                        j.source,
                        "studio",
                        result.model,
                        "Q4_K_M",
                        result.version,
                        result.policy,
                        result.glossary,
                    ]
                )
                if (
                    hasattr(self, "max_bytes")
                    and self.path.stat().st_size + 65536 > self.max_bytes
                ):
                    raise HTTPException(409, "Translation storage limit reached")
                with self.db:
                    self.db.execute(
                        "UPDATE versions SET active=0 WHERE article=? AND source=?",
                        (i, j.source),
                    )
                    self.db.execute(
                        "DELETE FROM translation_failures WHERE article=?", (i,)
                    )
                    self.db.execute(
                        "INSERT INTO versions(article,source,fingerprint,created,active,payload) VALUES(?,?,?,?,1,?)",
                        (
                            i,
                            j.source,
                            fingerprint,
                            int(time.time() * 1000),
                            result.model_dump_json(),
                        ),
                    )
                return self.status(i, True)
        except (
            OSError,
            KeyError,
            ValueError,
            httpx.HTTPError,
            TimeoutError,
            sqlite3.Error,
        ):
            raise HTTPException(
                503, "Translation unavailable. Retry when Studio is ready."
            ) from None
        finally:
            self.pending.pop(i, None)

    async def submit(self, i, j, authorized, *, admission=None):
        if meaningless(*self.current(i, j.source)):
            raise HTTPException(422, REASON)
        if not j.force and self.status(i)["active"]:
            return self.status(i, True)
        # Audio uses 0–2 for playback, 3–4 for preparation.
        priority = [2.5, 4.1, 4.2, 4.3, 4.4, 4.5][j.priority]
        if admission is not None:
            priority = admission
        if i in self.pending:
            other, slot, task = self.pending[i]
            if (other.source, other.model) != (j.source, j.model):
                raise HTTPException(409, "Article busy")
            slot["priority"] = min(slot["priority"], priority)
            self.worker.changed.set()
        else:
            if len(self.pending) >= 32:
                raise HTTPException(429, "Translation queue full")
            slot = {"priority": priority}
            task = asyncio.create_task(self.generate(i, j, slot, authorized))
            self.pending[i] = (j, slot, task)
        return await asyncio.shield(task)

    async def close(self):
        jobs = [t for _, _, t in self.pending.values()]
        for task in jobs:
            task.cancel()
        await asyncio.gather(*jobs, return_exceptions=True)
        await self.client.aclose()
        self.db.close()


def routes(service, authorize):
    api = APIRouter(prefix="/translation")

    @api.get("/{i}/paragraph")
    async def paragraph_support(request: Request, i: PositiveInt):
        s = service(request)
        if not authorize(request, s)():
            raise HTTPException(403)
        s.check_visible(i)
        if i not in s.items:
            raise HTTPException(409, "Reopen the article")
        return {
            "source": s.items[i][0],
            "model": PRIMARY,
            "target": "zh-Hans",
            "maxChars": 480,
        }

    @api.post("/{i}/paragraph")
    async def paragraph(request: Request, i: PositiveInt):
        s = service(request)
        allowed = authorize(request, s)
        if not allowed():
            raise HTTPException(403)
        if (
            request.headers.get("content-type", "").split(";")[0].strip()
            != "application/json"
        ):
            raise HTTPException(415)
        raw = bytearray()
        async for part in request.stream():
            if len(raw) + len(part) > 4096:
                raise HTTPException(413)
            raw.extend(part)
        # FastAPI's default validation response can echo subscriber text.
        try:
            chunk = ArticleChunk.model_validate_json(raw)
        except ValueError:
            raise HTTPException(422, "Invalid paragraph") from None
        if not chunk.text.strip() or "\x00" in chunk.text:
            raise HTTPException(422, "Invalid paragraph")
        return await s.article_chunk(i, chunk, allowed)

    @api.post("/status")
    async def status(request: Request, selection: Selection):
        s = service(request)
        return {
            "items": {i: s.status(i) for i in selection.ids if i in s.items},
            "count": s.db.execute("SELECT count(*) FROM versions").fetchone()[0],
            "size": s.path.stat().st_size,
        }

    @api.get("/meaningless")
    async def stubs(request: Request, offset: int = Query(0, ge=0)):
        db = service(request).db
        rows = db.execute(
            "SELECT article AS id,source,detected AS failed FROM meaningless_entries WHERE removed=0 ORDER BY detected DESC,article DESC LIMIT 10 OFFSET ?",
            (offset,),
        )
        return {
            "items": [dict(row, reason=REASON) for row in rows],
            "total": db.execute(
                "SELECT count(*) FROM meaningless_entries WHERE removed=0"
            ).fetchone()[0],
        }

    @api.delete("/meaningless/{i}")
    async def remove_stub(
        request: Request, i: PositiveInt, source: str = Query(pattern="^[a-f0-9]{64}$")
    ):
        s = service(request)
        if not authorize(request, s)():
            raise HTTPException(403)
        if not meaningless(*s.current(i, source)):
            raise HTTPException(409, "Article has changed")
        with s.db:
            if not s.db.execute(
                "UPDATE meaningless_entries SET removed=1 WHERE article=? AND source=? AND removed=0",
                (i, source),
            ).rowcount:
                raise HTTPException(409, "Refresh the category")
        return {"removed": True}

    @api.get("/failures")
    async def failures(request: Request, offset: int = Query(0, ge=0)):
        db = service(request).db
        rows = db.execute(
            "SELECT article AS id,source,reason,failed FROM translation_failures "
            "ORDER BY failed DESC,article DESC LIMIT 10 OFFSET ?",
            (offset,),
        )
        return {
            "items": [dict(row) for row in rows],
            "total": db.execute("SELECT count(*) FROM translation_failures").fetchone()[
                0
            ],
        }

    @api.get("/{i}")
    async def history(request: Request, i: PositiveInt):
        return service(request).status(i, True)

    @api.post("/{i}")
    async def run(request: Request, i: PositiveInt, j: Job):
        s = service(request)
        return await s.submit(i, j, authorize(request, s))

    @api.put("/{i}")
    async def edit(request: Request, i: PositiveInt, e: Edit):
        return service(request).edit(i, e)

    @api.delete("")
    async def clear(request: Request, confirmation: Literal["clear"]):
        s = service(request)
        if s.pending:
            raise HTTPException(409, "Translation jobs running")
        with s.db:
            s.db.execute("DELETE FROM versions")
            s.db.execute("DELETE FROM translation_failures")
        s.db.execute("VACUUM")
        return {"cleared": True}

    return api
