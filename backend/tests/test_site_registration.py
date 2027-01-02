"""Exercise the actual container registration boundary using only local doubles."""

import hashlib
import json
import re
import sqlite3
from contextlib import AsyncExitStack
from unittest.mock import MagicMock

import httpx
import pytest

from app import site_registration as trial
from app.multi import create
from app.review_fixtures import mock_voice
from app.site_accounts import SiteAccounts
from registration_fixture import SignupFixture

HOST = "https://signup.example.invalid"
EMAIL = "trial@lawipac.com"
PASSWORD = "synthetic password for testing"
PATH = "/api/registration/"
SWITCH = "/api/manage/registration/trial"
XML = b'<opml><body><outline text="Local"><outline text="Paper" xmlUrl="https://demo.example.invalid/feed"/></outline><outline text="Business"><outline text="Markets" xmlUrl="https://www.ft.com/news-feed?format=rss"/></outline></body></opml>'
pytestmark = pytest.mark.anyio


@pytest.fixture
async def box(tmp_path, monkeypatch, request):
    keys = tmp_path / "keys"
    root = tmp_path / "multi"
    fixture = SignupFixture(tmp_path)
    fixture.db.close()
    fixture.db = sqlite3.connect(
        tmp_path / "synthetic.sqlite", isolation_level=None, check_same_thread=False
    )
    fixture.db.row_factory = sqlite3.Row
    mail = MagicMock()
    smtp = mail.return_value.__enter__.return_value
    smtp.send_message.return_value = {}
    monkeypatch.setattr(trial.smtplib, "SMTP", mail)
    monkeypatch.setattr(
        trial.smtplib, "SMTP_SSL", MagicMock(side_effect=AssertionError)
    )
    env = {
        "READER_PROFILE": "container",
        "MINIFLUX_URL": "http://miniflux:8080",
        "READER_PUBLIC_URL": HOST,
        "READER_DATA_DIR": str(tmp_path),
        "READER_SECRET_DIR": str(keys),
        "READER_REGISTRATION_ENABLED": "true",
        "READER_REGISTRATION_TRIAL_EMAIL": EMAIL,
        "READER_REGISTRATION_PROXIES": "192.0.2.1,192.0.2.2",
        "READER_PROVISIONER_ID": str(fixture.service),
        "READER_STARTER_SHA256": hashlib.sha256(XML).hexdigest(),
    }
    monkeypatch.delenv("READER_REGISTRATION_DOMAIN", raising=False)
    if getattr(request, "param", None) == "domain":
        del env["READER_REGISTRATION_TRIAL_EMAIL"]
        monkeypatch.delenv("READER_REGISTRATION_TRIAL_EMAIL", raising=False)
        env["READER_REGISTRATION_DOMAIN"] = "lawipac.com"
    for name, port in (("KOKORO", 8880), ("TRANSLATION", 8881), ("MANDARIN", 8882)):
        env[f"READER_{name}_BASE_URL"] = f"http://192.168.20.10:{port}"
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    requests = []

    def handler(req):
        assert req.url.host == "miniflux" and "cookie" not in req.headers
        path = req.url.path
        privileged = req.headers.get("x-auth-token") == fixture.token
        requests.append((req.method, path, privileged))
        if path == "/v1/feeds/refresh":
            assert req.method == "PUT" and not privileged
            assert req.headers["x-auth-token"] == fixture.db.execute(
                "select token from keys join people on people.id=keys.user_id "
                "where username=? and description='reader-app'", (EMAIL,)
            ).fetchone()[0]
            if fixture.interrupt == "refresh":
                raise httpx.ReadTimeout("Unknown refresh outcome")
            if fixture.interrupt == "refused":
                return httpx.Response(503)
        if privileged:
            assert path in ("/v1/me", "/v1/users/" + EMAIL, "/v1/users")
            if path == "/v1/users/" + EMAIL:
                found = next(
                    (p for p in fixture.people.values() if p["username"] == EMAIL), None
                )
                return (
                    httpx.Response(200, json=found)
                    if found
                    else httpx.Response(404, json={})
                )
            if path == "/v1/users":
                assert req.method == "POST"
                assert json.loads(req.content) == {
                    "username": EMAIL,
                    "password": PASSWORD,
                    "is_admin": False,
                }
        req.url = req.url.copy_with(host="mock.invalid")
        return fixture.handle(req)

    t = httpx.MockTransport(handler)
    site = SiteAccounts(root, keys, t)
    site.media_transport = httpx.MockTransport(mock_voice)
    site.test_transport = t
    for name, value in [
        ("provisioner.key", fixture.token.encode()),
        ("smtp.password", b"test-pass"),
        ("registration.v1", b"z" * 32),
    ]:
        path = keys / name
        path.write_bytes(value)
        path.chmod(0o600)
    (root / "starter-v1.opml").write_bytes(XML)
    worker = trial.configured(site, root, keys, transport=t)
    app = create(
        root, registry=site, public=HOST, assets=tmp_path, registration_worker=worker
    )
    async with AsyncExitStack() as stack:
        stack.callback(fixture.db.close)
        await stack.enter_async_context(app.router.lifespan_context(app))

        async def client(name=None, peer="192.0.2.1"):
            c = await stack.enter_async_context(
                httpx.AsyncClient(
                    transport=httpx.ASGITransport(app=app, client=(peer, 3000)),
                    base_url=HOST,
                    headers={
                        "origin": HOST,
                        "x-reader": "1",
                        "x-forwarded-for": "2001:db8::3",
                    },
                )
            )
            if name:
                result = await c.post(
                    "/api/auth/login",
                    json={"username": name, "password": "reader-demo"},
                )
                assert result.status_code == 200
                c.headers["x-reader-device"] = result.json()["device"]
            return c

        yield fixture, worker, client, smtp, requests, site, root, keys, t


@pytest.mark.parametrize("flag", ["false", "true"])
async def test_container_without_registration_secrets(box, tmp_path, monkeypatch, flag):
    from app import deployment, site_accounts

    *_, transport = box
    data = tmp_path / "fresh"
    keys = data / "keys"
    dist = data / "frontend/dist"
    keys.mkdir(parents=True)
    dist.mkdir(parents=True)
    (dist / "index.html").write_text("Reader")
    monkeypatch.setattr(deployment, "__file__", str(data / "backend/app/deployment.py"))
    monkeypatch.setenv("READER_MULTI_ACCOUNTS", "all")
    monkeypatch.setenv("MINIFLUX_INSTANCE_ID", HOST)
    monkeypatch.setenv("READER_DATA_DIR", str(data))
    monkeypatch.setenv("READER_SECRET_DIR", str(keys))
    monkeypatch.setenv("READER_REGISTRATION_ENABLED", flag)
    for provider in ("TRANSLATION", "MANDARIN"):
        monkeypatch.setenv(f"READER_{provider}_KEY_FILE", "")
    monkeypatch.setattr(
        site_accounts,
        "SiteAccounts",
        lambda root, secrets: SiteAccounts(root, secrets, transport),
    )
    app = deployment.create()
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url=HOST,
            headers={"origin": HOST, "x-reader": "1"},
        ) as client,
    ):
        assert (await client.get(PATH.rstrip("/"))).status_code == 404
        assert not (keys / "registration.v1").exists()
        login = await client.post(
            "/api/auth/login", json={"username": "alice", "password": "reader-demo"}
        )
        assert login.status_code == 200


async def open_trial(client):
    admin = await client("alice")
    result = await admin.post(SWITCH, json={"current": "reader-demo", "enabled": True})
    assert result.status_code == 200 and result.json()["enabled"]
    return admin


async def grant(c, smtp):
    result = await c.post(PATH + "send", json={"email": EMAIL})
    assert result.status_code == 200
    assert all(
        v in result.headers["set-cookie"]
        for v in ["Secure", "HttpOnly", "SameSite=strict", "__Host-"]
    )
    msg = smtp.send_message.call_args.args[0]
    assert msg["To"] == EMAIL and "mailer@lawipac.com" in msg["From"]
    code = re.search(r"\b\d{6}\b", msg.get_body("plain").get_content())[0]
    assert code not in result.text
    result = await c.post(PATH + "verify", json={"email": EMAIL, "code": code})
    assert result.status_code == 200
    return c.cookies[trial.COOKIE]


async def finish(c, **kwargs):
    return await c.post(
        PATH + "finish",
        json={"email": EMAIL, "password": PASSWORD, "starter": True, **kwargs},
    )


@pytest.mark.parametrize("box", ["domain"], indirect=True)
async def test_exact_domain_onboarding(box, monkeypatch):
    _, worker, client, smtp, requests, site, root, keys, transport = box
    c = await client()
    assert (await c.get(PATH.rstrip("/"))).json() == {
        "enabled": True, "domains": ["lawipac.com"], "trial": False
    }
    for suffix in ["gmail.com", "hotmail.com", "sub.lawipac.com", "lawipac.com.example"]:
        response = await c.post(PATH + "send", json={"email": "test@" + suffix})
        assert response.status_code == 403 and "Email domain not allowed" in response.text
    assert not requests
    smtp.send_message.assert_not_called()
    assert worker.service.check("Other@LAWIPAC.COM") == "other@lawipac.com"
    await grant(c, smtp)
    assert (await finish(c)).status_code == 200
    assert not (await c.get("/api/auth/session")).json()["admin"]
    admin = await client("alice")
    closed = await admin.post(SWITCH, json={"current": "reader-demo", "enabled": False})
    assert closed.status_code == 200 and not closed.json()["enabled"]
    restarted = trial.configured(site, root, keys, transport=transport)
    try:
        assert not restarted.service.policy()["enabled"]
    finally:
        restarted.close()
    for invalid in ["*", "gmail.com", ""]:
        monkeypatch.setenv("READER_REGISTRATION_DOMAIN", invalid)
        with pytest.raises(ValueError):
            trial.configured(site, root, keys, transport=transport)
    monkeypatch.setenv("READER_REGISTRATION_DOMAIN", "lawipac.com")
    monkeypatch.setenv("READER_REGISTRATION_TRIAL_EMAIL", EMAIL)
    with pytest.raises(ValueError):
        trial.configured(site, root, keys, transport=transport)


async def test_closed_and_restricted(box, monkeypatch):
    _fixture, _worker, client, smtp, requests, site, root, keys, t = box
    assert not requests
    c = await client()
    assert (await c.post(PATH + "send", json={"email": EMAIL})).status_code == 403
    assert (await c.post(PATH + "inbox", json={"email": EMAIL})).status_code in (
        404,
        405,
    )
    regular = await client("bob")
    assert (
        await regular.post(SWITCH, json={"current": "reader-demo", "enabled": True})
    ).status_code == 403
    admin = await open_trial(client)
    for email in ["other@lawipac.com", "test@gmail.com"]:
        assert (await c.post(PATH + "send", json={"email": email})).status_code == 403
    stranger = await client(peer="192.0.2.99")
    assert (
        await stranger.post(PATH + "send", json={"email": EMAIL})
    ).status_code == 403
    assert (
        await c.post(
            PATH + "send",
            headers={"x-forwarded-for": "1.2.3.4, 1.1.1.1"},
            json={"email": EMAIL},
        )
    ).status_code == 403
    smtp.send_message.assert_not_called()
    await grant(c, smtp)
    assert (
        await admin.post(SWITCH, json={"current": "reader-demo", "enabled": False})
    ).status_code == 200
    assert (await finish(c)).status_code == 403
    monkeypatch.setenv("READER_REGISTRATION_ENABLED", "false")
    assert trial.configured(site, root, keys, transport=t) is None
    assert not any(p for _, _, p in requests)


@pytest.mark.parametrize("interrupt", [None, "create", "import", "key", "empty", "refresh", "refused"])
async def test_provisioning(box, interrupt):
    f, worker, client, smtp, requests, site, *_ = box
    await open_trial(client)
    c = await client(peer="192.0.2.2")
    ticket = await grant(c, smtp)
    assert (await finish(c, password="中" * 25)).status_code == 422
    assert (await finish(c, is_admin=True)).status_code == 422
    assert not any(p for _, _, p in requests)
    f.interrupt = interrupt
    f.lost = interrupt == "key"
    if interrupt in ("create", "import"):
        assert (await finish(c)).status_code == 503
        assert not any(path.endswith("/refresh") for _, path, _ in requests)
    replay = await client()
    replay.cookies.set(trial.COOKIE, ticket)
    result = await finish(c, starter=interrupt != "empty")
    assert result.status_code == 200, result.text
    assert "__Host-reader=" in result.headers["set-cookie"]
    assert (await finish(replay)).status_code == 409
    user = (await c.get("/api/auth/session")).json()
    if interrupt == "empty":
        assert "starterRefresh" not in user
    else:
        assert user["starterRefresh"] == (
            "unconfirmed" if interrupt in ("refresh", "refused") else "requested"
        )
    assert requests.count(("PUT", "/v1/feeds/refresh", False)) == int(interrupt != "empty")
    assert user["username"] == EMAIL and not user["admin"]
    uid = next(i for i, p in f.people.items() if p["username"] == EMAIL)
    assert len(f.catalog(uid)[1]) == (0 if interrupt == "empty" else 2)
    assert not f.rows(uid)
    assert requests.count(("POST", "/v1/users", True)) == 1
    assert (
        f.db.execute(
            "select count(*) from keys where user_id=? and description='reader-app'",
            (uid,),
        ).fetchone()[0]
        == 1
    )
    assert site.secret(site.row(uid)) != f.token
    assert (
        worker.service.sql("select state from registration_accounts").fetchone()[0]
        == "READY"
    )
    assert not worker.service.sql("select 1 from registration_challenges").fetchone()


async def test_outage_and_identity(box):
    _f, w, client, smtp, requests, site, *_ = box
    await open_trial(client)
    c = await client()
    smtp.starttls.side_effect = OSError("internal-test-error")
    response = await c.post(PATH + "send", json={"email": EMAIL})
    assert response.status_code == 503 and "internal-test-error" not in response.text
    smtp.login.assert_not_called()
    assert not w.service.sql("select 1 from registration_challenges").fetchone()
    smtp.starttls.side_effect = None
    w.service.clock = lambda: site.clock() + 61
    await grant(c, smtp)
    w.service.provisioner_id += 1
    assert (await finish(c)).status_code == 503
    assert ("POST", "/v1/users", True) not in requests


async def test_no_secret_generation_or_template_substitution(box, monkeypatch):
    _, _, _, _, _, site, root, keys, t = box
    (keys / "registration.v1").unlink()
    with pytest.raises(FileNotFoundError):
        trial.configured(site, root, keys, transport=t)
    assert not (keys / "registration.v1").exists()
    (root / "starter-v1.opml").write_bytes(b"unexpected")
    with pytest.raises(ValueError, match="Unapproved"):
        trial.configured(site, root, keys, transport=t)
