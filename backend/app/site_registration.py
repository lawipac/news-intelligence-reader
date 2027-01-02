"""Explicit single-recipient or exact-domain onboarding. No network on startup."""

import asyncio
import hashlib
import ipaddress
import os
import smtplib
import sqlite3
import stat
from concurrent.futures import ThreadPoolExecutor

import httpx
from fastapi import HTTPException, Request, Response
from pydantic import BaseModel, Field, StrictBool

from . import deployment
from .accounts import Accounts, digest, identity
from .registration import Registration, address, source_ip
from .registration_mail import Submission
from .site_accounts import SiteAccess
from .starter import snapshot
from .subscriptions import require

PATH = "/api/registration"
COOKIE = "__Host-reader-verification"
SENDER = "mailer@lawipac.com"


def secret(path):
    info = path.lstat()
    if (
        not stat.S_ISREG(info.st_mode)
        or info.st_nlink != 1
        or info.st_size > 4096
        or (
            os.name == "posix" and (info.st_uid != os.geteuid() or info.st_mode & 0o077)
        )
    ):
        raise ValueError("Unsafe registration secret")
    data = path.read_bytes()
    if not data:
        raise ValueError("Empty registration secret")
    return data


def strip_cookies(request):
    request.headers.pop("cookie", None)


class BoundedClient(httpx.Client):
    def request(self, method, url, **kwargs):
        with self.stream(method, url, **kwargs) as response:
            body = bytearray()
            for chunk in response.iter_bytes(chunk_size=65536):
                body.extend(chunk)
                require(len(body) <= 4000000, "Upstream response too large", 502)
            return httpx.Response(response.status_code, content=bytes(body))


class SignupAccounts(Accounts):
    """Own connection and transaction boundary, same session store and vault."""

    def __init__(self, site, root, transport):
        self.clock = site.clock
        self.instance = site.instance
        self.vault = site.vault
        self.client = BoundedClient(
            base_url=deployment.INTERNAL,
            transport=transport,
            timeout=httpx.Timeout(8, connect=4),
            trust_env=False,
            follow_redirects=False,
            event_hooks={"request": [strip_cookies]},
        )
        self.db = sqlite3.connect(
            root / "accounts.sqlite", isolation_level=None, check_same_thread=False
        )
        self.db.row_factory = sqlite3.Row
        self.allow = SiteAccess(self.db)

    def admission(self, uid, enabled):
        # Never lift an existing suspension, even if an administrator races signup.
        self.db.execute(
            "INSERT INTO reader_admission VALUES(?,?,?)", (uid, enabled, self.clock())
        )


class SiteRegistration(Registration):
    def __init__(self, registry, keys, initial, recipient, mail, provisioner_id):
        self.recipient = address(recipient, ["lawipac.com"]) if recipient is not None else None
        self.provisioner_id = provisioner_id
        token = secret(keys / "provisioner.key").decode("ascii").strip()
        if (
            len(token) < 32
            or not token.isalnum()
            or len(secret(keys / "registration.v1")) != 32
        ):
            raise ValueError("Invalid registration credentials")
        approved = snapshot(initial)
        # Seed only on first run. A subsequent administrator closure survives restarts.
        super().__init__(
            registry,
            keys / "registration.v1",
            mail,
            token,
            lambda: initial,
            enabled=self.recipient is None,
        )
        if self.library(self.version()) != approved:
            raise ValueError("Published template differs from approved starter")
        self.master = True

    def policy(self):
        policy = super().policy()
        require(policy["domains"] == ["lawipac.com"], "Registration unavailable", 503)
        return policy | {"trial": self.recipient is not None}

    def check(self, email):
        normalized = address(super().check(email), ["lawipac.com"])
        require(
            self.recipient is None or normalized == self.recipient,
            "This address is outside the registration trial.",
            403,
        )
        return normalized

    def lookup(self, email):
        require(email == self.check(email), "Invalid registration target", 403)
        actor = identity(self.reg.call("me", token=self.token))
        require(
            actor
            == {
                "id": self.provisioner_id,
                "username": "reader-provisioner",
                "is_admin": True,
            },
            "Provisioning identity unavailable",
            503,
        )
        try:
            user = identity(self.reg.call("users/" + email, token=self.token))
        except HTTPException as exc:
            if exc.status_code == 404:
                return None
            raise
        require(user["username"] == email, "Account mismatch", 409)
        return user

    def service(self, path, body=None):
        require(
            path == "users"
            and body
            and set(body) == {"username", "password", "is_admin"}
            and body["username"] == self.check(body["username"])
            and body["is_admin"] is False,
            "Operation disabled",
            403,
        )
        return self.reg.call("users", token=self.token, body=body)


class Email(BaseModel, extra="forbid"):
    email: str = Field(max_length=128)


class Code(Email):
    code: str = Field(pattern=r"^[0-9]{6}$", repr=False)


class Complete(Email):
    password: str = Field(min_length=15, max_length=72, repr=False)
    starter: StrictBool


class Switch(BaseModel, extra="forbid"):
    enabled: StrictBool
    current: str = Field(min_length=1, max_length=512, repr=False)


class Worker:
    def __init__(self, service, peers):
        self.service = service
        self.peers = peers
        self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="registration")
        self.pending = 0

    async def run(self, fn, *args):
        require(self.pending < 8, "Registration busy. Try again later.", 429)
        self.pending += 1
        future = asyncio.get_running_loop().run_in_executor(self.pool, fn, *args)

        def done(task):
            self.pending -= 1
            if not task.cancelled():
                task.exception()

        future.add_done_callback(done)
        try:
            return await asyncio.shield(future)
        except HTTPException as exc:
            if exc.status_code in (401, 404, 502, 503):
                raise HTTPException(
                    503, "Setup unavailable. Retry with the same details."
                ) from None
            raise
        except (
            sqlite3.Error,
            OSError,
            httpx.HTTPError,
            KeyError,
            TypeError,
            ValueError,
        ):
            raise HTTPException(503, "Registration unavailable.") from None

    def close(self):
        self.pool.shutdown(wait=True)
        self.service.reg.close()


def configured(site, root, keys, *, transport=None):
    if os.getenv("READER_REGISTRATION_ENABLED", "false") != "true":
        return None
    if not deployment.enabled() or deployment.upstream() != deployment.INTERNAL:
        raise ValueError("Registration requires the internal Miniflux endpoint")
    recipient = os.getenv("READER_REGISTRATION_TRIAL_EMAIL")
    domain = os.getenv("READER_REGISTRATION_DOMAIN")
    if (recipient is None and domain != "lawipac.com") or (
        recipient is not None and domain is not None
    ):
        raise ValueError("Select exactly one approved registration scope")
    peers = {
        str(ipaddress.ip_address(p.strip()))
        for p in os.environ["READER_REGISTRATION_PROXIES"].split(",")
    }
    uid = int(os.environ["READER_PROVISIONER_ID"])
    if uid <= 0:
        raise ValueError("Invalid service identity")
    template = root / "starter-v1.opml"
    if template.is_symlink() or template.stat().st_size > 524288:
        raise ValueError("Invalid starter file")
    data = template.read_bytes()
    if hashlib.sha256(data).hexdigest() != os.environ["READER_STARTER_SHA256"]:
        raise ValueError("Unapproved starter file")
    mail = Submission(
        "mail.lawipac.com",
        587,
        SENDER,
        secret(keys / "smtp.password").decode().rstrip("\r\n"),
        plain_factory=smtplib.SMTP,
        tls_factory=smtplib.SMTP_SSL,
    )
    accounts = SignupAccounts(site, root, transport)
    try:
        return Worker(
            SiteRegistration(accounts, keys, data.decode("utf-8-sig"), recipient, mail, uid), peers
        )
    except Exception:
        accounts.close()
        raise


def mount(app, api, worker, site, cookie):
    service = worker.service

    def bind(response, value, ttl):
        response.set_cookie(
            COOKIE,
            value,
            secure=True,
            httponly=True,
            samesite="strict",
            path="/",
            max_age=ttl,
        )

    @app.get(PATH)
    async def policy():
        return await worker.run(service.policy)

    @app.post(PATH + "/send")
    async def send(data: Email, request: Request, response: Response):
        peer = request.client.host if request.client else ""
        forwarded = request.headers.getlist("x-forwarded-for")
        require(
            peer in worker.peers and len(forwarded) == 1,
            "Unverified registration source",
            403,
        )
        ip = source_ip(peer, forwarded[0], worker.peers)
        bind(response, await worker.run(service.send, data.email, ip), 600)
        return {"sent": True}

    @app.post(PATH + "/verify")
    async def verify(data: Code, request: Request, response: Response):
        grant = await worker.run(
            service.verify, data.email, request.cookies.get(COOKIE, ""), data.code
        )
        bind(response, grant, 900)
        return {"verified": True}

    @app.post(PATH + "/finish")
    async def finish(data: Complete, request: Request, response: Response):
        if cookie in request.cookies:
            require(
                not site.db.execute(
                    "SELECT 1 FROM sessions WHERE hash=? AND expires>?",
                    (digest(request.cookies[cookie]), site.clock()),
                ).fetchone(),
                "Sign out before registering.",
                409,
            )
        raw = await worker.run(
            service.finish,
            data.email,
            request.cookies.get(COOKIE, ""),
            data.password,
            data.starter,
        )
        response.delete_cookie(
            COOKIE, path="/", secure=True, httponly=True, samesite="strict"
        )
        response.set_cookie(
            cookie, raw, secure=True, httponly=True, samesite="strict", path="/"
        )
        return {"ready": True}

    @api.post("/manage/registration/trial")
    async def switch(data: Switch, request: Request):
        actor = request.state.user["uid"]
        await site.locked(actor, site.check, actor, data.current, True)

        def update():
            service.configure(data.enabled, ["lawipac.com"])
            service.audit("Registration opened" if data.enabled else "Registration closed", actor)
            return service.policy()

        return await worker.run(update)
