"""Authenticated local narration of server-resolved samples or verified dev entries."""

import asyncio
import json
import os
import re
import shutil
import sqlite3
import time
import wave
from typing import Literal
from uuid import uuid4

import httpx
from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from . import deployment, history, mandarin
from .audio_cache import Cache, Preferences, briefing, signature
from .dispatch import Dispatcher
from .meaning import require_text
from .preparation import Preparation, preparation_routes


def capabilities():
    return {
        "audio": True,
        "api_version": 2,
        "capabilities": {
            "audio": True,
            "audio_preparation": True,
            "batch_regeneration": True,
            "audio_diagnostics": True,
        },
    }


class Batch(BaseModel):
    ids: list[int] = Field(max_length=100)


class Audio:
    def __init__(self, transport=None, *, dev=False, folder=None):
        url = (
            deployment.studio("KOKORO")
            if deployment.enabled()
            else os.getenv("READER_KOKORO_BASE_URL", "http://127.0.0.1:8880")
        )
        if (
            url != deployment.studio("KOKORO")
            or os.getenv("READER_TTS_PROVIDER", "kokoro") != "kokoro"
        ):
            raise RuntimeError("Only local Kokoro is supported")
        self.timeout = int(os.getenv("READER_KOKORO_TIMEOUT_SECONDS", "90"))
        if not 1 <= self.timeout <= 180:
            raise RuntimeError("Invalid narration timeout")
        self.http = httpx.AsyncClient(
            base_url=url,
            trust_env=False,
            # Windows Proactor can raise WSAECONNRESET when an idle Studio
            # socket is reused after the server's keep-alive timeout.
            limits=httpx.Limits(max_keepalive_connections=0 if os.name == "nt" else 20),
            transport=transport,
            timeout=httpx.Timeout(self.timeout, connect=5),
        )
        self.cache = Cache(
            folder or history.database().parent, dev=dev, keep_active=folder is not None
        )
        self.zh = (
            mandarin.Provider() if folder is None else mandarin.Provider(transport)
        )
        self.jobs = {}
        self.pending = {}
        self.worker = Dispatcher()
        self.guards = {}
        self.validation = asyncio.Semaphore(4)
        self.rev = None
        self.rev_until = 0
        self.backoff = 0
        self.preparation = Preparation(self)
        self.items = {}
        self.last_prune = 0

    async def close(self):
        await self.preparation.close()
        tasks = list(self.pending.values())
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        await self.http.aclose()
        await self.zh.http.aclose()
        self.cache.db.close()

    def remember(self, items):
        for item in items:
            if item.id not in self.items:
                self.cache.adopt(item)
            self.items[item.id] = item

    async def info(self, path):
        async with asyncio.timeout(5):
            r = await self.http.get(path)
            r.raise_for_status()
            return r.json()

    async def revision(self):
        try:
            rev = (await self.info("/v1/narration/revision"))["revision"]
            if re.fullmatch("[a-f0-9]{64}", rev):
                return rev
        except (httpx.HTTPError, TimeoutError, KeyError, TypeError, ValueError):
            pass
        return None

    async def render(self, q):
        async with self.http.stream("POST", "/v1/audio/speech", json=q) as r:
            r.raise_for_status()
            identity = r.headers["X-Narration-ID"]
            if (
                not re.fullmatch("[a-f0-9]{64}", identity)
                or r.headers.get("content-type") != "audio/wav"
            ):
                raise ValueError
            data = bytearray()
            async for chunk in r.aiter_bytes():
                if len(data) + len(chunk) > 48_000_000:
                    raise ValueError
                data.extend(chunk)
            return identity, bytes(data)

    async def valid(self, row):
        if not row:
            return False
        async with self.validation:
            return await asyncio.to_thread(self.cache.valid, row)

    async def work(self, job, article, key, q, force, authorized=None):
        c = self.cache
        start = time.perf_counter()
        c.protected.add(key)
        try:
            old = c.lookup(key)
            if await self.valid(old):
                job["previous"] = old["id"]
                if not force:
                    job.update(state="ready", clip=old["id"], hit=True)
                    c.pin(old["id"], job["priority"] <= 2)
                    return
            zh = key.startswith("zh:")
            if not zh and (
                not re.search("[a-zA-Z]", q["input"]) or len(q["input"]) > 6500
            ):
                job.update(
                    state="failed",
                    error="No English text available or too long. Try headline only.",
                )
                return
            async with self.worker.slot(job):
                if job["priority"] >= 3 and not any(
                    check() for check in self.guards.get(job["id"], [lambda: True])
                ):
                    job.update(state="withdrawn")
                    return
                job["state"] = "generating"
                self.worker.record("wait", start)
                if zh:
                    if not authorized():
                        raise ValueError
                    async with asyncio.timeout(390):
                        rev, identity, data = await self.zh.render(q)
                    if not authorized():
                        raise ValueError
                    uid = c.publish(article, key, q, identity, rev, data)
                    job["recorded"] = {k: q[k] for k in ("provider", "voice", "speed")}
                    c.pin(uid, job["priority"] <= 2)
                    job.update(state="ready", clip=uid, hit=False)
                    return
                async with asyncio.timeout(self.timeout):
                    if time.monotonic() < self.backoff and job["priority"] >= 2:
                        raise ConnectionError
                    if time.monotonic() >= self.rev_until:
                        self.rev = await self.revision()
                        if not self.rev:
                            self.backoff = time.monotonic() + 30
                            raise ConnectionError
                        self.rev_until = time.monotonic() + 5
                    render_start = time.perf_counter()
                    identity, data = await self.render(q)
                    self.backoff = 0
                    self.worker.record("synthesis", render_start)
                    uid = c.publish(article, key, q, identity, self.rev, data)
                    if job["priority"] <= 2:
                        c.pin(uid)
                    job.update(state="ready", clip=uid, hit=False)
        except (
            TimeoutError,
            OSError,
            EOFError,
            wave.Error,
            sqlite3.Error,
            httpx.HTTPError,
            KeyError,
            TypeError,
            ValueError,
        ) as exc:
            # Only definite connection failures before submission are retryable.
            if isinstance(
                exc, (httpx.ConnectError, httpx.ConnectTimeout, ConnectionError)
            ):
                job["retryable"] = True
                if not key.startswith("zh:") and self.backoff <= time.monotonic():
                    self.backoff = time.monotonic() + 30
            if isinstance(exc, OSError) and not isinstance(
                exc, (TimeoutError, ConnectionError)
            ):
                job["storage_error"] = True
            job.update(
                state="failed",
                unavailable=isinstance(
                    exc, (ConnectionError, TimeoutError, httpx.TransportError, OSError)
                ),
                error="Mandarin synthesis unavailable. Check Studio or retry."
                if key.startswith("zh:")
                else "Cache write failed"
                if isinstance(exc, OSError)
                and not isinstance(exc, (ConnectionError, TimeoutError))
                else "Narration unavailable. Check Kokoro and retry.",
            )
        finally:
            self.guards.pop(job["id"], None)
            c.protected.discard(key)
            if job["state"] in ("ready", "failed"):
                self.worker.record("hit" if job.get("hit") else job["state"], start)
                job["ms"] = round((time.perf_counter() - start) * 1000, 1)
            self.pending.pop(key, None)

    def submit(self, item, force, priority=None):
        if priority is None:
            priority = 1 if force else 0
        require_text(item)
        key, q, fallback = briefing(item, self.cache.p)
        if not re.search("[a-zA-Z]", q["input"]) and (
            force or not self.cache.lookup(key)
        ):
            raise HTTPException(422, "No English text available for narration")
        if len(q["input"]) > 6500 and (force or not self.cache.lookup(key)):
            raise HTTPException(422, "Try headline only")
        return self.enqueue(item, force, priority, key, q, fallback)

    def enqueue(self, item, force, priority, key, q, fallback=False, authorized=None):
        require_text(item)
        if key in self.pending:
            active = next(
                j
                for j in self.jobs.values()
                if j["signature"] == key and j["state"] in ("queued", "generating")
            )
            if force and not active["force"]:
                raise HTTPException(409, "Wait for current narration")
            if priority < active["priority"]:
                active["priority"] = priority
                self.worker.changed.set()
            return active
        if len(self.pending) >= 1000:
            raise HTTPException(429, "Audio queue full")
        if len(self.jobs) >= 1256:
            del self.jobs[
                next(
                    k
                    for k, j in self.jobs.items()
                    if j["state"] in ("ready", "failed", "withdrawn")
                )
            ]
        jid = uuid4().hex
        job = {
            "id": jid,
            "priority": priority,
            "state": "queued",
            "signature": key,
            "force": force,
            "fallback": fallback,
        }
        self.jobs[jid] = job
        self.pending[key] = asyncio.create_task(
            self.work(job, item.id, key, q, force, authorized)
        )
        return job


def routes(current):
    router = APIRouter()

    @router.get("/audio/diagnostics")
    async def diagnostics():
        a = current()
        c = a.cache
        try:
            free = shutil.disk_usage(c.folder).free
        except OSError:
            free = None
        return {
            "api_version": capabilities()["api_version"],
            "free_bytes": None if c.keep_active else free,
            "voice": c.p.voice,
            "mix": c.p.mix,
            "active_batches": c.db.execute(
                "SELECT COUNT(*) FROM batches WHERE state='running'"
            ).fetchone()[0],
            "pending": len(a.pending),
            "metrics": a.worker.metrics(),
            "cache": c.stats(),
        }

    @router.get("/audio/system")
    async def system():
        a = current()
        try:
            h = await a.info("/health")
            return {
                "ready": bool(await a.revision()),
                "device": h["device"],
                "gpu": h["gpu"],
                "precision": h["precision"],
                "voices": h["voices"],
            }
        except (httpx.HTTPError, TimeoutError, ValueError, KeyError, TypeError):
            return {"ready": False}

    @router.get("/audio/voices")
    async def voices():
        try:
            v = (await current().info("/v1/voices"))["voices"]
            if (
                isinstance(v, list)
                and v
                and all(re.fullmatch("[ab][fm]_[a-z]+", s) for s in v)
            ):
                return v
        except (httpx.HTTPError, TimeoutError, ValueError, KeyError, TypeError):
            pass
        raise HTTPException(503, "Kokoro voices unavailable")

    @router.get("/audio/preferences")
    async def preferences():
        return current().cache.p

    @router.put("/audio/preferences")
    async def save(p: Preferences):
        if current().cache.keep_active and p.gb > 10:
            raise HTTPException(422, "Account limit is 10 GB")
        mandarin.validate(p)
        old = current().cache.p
        if (p.voice, p.mix) != (old.voice, old.mix):
            available = await voices()
        else:
            available = [p.voice, p.mix]
        if p.voice not in available or (
            p.mix is not None and (p.mix not in available or p.mix[0] != p.voice[0])
        ):
            raise HTTPException(422, "Choose matching voices")
        a = current()
        a.preparation.settings(p)
        a.cache.save(p)
        return p

    @router.post("/audio/status")
    async def status(batch: Batch):
        a = current()
        c = a.cache
        if time.monotonic() - a.last_prune > 60:
            c.prune()
            a.last_prune = time.monotonic()
        start = time.perf_counter()
        rows = await metadata(batch)
        result = {
            i: (
                "generating"
                if signature(i, c.p.headline) in a.pending
                else "cached"
                if i in rows
                else "missing"
            )
            for i in batch.ids
            if i in a.items
        }
        a.worker.record("status", start)
        return result

    @router.post("/audio/metadata")
    async def metadata(batch: Batch):
        a = current()
        c = a.cache
        keys = [signature(i, c.p.headline) for i in batch.ids if i in a.items]
        if not keys:
            return {}
        rows = c.db.execute(
            "SELECT * FROM clips WHERE active=1 AND signature IN ("
            + ",".join("?" for _ in keys)
            + ")",
            keys,
        ).fetchall()
        good = await asyncio.gather(*(a.valid(row) for row in rows))
        return {
            row["article"]: dict(
                **json.loads(row["settings"]),
                created=row["created"],
                duration=row["duration"],
                bytes=row["bytes"],
            )
            for row, ok in zip(rows, good)
            if ok
        }

    def submit(entry_id, force, priority=None):
        a = current()
        if entry_id not in a.items:
            raise HTTPException(404, "Refresh the article list")
        return a.submit(a.items[entry_id], force, priority)

    @router.post("/entries/{entry_id}/audio")
    async def play(entry_id: int):
        a = current()
        # Let playback use the last good recording during an explicit replacement.
        if entry_id in a.items:
            require_text(a.items[entry_id])
            key = signature(entry_id, a.cache.p.headline)
            if key in a.pending:
                row = a.cache.lookup(key)
                if await a.valid(row):
                    a.cache.pin(row["id"])
                    return {
                        "state": "ready",
                        "clip": row["id"],
                        "hit": True,
                        "id": uuid4().hex,
                    }
        job = submit(entry_id, False)
        key = job["signature"]
        task = a.pending.get(key)
        if task and a.cache.lookup(key):
            # Return fast cache hits in the first response. A slow check keeps
            # running under its existing job ID, without holding up controls.
            await asyncio.wait({task}, timeout=0.035)
        return job

    @router.post("/entries/{entry_id}/audio/second")
    async def second(entry_id: int):
        return submit(entry_id, False, 0.5)

    @router.post("/entries/{entry_id}/audio/prepare")
    async def prepare(entry_id: int):
        return submit(entry_id, False, 2)

    @router.post("/audio/jobs/{jid}/withdraw")
    async def withdraw(jid: str):
        a = current()
        j = a.jobs.get(jid)
        if (
            j
            and j["id"] not in a.guards
            and j["priority"] == 2
            and j["state"] == "queued"
        ):
            task = a.pending.get(j["signature"])
            if task:
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)
                j.update(state="failed", error="Preparation withdrawn")
        return {"ok": True}

    @router.post("/entries/{entry_id}/audio/regenerate")
    async def regenerate(entry_id: int):
        return submit(entry_id, True)

    @router.get("/audio/jobs/{jid}")
    async def job(jid: str):
        result = current().jobs.get(jid)
        if not result:
            raise HTTPException(404, "Job expired. Retry.")
        return result

    @router.get("/audio/cache")
    async def stats():
        return current().cache.stats()

    @router.delete("/audio/cache")
    async def clear(language: Literal["en", "zh"] | None = None):
        c = current().cache
        c.prune(clear=True, language=language)
        return c.stats()

    @router.post("/audio/{uid}/keep")
    async def keep(uid: str):
        c = current().cache
        if not c.get(uid):
            raise HTTPException(404)
        c.pin(uid)
        return {"ok": True}

    @router.get("/audio/{uid}")
    async def stream(uid: str):
        c = current().cache
        row = c.get(uid)
        if not await current().valid(row):
            raise HTTPException(404, "Audio unavailable")
        c.pin(uid)
        return FileResponse(c.path(row), media_type="audio/wav")

    router.include_router(preparation_routes(current))
    return router
