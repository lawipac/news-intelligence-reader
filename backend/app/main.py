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

from . import entry_service as service
from . import history
from . import miniflux as mf
from . import mock_miniflux as mock

root = Path(__file__).resolve().parents[2]
load_dotenv(root / ".env", interpolate=False)


def writable():
    if (
        os.getenv("READER_MOCK_MODE", "true").lower() != "true"
        or os.getenv("READER_ALLOW_LIVE_WRITES", "false").lower() != "false"
    ):
        raise RuntimeError("Only synthetic data is supported")
    return os.getenv("READER_READ_ONLY", "true").lower() == "false"


writable()
writes = deque()
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
sessions = {}
attempts = deque()
reads = deque()
lock = Lock()
clock = time.monotonic


@app.middleware("http")
async def guard(request: Request, call_next):
    host = request.headers.get("host")
    if host not in ("127.0.0.1:8080", "127.0.0.1:5173", "127.0.0.1:8081"):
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
                sessions.pop(old, None)
        sessions[key] = clock() + 28800
    response.set_cookie("reader", key, httponly=True, samesite="strict", max_age=28800)
    return {"authenticated": True, "editable": writable()}


@app.post("/api/auth/logout")
def logout(response: Response, key=Depends(owner)):  # noqa: B008
    sessions.pop(key, None)
    response.delete_cookie("reader")
    return {"authenticated": False}


api = APIRouter(prefix="/api", dependencies=[Depends(owner)])


@api.get("/auth/session")
def session():
    return {"authenticated": True, "editable": writable()}


def upstream(action):
    throttle(reads, 120)
    try:
        return action()
    except httpx.HTTPStatusError as e:
        code = e.response.status_code
        if code == 404:
            raise HTTPException(404, "Article unavailable") from None
        if code == 429:
            raise HTTPException(429, "Feed busy. Try again later.") from None
        raise HTTPException(502, "Feed request failed") from None
    except httpx.TimeoutException:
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
def categories():
    return upstream(
        lambda: [
            mf.Category(id=c["id"], title=mf.plain(c["title"]))
            for c in mf.fetch("categories")
        ]
    )


@api.get("/entries")
def entries(
    view: Literal["all", "unread", "starred"] = "unread",
    category: int | None = Query(None, gt=0),
    limit: int = Query(30, ge=1, le=100),
    offset: int = Query(0, ge=0, le=1000000),
):
    def load():
        path = f"categories/{category}/entries" if category else "entries"
        filters = {
            "unread": {"status": "unread"},
            "starred": {"starred": "true"},
            "all": {},
        }[view]
        data = mf.fetch(
            path,
            limit=limit,
            offset=offset,
            order="published_at",
            direction="desc",
            **filters,
        )
        if not isinstance(data["entries"], list) or data["total"] < 0:
            raise ValueError
        items = [mf.project(row) for row in data["entries"][:limit]]
        available = attach_history(items)
        return mf.Page(
            historyAvailable=available,
            total=data["total"],
            offset=offset,
            limit=limit,
            items=items,
        )

    return upstream(load)


@api.get("/entries/{entry_id}")
def detail(entry_id: int):
    if entry_id < 1:
        raise HTTPException(422)
    item = upstream(lambda: mf.project(mf.fetch(f"entries/{entry_id}"), True))
    item.historyAvailable = attach_history([item])
    return item


def attach_history(items):
    try:
        history.attach(items)
        return True
    except (sqlite3.Error, OSError, ValueError):
        return False


@api.get("/counts")
def counts():
    return upstream(mock.counts)


@api.get("/entries/{entry_id}/state")
async def check(entry_id: int):
    throttle(reads, 120)
    return await service.run(entry_id)


def require_edit():
    if not writable():
        raise HTTPException(403, "Read-only sample mode")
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
