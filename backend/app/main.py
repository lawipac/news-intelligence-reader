import asyncio
import os
import secrets
import sqlite3
import time
from collections import deque
from pathlib import Path
from threading import Lock
from typing import Literal

import httpx
from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from dotenv import load_dotenv
from fastapi import APIRouter, Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import config, history
from . import entry_service as service
from . import miniflux as mf
from .live_miniflux import DevelopmentReader, IdentityError, offline_source

root = Path(__file__).resolve().parents[2]
if not os.environ.get("READER_SKIP_DOTENV"):
    load_dotenv(root / ".env", interpolate=False)


endpoint = config.live_endpoint()
source = (
    DevelopmentReader(endpoint, None)
    if endpoint
    else offline_source()
    if config.preview()
    else mf.SampleReader()
)


def writable():
    return (
        not source.preview
        and not config.preview()
        and not config.flag("READER_READ_ONLY", "true")
    )


def session_info():
    return {
        "authenticated": True,
        "editable": writable(),
        "source": "live"
        if isinstance(source, DevelopmentReader)
        else "preview"
        if source.preview
        else "sample",
    }


writes = deque()
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
sessions = {}
verified = set()
attempts = deque()
reads = deque()
lock = Lock()
clock = time.monotonic


@app.middleware("http")
async def guard(request: Request, call_next):
    host = request.headers.get("host")
    if host not in (
        "127.0.0.1:8080",
        "127.0.0.1:5173",
        "127.0.0.1:8081",
        "127.0.0.1:8082",
        "127.0.0.1:8083",
    ):
        return Response(status_code=403)
    if request.method != "GET" and (
        request.headers.get("origin") != "http://" + host
        or request.headers.get("x-reader") != "1"
    ):
        return Response(status_code=403)
    response = await call_next(request)
    response.headers.update(
        {
            "Cache-Control": "no-store",
            "Content-Security-Policy": "default-src 'self'; frame-ancestors 'none'; object-src 'none'; base-uri 'none'; form-action 'self'",
            "Referrer-Policy": "no-referrer",
            "X-Content-Type-Options": "nosniff",
        }
    )
    return response


@app.exception_handler(RequestValidationError)
async def invalid(request, exc):
    return JSONResponse({"detail": "Invalid request"}, 422)


def throttle(queue, limit):
    with lock:
        now = clock()
        while queue and queue[0] <= now - 60:
            queue.popleft()
        if len(queue) >= limit:
            raise HTTPException(429, "Please wait a minute before trying again.")
        queue.append(now)


def owner(request: Request):
    key = request.cookies.get("reader")
    if sessions.get(key, 0) <= clock():
        verified.discard(key)
        sessions.pop(key, None)
        raise HTTPException(401, "Sign in required")
    return key


class Login(BaseModel):
    password: str = Field(min_length=1, max_length=512)


@app.get("/api/health")
def health():
    return {"ok": True}


@app.post("/api/auth/login")
def login(data: Login, response: Response):
    throttle(attempts, 6)
    hashed = os.getenv("READER_PASSWORD_HASH")
    if not hashed:
        raise HTTPException(503, "Set up the local owner password first.")
    try:
        PasswordHasher().verify(hashed, data.password)
    except (VerificationError, ValueError):
        raise HTTPException(401, "Incorrect password") from None
    key = secrets.token_urlsafe(32)
    with lock:
        for old in list(sessions):
            if sessions.get(old, 0) <= clock():
                verified.discard(old)
                sessions.pop(old, None)
        sessions[key] = clock() + 28800
    response.set_cookie("reader", key, httponly=True, samesite="strict", max_age=28800)
    return session_info()


@app.post("/api/auth/logout")
def logout(response: Response, key=Depends(owner)):  # noqa: B008
    verified.discard(key)
    sessions.pop(key, None)
    response.delete_cookie("reader")
    return {"authenticated": False}


api = APIRouter(prefix="/api", dependencies=[Depends(owner)])


@api.get("/auth/session")
def session(key=Depends(owner)):  # noqa: B008
    info = session_info()
    if isinstance(source, DevelopmentReader):
        info["remaining"] = max(0, int(sessions.get(key, 0) - clock()))
    return info


def invalidate(reason):
    with lock:
        sessions.clear()
        verified.clear()
        source.category_cache = None
        source.counters.cached = None
        source.counters.mapping = None
    raise HTTPException(401, reason)


@api.get("/connection")
async def connection(request: Request):
    if not isinstance(source, DevelopmentReader):
        raise HTTPException(404)
    key = owner(request)
    verified.discard(key)
    info = await upstream(source.identify)
    owner(request)
    verified.add(key)
    return {**info, "remaining": max(0, int(sessions.get(key, 0) - clock()))}


async def protected(request, action):
    if not isinstance(source, DevelopmentReader):
        return await upstream(action)
    key = owner(request)
    if key not in verified:
        raise HTTPException(403, "Verify connection first")
    data = await upstream(action)
    owner(request)
    if key not in verified:
        raise HTTPException(403, "Verify connection first")
    return data


async def upstream(action):
    throttle(reads, 120)
    try:
        async with asyncio.timeout(15):
            return await action()
    except IdentityError as exc:
        invalidate(str(exc))
    except httpx.HTTPStatusError as e:
        code = e.response.status_code
        if code in (401, 403):
            if isinstance(source, DevelopmentReader):
                invalidate("Upstream authentication failed")
            raise HTTPException(502, "Upstream authentication failed") from None
        if code == 404:
            raise HTTPException(404, "Article unavailable") from None
        if code == 429:
            raise HTTPException(429, "Feed busy. Try again later.") from None
        raise HTTPException(502, "Feed request failed") from None
    except (TimeoutError, httpx.TimeoutException):
        raise HTTPException(504, "Feed timed out") from None
    except (
        httpx.HTTPError,
        ValueError,
        TypeError,
        KeyError,
        AttributeError,
        IndexError,
    ):
        raise HTTPException(502, "Invalid feed response") from None


@api.get("/categories")
async def categories(request: Request, refresh: bool = False):
    return await protected(request, lambda: source.categories(refresh))


@api.get("/entries")
async def entries(
    request: Request,
    view: Literal["all", "unread", "starred"] = "unread",
    category: int | None = Query(None, gt=0),
    limit: int = Query(30, ge=1, le=100),
    offset: int = Query(0, ge=0, le=1000000),
):
    page = await protected(
        request, lambda: source.entries(view, category, limit, offset)
    )
    if isinstance(source, DevelopmentReader):
        page.historyAvailable = False
    elif not source.preview:
        page.historyAvailable = await asyncio.to_thread(attach_history, page.items)
    return page


@api.get("/entries/{entry_id}")
async def detail(request: Request, entry_id: int):
    if entry_id < 1:
        raise HTTPException(422)
    item = await protected(request, lambda: source.entry(entry_id))
    if isinstance(source, DevelopmentReader):
        item.historyAvailable = False
    elif not source.preview:
        item.historyAvailable = await asyncio.to_thread(attach_history, [item])
    return item


def attach_history(items):
    try:
        history.attach(items)
        return True
    except (sqlite3.Error, OSError, ValueError):
        return False


@api.get("/counts")
async def counts(
    request: Request, category: int | None = Query(None, gt=0), refresh: bool = False
):
    return await protected(request, lambda: source.counts(category, refresh))


@api.get("/entries/{entry_id}/state")
async def check(entry_id: int):
    if source.preview:
        raise HTTPException(403, "Sample operation unavailable")
    throttle(reads, 120)
    return await service.run(entry_id)


def require_edit():
    if not writable():
        raise HTTPException(403, "Read-only mode")
    throttle(writes, 60)


@api.put("/entries/{entry_id}/status", dependencies=[Depends(require_edit)])
async def status(entry_id: int, data: service.Status):
    return await service.run(entry_id, "status", data.status)


@api.put("/entries/{entry_id}/star", dependencies=[Depends(require_edit)])
async def star(entry_id: int, data: service.Star):
    return await service.run(entry_id, "starred", data.starred)


app.include_router(api)
app.mount(
    "/", StaticFiles(directory=root / "frontend/dist", html=True, check_dir=False)
)
