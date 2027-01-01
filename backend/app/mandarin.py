"""Sample and verified dev narration. Only the server can select article text."""

import asyncio
import json
import os
import re
from pathlib import Path
from typing import Literal

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request, Response

from . import deployment
from .audio_cache import Preferences
from .audio_cache import validate as check_wave
from .meaning import require_text
from .translation import Job, digest

KO = ["zf_" + s for s in ("xiaobei", "xiaoni", "xiaoxiao", "xiaoyi")] + [
    "zm_" + s for s in ("yunjian", "yunxi", "yunxia", "yunyang")
]
QWEN = ["Serena", "Vivian", "Uncle_Fu"]


def validate(p):
    if p.zh_provider == "default":
        if p.zh_voice != "ZH":
            raise HTTPException(422, "Choose the Melo Mandarin voice")
        return
    if p.zh_voice not in (KO if p.zh_provider == "ko" else QWEN) or (
        p.zh_provider != "ko" and p.zh_speed != 1
    ):
        raise HTTPException(422, "Choose a matching Mandarin voice and speed")


def payload(p, text):
    validate(p)
    return {
        "input": text,
        "provider": p.zh_provider,
        "voice": p.zh_voice,
        "speed": p.zh_speed,
        "normalize": p.zh_normalize,
    }


class Provider:
    def __init__(self, transport=None):
        self.http = httpx.AsyncClient(
            base_url=deployment.studio("MANDARIN"),
            transport=transport,
            trust_env=False,
            # Windows Proactor can raise WSAECONNRESET when an idle Studio
            # socket is reused after the server's keep-alive timeout.
            limits=httpx.Limits(max_keepalive_connections=0 if os.name == "nt" else 20),
            timeout=httpx.Timeout(380, connect=3),
        )

    def headers(self):
        if getattr(self, "synthetic", False):
            return {}
        key = Path(os.environ["READER_MANDARIN_KEY_FILE"]).read_text("ascii").strip()
        if not re.fullmatch(r"[a-zA-Z0-9_-]{32,128}", key):
            raise ValueError
        return {"Authorization": "Bearer " + key}

    async def info(self, path):
        r = await self.http.get("/v1/" + path, headers=self.headers(), timeout=4)
        r.raise_for_status()
        return r.json()

    async def render(self, q):
        rev = (await self.info("revision"))["revision"]
        async with self.http.stream(
            "POST", "/v1/synthesize", headers=self.headers(), json=q
        ) as r:
            r.raise_for_status()
            identity = r.headers["x-narration-id"]
            if r.headers.get("content-type") != "audio/wav" or not all(
                re.fullmatch("[0-9a-f]{64}", v) for v in (identity, rev)
            ):
                raise ValueError
            buf = bytearray()
            async for chunk in r.aiter_bytes():
                if len(buf) + len(chunk) > 48000000:
                    raise ValueError
                buf.extend(chunk)
            return rev, identity, bytes(buf)


def signature(i, status, headline):
    v = status["active"]
    return f"zh:{i}:{v['id']}:{int(headline)}:" + digest(
        [status["source"], v["title"], v["excerpt"]]
    )


def briefing(i, state, p):
    v = state["active"]
    key = signature(i, state, p.headline)
    text = v["title"].strip()
    excerpt = (v["excerpt"] or "").strip()
    if not p.headline and excerpt:
        if not text.endswith(("。", "？", "！", "…")):
            text += "。"
        # Studio's Kokoro renderer joins double-dash phrases with 350 ms of quiet.
        if p.zh_provider in ("ko", "default"):
            text += "——"
        text += excerpt
    return key, payload(p, text), not excerpt


def routes(current, translator, authorize, enabled):
    def guard():
        if not enabled():
            raise HTTPException(404, "Mandarin disabled")

    api = APIRouter(prefix="/mandarin", dependencies=[Depends(guard)])

    @api.get("/system")
    async def system():
        svc = current().zh
        try:
            health = await svc.info("health")
            caps = await svc.info("capabilities")
            return {
                "ready": caps["rate"] == 24000,
                "device": health["device"],
                "voices": caps["voices"],
            }
        except (KeyError, TypeError, OSError, ValueError, httpx.HTTPError):
            return {"ready": False}

    @api.post("/preview")
    async def preview(p: Preferences):
        a = current()
        try:
            async with asyncio.timeout(90), a.worker.slot({"priority": 1}):
                _, _, wav = await a.zh.render(
                    payload(
                        p,
                        "悉尼港的第一班渡轮已经出发。今天的天气晴朗，适合在海边散步。",
                    )
                )
                check_wave(wav)
                return Response(wav, media_type="audio/wav")
        except (KeyError, TypeError, OSError, ValueError, httpx.HTTPError):
            raise HTTPException(503, "Mandarin preview unavailable") from None

    @api.get("/storage")
    async def storage(request: Request):
        c = current().cache
        t = translator(request)
        versions = {
            r["id"] for r in t.db.execute("SELECT id FROM versions WHERE active=1")
        }
        sizes = {"en": 0, "zh": 0, "previous": 0}
        for row in c.db.execute("SELECT signature,bytes,active FROM clips"):
            parts = row["signature"].split(":")
            key = "en"
            if parts[0] == "zh":
                key = "zh" if int(parts[2]) in versions else "previous"
            sizes[key if row["active"] else "previous"] += row["bytes"]
        return sizes

    @api.post("/{i}/{action}")
    async def submit(
        request: Request,
        i: int,
        action: Literal["play", "prepare", "regenerate", "second"],
    ):
        a = current()
        t = translator(request)
        if i not in a.items or i not in t.items:
            raise HTTPException(404, "Refresh articles")
        require_text(a.items[i])
        auth = authorize(request, t)
        priority = {"play": 0, "second": 0.5, "regenerate": 1, "prepare": 2}[action]
        state = t.status(i)
        if not state["active"]:
            state = await t.submit(
                i, Job(source=state["source"]), auth, admission=priority
            )
        key, q, fallback = briefing(i, state, a.cache.p)
        force = action == "regenerate"
        row = a.cache.lookup(key)
        if not force and await a.valid(row):
            a.cache.pin(row["id"])
            return {
                "state": "ready",
                "id": row["id"],
                "hit": True,
                "clip": row["id"],
                "recorded": json.loads(row["settings"]),
            }
        return a.enqueue(a.items[i], force, priority, key, q, fallback, auth)

    return api
