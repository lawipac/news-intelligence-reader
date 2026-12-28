import asyncio
import os
import secrets
import sqlite3
import time
from collections import deque
from contextlib import asynccontextmanager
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

from . import audio, config, history, listening, mandarin, translation, write_policy
from . import entry_service as service
from . import miniflux as mf
from .live_miniflux import DevelopmentReader, IdentityError, offline_source
from .meaning import readable
from .miniflux_writer import Writer

root = Path(__file__).resolve().parents[2]
approval = os.getenv("READER_VERIFY_WRITE_APPROVAL")
if not os.environ.get("READER_SKIP_DOTENV"):
    load_dotenv(root / ".env", interpolate=False)


multi_live = bool(os.getenv("READER_MULTI_ACCOUNTS")) and not os.getenv(
    "READER_SKIP_DOTENV"
)
policy = None if multi_live else write_policy.configured(approval)
endpoint = None if multi_live else config.live_endpoint(policy is not None)
source = (
    DevelopmentReader(endpoint, None)
    if endpoint
    else offline_source()
    if not multi_live and config.preview()
    else mf.SampleReader()
)


writer = Writer(source, policy) if policy else None


def writable():
    if writer:
        return writer.reader is source
    return (
        not source.preview
        and not config.preview()
        and not config.flag("READER_READ_ONLY", "true")
    )


def dev_audio_configured():
    return (
        type(source) is DevelopmentReader
        and source.endpoint.origin.rstrip("/") == "https://news.lawipac.com"
        and os.getenv("MINIFLUX_EXPECTED_USERNAME") == "dev"
        and os.getenv("MINIFLUX_EXPECTED_USER_ID") == "3"
        and config.flag("READER_DEV_AUDIO", "false")
        and (
            writer is None
            or (
                writer.reader is source
                and writer.policy.mode == "interactive"
                and writer.policy.account == 3
            )
        )
    )


def audio_allowed():
    return config.flag("READER_TTS_ENABLED", "false") and (
        type(source) is mf.SampleReader
        or (dev_audio_configured() and source.account_id == 3)
    )


def current_audio():
    service = getattr(app.state, "audio", None)
    if not audio_allowed() or service is None or app.state.audio_source is not source:
        raise HTTPException(404, "Audio disabled")
    return service


def translation_enabled():
    return config.flag("READER_TRANSLATION_ENABLED", "false") and (
        type(source) is mf.SampleReader
        or (
            type(source) is DevelopmentReader
            and source.endpoint.origin.rstrip("/") == "https://news.lawipac.com"
            and os.getenv("MINIFLUX_EXPECTED_USERNAME") == "dev"
            and os.getenv("MINIFLUX_EXPECTED_USER_ID") == "3"
            and source.account_id == 3
            and config.flag("READER_DEV_TRANSLATION", "false")
            and (
                writer is None
                or (
                    writer.reader is source
                    and writer.policy.mode == "interactive"
                    and writer.policy.account == 3
                )
            )
        )
    )


def translator(request):
    if not translation_enabled() or source is not app.state.translation_source:
        raise HTTPException(404, "Translation disabled")
    dev = isinstance(source, DevelopmentReader)
    if dev and owner(request) not in verified:
        raise HTTPException(403, "Verify connection first")
    if app.state.translation is None:
        app.state.translation = translation.Translations(
            dev, app.state.audio.worker if app.state.audio else None
        )
    return app.state.translation


def translation_auth(request, service):
    key = owner(request)
    return lambda: (
        sessions.get(key, 0) > clock()
        and source is app.state.translation_source
        and translation_enabled()
        and service is app.state.translation
        and (type(source) is mf.SampleReader or key in verified)
    )


def mandarin_enabled():
    return (
        (
            type(source) is mf.SampleReader
            or (
                type(source) is DevelopmentReader
                and (
                    config.flag("READER_DEV_MANDARIN", "false")
                    or (
                        writer is None
                        and config.flag("READER_READ_ONLY", "false")
                        and not config.flag("READER_ALLOW_LIVE_WRITES", "false")
                        and config.flag("READER_VERIFY_DEV_MANDARIN", "false")
                    )
                )
            )
        )
        and audio_allowed()
        and translation_enabled()
        and config.flag("READER_MANDARIN_ENABLED", "false")
    )


def session_info():
    return {
        "authenticated": True,
        **(
            {"mandarin": True}
            if type(source) is mf.SampleReader and mandarin_enabled()
            else {}
        ),
        **(
            {"translation": True}
            if type(source) is mf.SampleReader and translation_enabled()
            else {}
        ),
        **(
            audio.capabilities()
            if type(source) is mf.SampleReader and audio_allowed()
            else {}
        ),
        "editable": writable(),
        **(
            {"writeMode": writer.policy.mode, "target": writer.policy.target}
            if writer
            else {}
        ),
        "source": "live"
        if isinstance(source, DevelopmentReader)
        else "preview"
        if source.preview
        else "sample",
    }


writes = deque()


def dev_preparation_configured():
    return dev_audio_configured() and all(
        config.flag("READER_" + flag, "false")
        for flag in (
            "DEV_PREPARATION",
            "TTS_ENABLED",
            "TRANSLATION_ENABLED",
            "DEV_TRANSLATION",
            "MANDARIN_ENABLED",
            "DEV_MANDARIN",
        )
    )


def bind_development(app):
    # No upstream calls at bind time. A persisted opt-in requires a fresh
    # version and identity check at each due time, before any discovery.
    a = audio.Audio(dev=True)
    app.state.audio = a
    app.state.audio_source = source
    enabled = dev_preparation_configured()
    if enabled:
        app.state.translation = translation.Translations(True, a.worker)
    a.preparation.bind(
        source,
        lambda key: (
            source is app.state.audio_source
            and key in verified
            and sessions.get(key, 0) > clock()
            and audio_allowed()
        ),
        read=upstream,
        translations=app.state.translation if enabled else None,
        unattended=(
            lambda: (
                source is app.state.audio_source
                and dev_preparation_configured()
                and source.account_id in (None, 3)
            )
        )
        if enabled
        else None,
    )


@asynccontextmanager
async def lifespan(app):
    app.state.translation_source = source
    app.state.translation = None
    app.state.audio_source = source
    app.state.audio = (
        audio.Audio() if type(source) is mf.SampleReader and audio_allowed() else None
    )
    if dev_preparation_configured():
        bind_development(app)
    if app.state.audio and type(source) is mf.SampleReader:
        if mandarin_enabled():
            app.state.translation = translation.Translations(
                False, app.state.audio.worker
            )
        app.state.audio.preparation.bind(
            source,
            translations=app.state.translation,
            unattended=(
                lambda: (
                    type(source) is mf.SampleReader
                    and source is app.state.audio_source
                    and mandarin_enabled()
                )
            )
            if mandarin_enabled()
            else None,
            authorized=lambda key: (
                source is app.state.audio_source
                and sessions.get(key, 0) > clock()
                and audio_allowed()
            ),
        )
    try:
        yield
    finally:
        if app.state.audio:
            await app.state.audio.close()
        if app.state.translation:
            await app.state.translation.close()
        if writer:
            await writer.drain()
        if source.preview:
            await source.close()


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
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
        *(
            ("127.0.0.1:8086", "127.0.0.1:8087", "127.0.0.1:8088")
            if type(source) is mf.SampleReader and mandarin_enabled()
            else ()
        ),
        *(
            ("127.0.0.1:8084", "127.0.0.1:8085")
            if writer and writer.reader.transport is not None
            else ()
        ),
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
            "Content-Security-Policy": "default-src 'self'; media-src 'self' blob:; frame-ancestors 'none'; object-src 'none'; base-uri 'none'; form-action 'self'",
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
    a = getattr(app.state, "audio", None)
    if (
        a
        and a.preparation.unattended
        and a.preparation.plan.enabled
        and isinstance(source, DevelopmentReader)
    ):
        a.preparation.schedule(
            a.preparation.plan.model_copy(update={"enabled": False}), None, time.time()
        )
    with lock:
        sessions.clear()
        verified.clear()
        source.category_cache = None
        if writer:
            writer.identity_until = 0
        source.counters.invalidate()
        source.counters.mapping = None
    raise HTTPException(401, reason)


@api.get("/connection")
async def connection(request: Request):
    if not isinstance(source, DevelopmentReader):
        raise HTTPException(404)
    key = owner(request)
    verified.discard(key)
    info = await upstream(writer.identify if writer else source.identify)
    owner(request)
    if audio_allowed():
        if app.state.audio is None:
            bind_development(app)
        current_audio()
        info = {**info, **audio.capabilities()}
    if translation_enabled():
        info = {**info, "translation": True}
    if mandarin_enabled():
        info["mandarin"] = True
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
        page.historyAvailable = bool(writer) and await asyncio.to_thread(
            attach_history, page.items
        )
    elif not source.preview:
        page.historyAvailable = await asyncio.to_thread(attach_history, page.items)
    if audio_allowed():
        current_audio().remember(page.items)
    if translation_enabled():
        translator(request).remember(page.items)
        return readable(page)
    return page


@api.get("/entries/{entry_id}")
async def detail(request: Request, entry_id: int):
    if entry_id < 1:
        raise HTTPException(422)
    item = await protected(request, lambda: source.entry(entry_id))
    if isinstance(source, DevelopmentReader):
        item.historyAvailable = bool(writer) and await asyncio.to_thread(
            attach_history, [item]
        )
    elif not source.preview:
        item.historyAvailable = await asyncio.to_thread(attach_history, [item])
    if audio_allowed():
        current_audio().remember([item])
    if translation_enabled():
        translator(request).remember([item])
        translator(request).check_visible(entry_id)
    return item


def attach_history(items):
    try:
        if writer:
            history.attach(items, writer.policy.scope)
        else:
            history.attach(items)
        return True
    except (sqlite3.Error, OSError, ValueError):
        return False


@api.get("/counts")
async def counts(
    request: Request, category: int | None = Query(None, gt=0), refresh: bool = False
):
    return await protected(request, lambda: source.counts(category, refresh))


@api.get("/entries/{entry_id}/activity")
async def activity(request: Request, entry_id: int):
    if not writer:
        raise HTTPException(403, "Activity unavailable")
    writer.policy.require(entry_id)
    return {"saved": await protected(request, lambda: writer.saved(entry_id))}


@api.get("/entries/{entry_id}/state")
async def check(
    request: Request, entry_id: int, category: int | None = Query(None, gt=0)
):
    if writer:
        return await change(request, entry_id, category)
    if source.preview:
        raise HTTPException(403, "Sample operation unavailable")
    throttle(reads, 120)
    return await service.run(entry_id)


async def change(request, entry_id, category, field=None, value=None, expected=None):
    def authorize():
        if owner(request) not in verified:
            raise HTTPException(403, "Verify connection first")

    async def operation():
        try:
            return await writer.run(
                entry_id, authorize, field, value, expected, category
            )
        except OSError:
            raise HTTPException(
                409, "Check recovery record before continuing."
            ) from None

    return await protected(request, operation)


def require_edit():
    if not writable():
        raise HTTPException(403, "Read-only mode")
    throttle(writes, 60)


@api.put("/entries/{entry_id}/status", dependencies=[Depends(require_edit)])
async def status(
    request: Request,
    entry_id: int,
    data: service.Status,
    category: int | None = Query(None, gt=0),
):
    if writer:
        return await change(
            request, entry_id, category, "status", data.status, data.expected
        )
    return await service.run(entry_id, "status", data.status)


@api.put("/entries/{entry_id}/star", dependencies=[Depends(require_edit)])
async def star(
    request: Request,
    entry_id: int,
    data: service.Star,
    category: int | None = Query(None, gt=0),
):
    if writer:
        return await change(
            request, entry_id, category, "starred", data.starred, data.expected
        )
    return await service.run(entry_id, "starred", data.starred)


async def authorize_audio(request: Request):
    if isinstance(source, DevelopmentReader) and owner(request) not in verified:
        raise HTTPException(403, "Verify connection first")
    current_audio()


api.include_router(audio.routes(current_audio), dependencies=[Depends(authorize_audio)])
api.include_router(
    listening.routes(current_audio, entries, detail),
    dependencies=[Depends(authorize_audio)],
)
api.include_router(translation.routes(translator, translation_auth))
api.include_router(
    mandarin.routes(current_audio, translator, translation_auth, mandarin_enabled),
    dependencies=[Depends(authorize_audio)],
)
if (
    type(source) is mf.SampleReader
    and os.getenv("READER_SAMPLE_3F") == "true"
    and mandarin_enabled()
):
    from .voice_review import routes as review_routes

    api.include_router(review_routes(current_audio, root / ".tools" / "voice3f"))
app.include_router(api)
app.mount(
    "/",
    StaticFiles(
        directory=root
        / (
            ".tools/dist3f"
            if type(source) is mf.SampleReader
            and os.getenv("READER_SAMPLE_3F") == "true"
            else ".tools/dist3e"
            if type(source) is mf.SampleReader
            and os.getenv("READER_SAMPLE_3E") == "true"
            else ".tools/dist3d"
            if (
                type(source) is mf.SampleReader
                and mandarin_enabled()
                and os.getenv("READER_SAMPLE_BILINGUAL_BUILD") == "true"
            )
            else ".tools/dist3b"
            if type(source) is mf.SampleReader
            and os.getenv("READER_SAMPLE_TRANSLATION_BUILD") == "true"
            else "frontend/dist"
        ),
        html=True,
        check_dir=False,
    ),
)

if multi_live:
    from .live_accounts import application

    app = application(root)
