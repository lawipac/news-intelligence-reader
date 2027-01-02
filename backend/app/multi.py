"""Account-bound routes for the isolated preview and explicitly configured live application."""

import asyncio
import json
import os
import time
from collections import deque
from contextlib import asynccontextmanager
from contextvars import ContextVar
from pathlib import Path
from typing import Literal

import httpx
from fastapi import APIRouter, Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, StrictBool, TypeAdapter, ValidationError

from . import (
    audio,
    entry_service,
    listening,
    maintenance,
    mandarin,
    studio_status,
    translation,
    voice_review,
)
from .account_timing import measure, metrics
from .accounts import Accounts, Login, digest
from .live_miniflux import IdentityError
from .meaning import readable
from .review_fixtures import Fixture
from .workspaces import Lane, Workspace

COOKIE = "reader3g"
HOST = "127.0.0.1:8093"
DIST = Path(__file__).resolve().parents[2] / ".tools" / "dist3g"
context = ContextVar("workspace")


class Rule(BaseModel, extra="forbid"):
    word: str = Field(min_length=1, max_length=32)
    sound: str = Field(min_length=1, max_length=60)
    enabled: StrictBool


rules = TypeAdapter(list[Rule])
ratings = TypeAdapter(dict[int, Literal["Good", "Needs work", "Unsure"]])


def valid_search(text):
    return (
        isinstance(text, str)
        and 0 < len(text) <= 120
        and text.isprintable()
        and text == text.strip()
        and any(c.isalnum() for c in text)
    )


def valid_preference(key, value):
    if len(value) > 20000:
        return False
    try:
        if key == "sample.3f.pronunciation":
            return len(rules.validate_json(value)) <= 60
        if key == "sample.3f.pronunciation.ratings":
            return all(
                0 <= i < len(voice_review.SAMPLES) for i in ratings.validate_json(value)
            )
        if key == "reader.searches":
            rows = json.loads(value)
            return (
                isinstance(rows, list)
                and len(rows) <= 20
                and all(
                    isinstance(row, dict)
                    and set(row) == {"query", "total"}
                    and valid_search(row["query"])
                    and type(row["total"]) is int
                    and 0 <= row["total"] <= 2**53 - 1
                    for row in rows
                )
                and len({row["query"].lower() for row in rows}) == len(rows)
            )
        if len(value) > 32:
            return False
        key = (
            key.replace("reader.translation.live", "reader.translation.sample")
            if key in {"reader.translation.live", "reader.translation.live.auto"}
            else key
        )
        if key in ("reader.rate", "reader.zhRate"):
            return float(value) in (0.75, 0.85, 0.9, 0.95, 1, 1.1, 1.25, 1.5, 1.75, 2)
        if key == "reader.barOpacity":
            return value.isascii() and value.isdigit() and 0 <= int(value) <= 100
        if key == "reader.languageGap":
            return value.isascii() and value.isdigit() and 0 <= int(value) <= 5000
        return value in {
            "reader.mode": {"en", "zh", "en-zh", "zh-en"},
            "reader.follow": {"smart", "always", "off"},
            "reader.strict": {"true", "false"},
            "reader.translation.sample": {"0", "1", "2"},
            "reader.translation.sample.auto": {"visible", "loaded", "manual"},
        }.get(key, set())
    except (ValueError, ValidationError):
        return False


def create(
    root,
    allow=None,
    clock=time.time,
    *,
    registry=None,
    management=False,
    scale=False,
    playback_review=False,
    registration_review=False,
    registration_test=False,
    registration_worker=None,
    public=None,
    assets=None,
):
    live = registry is not None
    if registration_review and (
        live or not management or public or playback_review or scale
    ):
        raise ValueError("Registration review requires dedicated mock accounts")
    if playback_review and (live or not management):
        raise ValueError("Playback review requires the synthetic management fixture")
    site = live and getattr(registry, "site", False)
    if registration_worker and not (site and public and public.startswith("https://")):
        raise ValueError("Registration requires a secure site")
    staged = live and getattr(registry, "staged", False)
    if management and live and not staged:
        raise ValueError("Mock only")
    if staged or site:
        management = True
    host = "127.0.0.1:8080" if live else HOST
    cookie = "reader316" if live else COOKIE
    dist = DIST.parent / "dist317" if live else DIST
    fixture = None
    if management:
        from .management import ManagedLibrary, ReviewAccounts, filtered, manage_routes
    if staged:
        host = "127.0.0.1:8095"
        cookie = "reader3h18"
        dist = DIST.parent / "dist3h18"
        allow = registry.allow
    elif site:
        dist = DIST.parent / "dist326accounts"
        allow = registry.allow
    elif management:
        from .management_fixture import ManagementFixture

        host = "127.0.0.1:8094"
        cookie = "review3h"
        dist = DIST.parent / "dist3h"
        root.mkdir(parents=True, exist_ok=True)
        marker = root / (".synthetic-3k" if registration_review else ".synthetic-3h")
        if not marker.exists() and any(root.iterdir()):
            raise RuntimeError("Dedicated review storage required")
        marker.touch()
        if playback_review:
            host = "127.0.0.1:8096"
            cookie = "review3h22"
            dist = DIST.parent / "dist322"
        if registration_review:
            from registration_fixture import SignupFixture

            host = "127.0.0.1:18109" if registration_test else "127.0.0.1:8109"
            cookie = "review3k"
            dist = DIST.parent / ("dist3k-test" if registration_test else "dist3k")
            fixture = SignupFixture(root)
        else:
            fixture = ManagementFixture(root, scale)
        registry = ReviewAccounts(root, fixture, clock, scale)
        allow = registry.allow
    elif live:
        allow = registry.allow
    else:
        root.mkdir(parents=True, exist_ok=True)
        marker = root / ".synthetic-3g"
        if not marker.exists() and any(root.iterdir()):
            raise RuntimeError("Use an empty synthetic directory")
        marker.touch()
        fixture = Fixture(root)
        registry = Accounts(root, fixture.transport, allow, clock)
    if public:
        if not site or not assets:
            raise RuntimeError("Production requires site accounts and compiled assets")
        host = public.removeprefix("https://")
        cookie = "__Host-reader"
        dist = assets
    db = registry.db
    lane = Lane()
    spaces = {}
    attempts = deque()
    storage = {}

    def workspace(row):
        uid = row["uid"]
        if uid not in spaces:
            spaces[uid] = Workspace(root, registry, fixture, row, lane)
            if management and not live:
                w = spaces[uid]
                w.source = ManagedLibrary(registry, fixture, uid)
                w.audio.preparation.source = w.source
        return spaces[uid]

    @asynccontextmanager
    async def lifecycle(app):
        async def expire_registration():
            while True:
                await asyncio.sleep(60)
                if registration_worker:
                    if not registration_worker.pending:
                        await registration_worker.run(registration_worker.service.clean)
                else:
                    app.state.registration.clean()

        for row in db.execute("SELECT * FROM accounts WHERE ciphertext IS NOT NULL"):
            if allow is None or row["uid"] in allow:
                workspace(row)
        cleanup = (
            asyncio.create_task(expire_registration())
            if registration_review or registration_worker else None
        )
        try:
            yield
        finally:
            if cleanup:
                cleanup.cancel()
                await asyncio.gather(cleanup, return_exceptions=True)
            if registration_worker:
                await asyncio.to_thread(registration_worker.close)
            for w in spaces.values():
                await w.close()
            registry.close()
            if fixture:
                fixture.db.close()

    app = FastAPI(lifespan=lifecycle, docs_url=None, redoc_url=None, openapi_url=None)
    app.state.registry = registry
    app.state.fixture = fixture
    app.state.spaces = spaces
    active = 0

    @app.middleware("http")
    async def barrier(req, call_next):
        nonlocal active
        if req.url.path in ("/api/health", "/api/ready", "/api/deployment/idle"):
            return await call_next(req)
        if public and maintenance.draining():
            return JSONResponse(
                {"detail": "Reader update in progress"},
                503,
                headers={"Retry-After": "15"},
            )
        active += 1
        try:
            return await call_next(req)
        finally:
            active -= 1

    async def lookup(raw, fresh=False):
        if not live:
            return registry.session(raw, fresh)
        record = db.execute(
            "SELECT uid FROM sessions WHERE hash=? AND expires>?",
            (digest(raw), clock()),
        ).fetchone()
        if not record:
            raise HTTPException(401, "Sign in required")
        return await registry.locked(record["uid"], registry.session, raw, fresh)

    @app.exception_handler(httpx.HTTPError)
    @app.exception_handler(IdentityError)
    @app.exception_handler(TimeoutError)
    async def failed(req, exc):
        if isinstance(exc, httpx.HTTPStatusError) and exc.response.status_code in (
            401,
            403,
            404,
            429,
        ):
            return JSONResponse(
                {
                    "detail": "Sign in required"
                    if exc.response.status_code == 401
                    else "Resource unavailable"
                },
                exc.response.status_code,
            )
        return JSONResponse(
            {"detail": "Miniflux unavailable or identity mismatch"}, 502
        )

    @app.exception_handler(RequestValidationError)
    async def invalid(req, exc):
        return JSONResponse({"detail": "Invalid request"}, 422)

    @app.middleware("http")
    async def guard(req, call_next):
        if (
            req.headers.get("host") != host
            or req.method != "GET"
            and (
                req.headers.get("origin") != (public or "http://" + host)
                or req.headers.get("x-reader") != "1"
            )
        ):
            return Response(status_code=403)
        if (
            management
            and req.method == "POST"
            and req.url.path.startswith(("/api/manage/", "/api/registration/"))
        ):
            size = req.headers.get("content-length", "")
            if not size.isdecimal() or len(size) > 8 or int(size) > 1048576:
                return JSONResponse(
                    {"detail": "Management request too large or missing size."}, 413
                )
            if req.url.path.startswith("/api/registration/") and int(size) > 4096:
                return JSONResponse({"detail": "Registration request too large."}, 413)
        if req.url.path in {
            "/api/auth/login",
            "/api/admin/users",
            "/api/connection",
            "/api/auth/session",
        }:
            values = []
            marker = metrics.set(values)
            try:
                with measure("total"):
                    res = await call_next(req)
                if res.status_code == 200:
                    res.headers["Server-Timing"] = ", ".join(values)
            finally:
                metrics.reset(marker)
        else:
            res = await call_next(req)
        res.headers.update(
            {
                "Cache-Control": "no-store",
                "Referrer-Policy": "no-referrer",
                "X-Content-Type-Options": "nosniff",
                "Content-Security-Policy": "default-src 'self'; media-src 'self' blob:; frame-ancestors 'none'; object-src 'none'; base-uri 'none'; form-action 'self'",
            }
        )
        return res

    @app.get("/admin")
    async def administration(request: Request):
        try:
            session = await lookup(request.cookies.get(cookie, ""), fresh=True)
        except HTTPException as exc:
            if exc.status_code == 401:
                return RedirectResponse("/")
            raise
        if not session["admin"]:
            raise HTTPException(403, "Administrator required")
        return FileResponse(dist / "index.html")

    @app.get("/api/health")
    async def health():
        if registration_review:
            return {"synthetic": True, "version": "3K.16"}
        return {
            "synthetic": not live,
            "version": "3K.16" if site else "3H.22" if management else "3G.17",
        }

    @app.get("/api/deployment/idle")
    async def idle(request: Request):
        if (
            not public
            or not maintenance.directory()
            or not request.client
            or request.client.host != "127.0.0.1"
        ):
            raise HTTPException(404)
        return {"idle": not active and not (registration_worker and registration_worker.pending)
                and not maintenance.busy(spaces, lane, clock())}

    @app.get("/api/ready")
    async def ready():
        if not (dist / "index.html").is_file():
            raise HTTPException(503, "Assets unavailable")
        maintenance.storage(root, db)
        return {"ready": True}

    def profile(s):
        return dict(
            authenticated=True,
            source="live" if live else "sample",
            writeMode="interactive" if live else "",
            editable=True,
            translation=True,
            mandarin=True,
            username=s["username"],
            admin=bool(s["admin"]),
            device=s["device"],
            workspace=s["workspace"],
            preferences=json.loads(s["settings"]),
            remaining=int(s["expires"] - clock()),
            **audio.capabilities(),
        )

    @app.post("/api/auth/login")
    async def login(data: Login, request: Request, response: Response):
        if (
            registration_review
            and data.username.strip().lower() == "reader-provisioner"
        ):
            raise HTTPException(401, "Sign in required")
        now = clock()
        while attempts and attempts[0][0] <= now - 60:
            attempts.popleft()
        name = digest(data.username.casefold())
        ip = request.client.host if request.client else "local"
        if (
            len(attempts) >= 120
            or sum(a == ip for _, a, b in attempts) >= 60
            or sum(b == name for _, a, b in attempts) >= 8
        ):
            raise HTTPException(429, "Wait a minute before signing in")
        attempts.append((now, ip, name))
        raw, ttl = await registry.authenticate(data) if live else registry.login(data)
        if live:
            row = registry.session(raw)
            old = spaces.get(row["uid"])
            if old and not old.source.current():
                async with registry.locks[row["uid"]]:
                    if spaces.get(row["uid"]) is old:
                        await old.close()
                        spaces.pop(row["uid"])
            workspace(row)
        db.execute(
            "DELETE FROM sessions WHERE hash=?",
            (digest(request.cookies.get(cookie, "")),),
        )
        response.set_cookie(
            cookie,
            raw,
            httponly=True,
            secure=bool(public),
            samesite="strict",
            max_age=ttl if data.remember else None,
        )
        return profile(registry.session(raw))

    async def require(request: Request):
        path = request.url.path
        verify_now = path == "/api/services" or (
            path == "/api/connection" and request.query_params.get("refresh") == "true"
        )
        s = await lookup(request.cookies.get(cookie, ""), fresh=verify_now)
        media = (
            request.method == "GET"
            and path.startswith("/api/audio/")
            and request.query_params.get("device") == s["device"]
        )
        bootstrap = (
            path == "/api/auth/session" and "x-reader-device" not in request.headers
        )
        if not (
            media or bootstrap or request.headers.get("x-reader-device") == s["device"]
        ):
            raise HTTPException(401, "Sign in required")
        w = workspace(s)
        request.state.session_hash = s["hash"]
        request.state.user = s
        if (
            path == "/api/listening/session"
            and request.method == "PUT"
            and w.until > clock()
            and w.holder != s["device"]
        ):
            raise HTTPException(409, "Playback has moved to another device")
        token = context.set(w)
        try:
            yield
        finally:
            context.reset(token)

    api = APIRouter(prefix="/api", dependencies=[Depends(require)])
    if registration_review:
        from registration_review import mount

        mount(app, api, root, registry, fixture, cookie)
    elif registration_worker:
        from .site_registration import mount

        mount(app, api, registration_worker, registry, cookie)

    @api.get("/services")
    async def services(request: Request):
        if not request.state.user["admin"]:
            raise HTTPException(403)
        w = context.get()
        states = await asyncio.gather(
            *(
                studio_status.probe(name, w.audio, w.translation)
                for name in ("English", "Translation", "Mandarin")
            )
        )
        return {
            "providers": states,
            "deployment": maintenance.status(),
            "revision": os.getenv("READER_REVISION", "development"),
        }

    @api.get("/auth/session")
    async def session(request: Request):
        result = profile(request.state.user)
        if registration_review or registration_worker:
            service = registration_worker.service if registration_worker else app.state.registration
            welcome = service.welcome(request.state.session_hash)
            if welcome:
                result["starterRefresh"] = welcome
        return result

    @api.post("/auth/logout")
    async def logout(request: Request, response: Response, all_devices: bool = False):
        s = request.state.user
        if all_devices:
            db.execute("DELETE FROM sessions WHERE uid=?", (s["uid"],))
        else:
            db.execute("DELETE FROM sessions WHERE hash=?", (s["hash"],))
        w = context.get()
        if all_devices or w.holder == s["device"]:
            w.until = 0
        response.delete_cookie(cookie, secure=bool(public))
        return {}

    @api.get("/devices")
    async def devices(request: Request):
        return [
            dict(r)
            for r in db.execute(
                "SELECT device,started,expires FROM sessions WHERE uid=? AND expires>? ORDER BY started DESC",
                (request.state.user["uid"], clock()),
            )
        ]

    @api.delete("/devices/{device}")
    async def disconnect(device: str, request: Request):
        db.execute(
            "DELETE FROM sessions WHERE uid=? AND device=?",
            (request.state.user["uid"], device),
        )
        return {}

    @api.post("/listening/lease/{action}")
    async def lease(action: Literal["start", "keep", "release"], request: Request):
        w = context.get()
        device = request.state.user["device"]
        if action != "start" and w.holder != device:
            return {"active": False}
        w.holder = device
        w.until = clock() + (0 if action == "release" else 20)
        if action == "release":
            w.grace = clock() + 60
        return {"active": action != "release"}

    @api.put("/preferences")
    async def save(settings: dict[str, str]):
        if any(not valid_preference(k, v) for k, v in settings.items()):
            raise HTTPException(422, "Invalid settings")
        db.execute(
            "UPDATE accounts SET settings=? WHERE uid=?",
            (
                json.dumps(
                    json.loads(registry.row(context.get().uid)["settings"]) | settings
                ),
                context.get().uid,
            ),
        )
        return {}

    @api.get("/admin/users")
    async def admin(refresh: bool = False):
        uid = context.get().uid
        users = (
            await registry.locked(uid, registry.directory, uid, refresh)
            if live
            else registry.directory(uid)
        )
        if refresh or uid not in storage or clock() >= storage[uid][0]:
            storage[uid] = (
                clock() + 15,
                sum(w.audio.cache.stats()["bytes"] for w in spaces.values()),
            )
        return {
            "users": users,
            "waiting": len(lane.waiting),
            "busy": lane.busy,
            "bytes": storage[uid][1],
        }

    @api.get("/connection")
    async def connection(request: Request, refresh: bool = False):
        w = context.get()
        if not live:
            raise HTTPException(404)
        return {**profile(request.state.user), **await w.source.connection(refresh)}

    @api.get("/entries/{entry_id}/activity")
    async def activity(entry_id: int):
        writer = context.get().writer
        if not writer:
            raise HTTPException(404)
        writer.policy.require(entry_id)
        return {"saved": await writer.saved(entry_id)}

    @api.get("/categories")
    async def categories(refresh: bool = False):
        return await context.get().source.categories(refresh)

    @api.get("/counts")
    async def counts(category: int | None = Query(None, gt=0), refresh: bool = False):
        return await context.get().source.counts(category, refresh)

    @api.get("/entries")
    async def entries(
        request: Request,
        view: Literal["all", "unread", "starred"] = "unread",
        category: int | None = Query(None, gt=0),
        limit: int = Query(30, ge=1, le=100),
        offset: int = Query(0, ge=0, le=1000000),
    ):
        w = context.get()
        search = request.query_params.get("search")
        feed = request.query_params.get("feed")
        if search is not None and (
            not valid_search(search) or feed or category or view != "all"
        ):
            raise HTTPException(422, "Invalid history search")
        if feed and management:
            if (
                not feed.isascii()
                or not feed.isdigit()
                or len(feed) > 12
                or not int(feed)
            ):
                raise HTTPException(422, "Invalid feed")
            page = await filtered(w.source, view, category, limit, offset, int(feed))
        else:
            page = await w.source.entries(view, category, limit, offset, search=search)
        w.remember(page.items)
        return readable(page)

    @api.get("/entries/{entry_id}")
    async def detail(request: Request, entry_id: int):
        w = context.get()
        item = await w.source.entry(entry_id)
        w.remember([item])
        w.translation.check_visible(entry_id)
        return item

    @api.get("/entries/{entry_id}/state")
    async def state(
        request: Request, entry_id: int, category: int | None = Query(None, gt=0)
    ):
        return await context.get().change(
            entry_id, key=request.state.session_hash, category=category
        )

    @api.put("/entries/{entry_id}/star")
    async def star(
        request: Request,
        entry_id: int,
        data: entry_service.Star,
        category: int | None = Query(None, gt=0),
    ):
        return await context.get().change(
            entry_id, "starred", data, key=request.state.session_hash, category=category
        )

    @api.put("/entries/{entry_id}/status")
    async def status(
        request: Request,
        entry_id: int,
        data: entry_service.Status,
        category: int | None = Query(None, gt=0),
    ):
        return await context.get().change(
            entry_id, "status", data, key=request.state.session_hash, category=category
        )

    def current():
        return context.get().audio

    def translator(req):
        return context.get().translation

    def auth(req, svc):
        w = context.get()
        return lambda: w.translation is svc and w.authorized(req.state.session_hash)

    async def preview_only():
        if live:
            raise HTTPException(404)

    @api.get("/voice-review/{index}", dependencies=[Depends(preview_only)])
    async def mock_original(index: int):
        return await mock_preview(index, voice_review.Draft())

    @api.post("/voice-review/{index}", dependencies=[Depends(preview_only)])
    async def mock_preview(index: int, draft: voice_review.Draft):
        if not 0 <= index < len(voice_review.SAMPLES):
            raise HTTPException(404)
        a = current()
        async with a.worker.slot({"priority": 1}):
            _, _, wav = await a.zh.render(
                {
                    "provider": "ko",
                    "voice": "zm_yunyang",
                    "input": draft.apply(voice_review.SAMPLES[index]["text"]),
                }
            )
        return Response(wav, media_type="audio/wav")

    @api.get("/voice-review", dependencies=[Depends(preview_only)])
    async def samples():
        return voice_review.SAMPLES

    api.include_router(audio.routes(current))
    api.include_router(listening.routes(current, entries, detail))
    api.include_router(translation.routes(translator, auth))
    api.include_router(mandarin.routes(current, translator, auth, lambda: True))
    if management:
        api.include_router(manage_routes(registry, spaces, context))
    app.include_router(api)
    app.mount("/", StaticFiles(directory=dist, html=True, check_dir=False))
    return app
