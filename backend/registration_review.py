"""Synthetic-only registration HTTP boundary. Never mounted on a site account."""

import os
from typing import Literal

from fastapi import HTTPException, Request, Response
from pydantic import BaseModel, Field, PositiveInt, StrictBool

from app.registration import Registration, address, message, source_ip
from app.starter import capture, snapshot
from app.subscriptions import export_opml, require
from registration_fixture import Mailbox, SignupFixture

COOKIE = "review3k_challenge"
PATH = "/api/registration"


class Email(BaseModel, extra="forbid"):
    email: str = Field(max_length=128)


class Verify(Email):
    code: str = Field(pattern=r"^[0-9]{6}$", repr=False)


class Complete(Email):
    password: str = Field(min_length=15, max_length=512, repr=False)
    starter: StrictBool


class Settings(BaseModel, extra="forbid"):
    enabled: StrictBool
    domains: list[str] = Field(max_length=20)


class Template(BaseModel, extra="forbid"):
    xml: str = Field(default="", max_length=524288)
    version: PositiveInt | None = None
    source: PositiveInt | None = None


def mount(app, api, root, registry, fixture, cookie):
    if not isinstance(fixture, SignupFixture):
        raise TypeError("Synthetic review only")

    def library(uid):
        cats, feeds = fixture.catalog(uid)
        return export_opml(capture(cats.values(), feeds.values()))["xml"]

    service = Registration(
        registry,
        root / "secrets" / "registration.v1",
        Mailbox(),
        fixture.token,
        lambda: library(1),
        enabled=os.environ.get("READER_REGISTRATION_ENABLED", "true").lower() == "true",
    )
    app.state.registration = service

    def bind(response, handle, ttl):
        response.set_cookie(
            COOKIE, handle, httponly=True, samesite="strict", path=PATH, max_age=ttl
        )

    def handle(request):
        return request.cookies.get(COOKIE, "")

    @app.get(PATH)
    async def policy():
        return service.policy()

    @app.post(PATH + "/send")
    async def send(data: Email, request: Request, response: Response):
        tag = service.send(data.email, source_ip(request.client.host))
        bind(response, tag, 600)
        return {"sent": True}

    @app.post(PATH + "/inbox")
    async def inbox(data: Email, request: Request):
        tag = handle(request)
        service.challenge(data.email, tag, False)
        mail = service.mail.messages.get(tag)
        require(mail, "No review message available.", 404)
        return {"body": mail.get_body("plain").get_content()}

    @app.post(PATH + "/verify")
    async def verify(data: Verify, request: Request, response: Response):
        tag = handle(request)
        grant = service.verify(data.email, tag, data.code)
        service.mail.messages.pop(tag, None)
        bind(response, grant, 900)
        return {"verified": True}

    @app.post(PATH + "/finish")
    async def finish(data: Complete, request: Request, response: Response):
        raw_session = request.cookies.get(cookie)
        if raw_session:
            try:
                registry.session(raw_session)
            except HTTPException as exc:
                if exc.status_code != 401:
                    raise
            else:
                raise HTTPException(409, "Sign out before registering.")
        raw = service.finish(data.email, handle(request), data.password, data.starter)
        response.delete_cookie(COOKIE, path=PATH)
        response.set_cookie(cookie, raw, httponly=True, samesite="strict")
        return {"ready": True}

    def admin(req):
        uid = req.state.user["uid"]
        registry.check(uid, None, True)
        return uid

    def status():
        service.clean()
        return service.policy() | {
            "version": service.version(),
            "versions": [
                r[0]
                for r in service.sql(
                    "select version from registration_templates order by version desc"
                )
            ],
            "activity": [
                dict(r)
                for r in service.sql(
                    "select * from registration_activity order by rowid desc limit 30"
                )
            ],
            "accounts": [
                dict(r)
                for r in service.sql(
                    "select * from registration_accounts order by rowid desc limit 50"
                )
            ],
            "sources": [
                {"id": i, "username": p["username"]}
                for i, p in fixture.people.items()
                if i != fixture.service
            ],
            "delivery": "Mock SMTP · offline"
            if not service.mail.down
            else "Mock SMTP · unavailable",
        }

    @api.get("/manage/registration")
    async def settings(request: Request):
        admin(request)
        return status()

    @api.post("/manage/registration/settings")
    async def configure(request: Request, data: Settings):
        uid = admin(request)
        service.configure(data.enabled, data.domains)
        service.audit(
            "Registration enabled" if data.enabled else "Registration disabled", uid
        )
        return status()

    @api.post("/manage/registration/test")
    async def test(request: Request, data: Email):
        uid = admin(request)
        email = address(data.email, service.policy()["domains"])
        try:
            service.mail.send("test", message(email))
        except OSError:
            raise HTTPException(503, "Mock delivery failed.") from None
        service.audit("Mock email delivered", uid)
        return status()

    @api.post("/manage/registration/template/{action}")
    async def template(
        request: Request, data: Template, action: Literal["preview", "publish"]
    ):
        uid = admin(request)
        require(sum(bool(v) for v in (data.xml, data.version, data.source)) == 1)
        if data.source:
            xml = library(data.source)
        elif data.version:
            xml = export_opml(service.library(data.version))["xml"]
        else:
            xml = data.xml
        result = snapshot(xml)
        if action == "publish":
            require(data.xml, "Preview the snapshot before publishing.")
            service.publish(xml)
            service.audit("Published starter library", uid)
            return status()
        return result | export_opml(result)
