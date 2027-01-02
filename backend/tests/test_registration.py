"""3K uses only a local ASGI transport, a Miniflux double and simulated mail."""

import asyncio
import re
import ssl
from contextlib import AsyncExitStack
from unittest.mock import MagicMock

import httpx
import pytest
from fastapi import HTTPException

from app.multi import create
from app.registration import address, domains, message, source_ip
from app.registration_mail import Submission
from app.starter import PUBLIC_SELECTORS, capture, snapshot
from app.subscriptions import export_opml, parse_opml

HOST = "http://127.0.0.1:8109"
EMAIL = "river@lawipac.com"
PASSWORD = "synthetic passphrase only"
SIGN = "registration/"
ADMIN = "manage/registration"


@pytest.fixture
async def review(tmp_path):
    now = [10000.0]
    app = create(
        tmp_path, management=True, registration_review=True, clock=lambda: now[0]
    )
    async with AsyncExitStack() as stack:
        await stack.enter_async_context(app.router.lifespan_context(app))

        async def client(name=None):
            c = await stack.enter_async_context(
                httpx.AsyncClient(
                    transport=httpx.ASGITransport(app=app),
                    base_url=HOST + "/api/",
                    headers={"origin": HOST, "x-reader": "1"},
                )
            )
            if name:
                result = await c.post(
                    "auth/login", json={"username": name, "password": "reader-demo"}
                )
                c.headers["x-reader-device"] = result.json()["device"]
            return c

        yield app.state.registration, app.state.fixture, client, now


async def send(c, email=EMAIL):
    result = await c.post(SIGN + "send", json={"email": email})
    assert result.status_code == 200
    assert "HttpOnly" in result.headers["set-cookie"]
    assert result.json() == {"sent": True}
    body = (await c.post(SIGN + "inbox", json={"email": email})).json()["body"]
    return re.search(r"\b\d{6}\b", body)[0]


async def verify(c, email=EMAIL):
    value = await send(c, email)
    assert (
        await c.post(SIGN + "verify", json={"email": email, "code": value})
    ).status_code == 200


async def finish(c, email=EMAIL, starter=True, **extra):
    return await c.post(
        SIGN + "finish",
        json={"email": email, "password": PASSWORD, "starter": starter, **extra},
    )


@pytest.mark.parametrize(
    "domain",
    [
        "gmail.com",
        "hotmail.com",
        "lawipac.com.evil.org",
        "sub.lawipac.com",
        "lawipac.co",
        "lawipac.com.",
        "lawıpac.com",
        "@lawipac.com",
    ],
)
def test_domains(domain):
    with pytest.raises(HTTPException):
        address("test@" + domain, ["lawipac.com"])
    assert address("Test.A@LAWIPAC.com", ["lawipac.com"]) == "test.a@lawipac.com"
    with pytest.raises(HTTPException):
        domains(["*.lawipac.com"])


def test_proxies():
    trusted = ["192.0.2.1", "192.0.2.2"]
    for peer in trusted:
        assert source_ip(peer, "::ffff:192.0.2.18", trusted) == "192.0.2.18"
        assert source_ip(peer, "2001:db8::1", trusted) == "2001:db8::"
        for invalid in ["", "bad", "192.0.2.18,192.0.2.19"]:
            with pytest.raises(HTTPException):
                source_ip(peer, invalid, trusted)
    assert source_ip("192.0.2.4", "192.0.2.9", trusted) == "192.0.2.4"


@pytest.mark.parametrize("port", [465, 587])
def test_submission(port):
    plain, tls = MagicMock(), MagicMock()
    factory = plain if port == 587 else tls
    smtp = factory.return_value.__enter__.return_value
    smtp.send_message.return_value = {}
    sender = Submission(
        "mail.example.invalid",
        port,
        "test",
        "fake",
        plain_factory=plain,
        tls_factory=tls,
    )
    mail = message(EMAIL, "001234")
    assert all("001234" in part.get_content() for part in mail.iter_parts())
    sender.send("ignored", mail)
    context = (smtp.starttls if port == 587 else factory).call_args.kwargs["context"]
    assert context.verify_mode == ssl.CERT_REQUIRED and context.check_hostname
    assert [m[0] for m in smtp.method_calls] == (
        ["ehlo", "starttls", "ehlo"] if port == 587 else []
    ) + ["login", "send_message"]
    if port == 587:
        smtp.reset_mock()
        smtp.starttls.side_effect = OSError()
        with pytest.raises(OSError):
            sender.send("ignored", mail)
        smtp.login.assert_not_called()
    with pytest.raises(ValueError):
        Submission(
            "mail.example.invalid", 25, "x", "y", plain_factory=plain, tls_factory=tls
        )


@pytest.mark.parametrize(
    "url",
    [
        "http://news.example.invalid/rss",
        "https://localhost/rss",
        "https://127.0.0.1/news",
        "https://user:key@example.invalid/rss",
        "https://example.invalid/rss?token=test",
        "https://localhost.nip.io/",
        "https://[::1]/",
        "https://x.internal/feed",
    ],
)
def test_private_templates(url):
    xml = f'<opml><body><outline text="News"><outline text="Test" xmlUrl="{url}"/></outline></body></opml>'
    with pytest.raises(HTTPException):
        snapshot(xml)


@pytest.mark.anyio
async def test_binding_expiry_and_replay(review):
    reg, _, client, now = review
    c, other = await client(), await client()
    assert (
        await c.post(SIGN + "send", json={"email": "no@gmail.com"})
    ).status_code == 403
    assert (
        await c.post(
            SIGN + "send",
            json={"email": EMAIL},
            headers={"Origin": "https://evil.invalid"},
        )
    ).status_code == 403
    assert not reg.mail.messages
    code = await send(c)
    row = reg.sql("select * from registration_challenges").fetchone()
    assert len(row["proof"]) == len(row["recipient"]) == 32
    assert EMAIL not in repr(dict(row))
    assert (await other.post(SIGN + "inbox", json={"email": EMAIL})).status_code == 409
    data = {"email": EMAIL, "code": code}
    assert (await other.post(SIGN + "verify", json=data)).status_code == 409
    now[0] += 600
    assert (await c.post(SIGN + "verify", json=data)).status_code == 409
    assert not reg.mail.messages
    await verify(c)
    assert reg.sql("select proof from registration_challenges").fetchone()[0] is None
    assert (await c.post(SIGN + "verify", json=data)).status_code == 409
    now[0] += 900
    assert (await finish(c)).status_code == 409


@pytest.mark.anyio
async def test_rate_limits(review):
    reg, _, client, now = review
    c = await client()
    code = await send(c)
    for _ in range(5):
        assert (
            await c.post(
                SIGN + "verify",
                json={"email": EMAIL, "code": f"{(int(code) + 1) % 1000000:06d}"},
            )
        ).status_code == 422
    assert (
        await c.post(SIGN + "verify", json={"email": EMAIL, "code": code})
    ).status_code == 409
    assert (await c.post(SIGN + "send", json={"email": EMAIL})).status_code == 429
    for _ in range(4):
        now[0] += 60
        await send(c)
    now[0] += 60
    assert (await c.post(SIGN + "send", json={"email": EMAIL})).status_code == 429
    for i in range(15):
        await send(c, f"test{i}@lawipac.com")
    assert (
        await c.post(
            SIGN + "send",
            headers={"X-Forwarded-For": "192.0.2.18"},
            json={"email": "new" + EMAIL},
        )
    ).status_code == 429
    now[0] += 91 * 86400
    reg.clean()
    for table in (
        "registration_activity",
        "registration_limits",
        "registration_challenges",
    ):
        assert not reg.sql(f"select 1 from {table}").fetchone()


@pytest.mark.anyio
async def test_resend_and_concurrency(review):
    reg, f, client, now = review
    c, other = await client(), await client()
    code = await send(other)
    now[0] += 60
    await verify(c)
    assert (
        await other.post(SIGN + "verify", json={"email": EMAIL, "code": code})
    ).status_code == 409
    assert (await finish(c, is_admin=True)).status_code == 422
    assert (await finish(c, password="short")).status_code == 422
    results = await asyncio.gather(finish(c), finish(c))
    assert sorted(r.status_code for r in results) == [200, 409]
    row = reg.sql("select * from registration_accounts").fetchone()
    assert row["state"] == "READY" and row["version"] == 1
    assert len(f.catalog(row["uid"])[1]) == 14 and not f.rows(row["uid"])
    assert not f.people[row["uid"]]["is_admin"]
    assert len([p for p in f.people.values() if p["username"] == EMAIL]) == 1
    assert (await c.get("auth/session")).json()["username"] == EMAIL
    assert (await c.get("auth/session")).json()["starterRefresh"] == "requested"
    bob = await client("bob")
    assert "starterRefresh" not in (await bob.get("auth/session")).json()
    now[0] += 301
    assert "starterRefresh" not in (await c.get("auth/session")).json()
    reg.clean()
    assert not reg.welcomes
    assert PASSWORD.encode() not in b"".join(
        bytes(str(tuple(row)), "utf8")
        for row in reg.sql("select * from registration_activity")
    )


@pytest.mark.anyio
@pytest.mark.parametrize("failure", ["create", "import", "key", "down"])
async def test_recovery(review, failure):
    reg, f, client, _ = review
    c = await client()
    await verify(c)
    f.interrupt = failure
    f.lost = failure == "key"
    f.down = failure == "down"
    result = await finish(c)
    if failure != "key":
        assert result.status_code == 503
        f.down = False
        result = await finish(c)
    assert result.status_code == 200
    uid = reg.sql("select uid from registration_accounts").fetchone()[0]
    assert len(f.catalog(uid)[1]) == 14 and len(f.catalog(uid)[0]) == 7
    assert (
        f.db.execute("select count(*) from keys where user_id=?", (uid,)).fetchone()[0]
        == 1
    )


@pytest.mark.anyio
async def test_controls(review):
    reg, f, client, _ = review
    admin, bob, c = await client("alice"), await client("bob"), await client()
    assert (await bob.get(ADMIN)).status_code == 403
    assert (await c.get(ADMIN)).status_code == 401
    assert (
        await c.post(
            "auth/login",
            json={"username": "reader-provisioner", "password": "reader-demo"},
        )
    ).status_code == 401
    await verify(c)
    assert (
        await admin.post(
            ADMIN + "/settings", json={"enabled": False, "domains": ["lawipac.com"]}
        )
    ).status_code == 200
    assert (await finish(c)).status_code == 403
    assert (await bob.get("auth/session")).status_code == 200
    assert (
        await admin.post(
            ADMIN + "/settings", json={"enabled": True, "domains": ["lawipac.com"]}
        )
    ).status_code == 200
    assert (await finish(c)).status_code == 409
    reg.master = False
    assert (await c.post(SIGN + "send", json={"email": EMAIL})).status_code == 403
    reg.master = True
    reg.mail.down = True
    assert (
        await c.post(SIGN + "send", json={"email": "outage" + EMAIL})
    ).status_code == 503
    assert not reg.sql("select 1 from registration_challenges").fetchone()
    assert (await client("alice")).headers["x-reader-device"]
    assert not f.catalog(f.service)[1]


@pytest.mark.anyio
async def test_versions_and_empty(review):
    reg, f, client, _ = review
    admin, c = await client("alice"), await client()
    await verify(c)
    preview = await admin.post(ADMIN + "/template/preview", json={"source": 1})
    assert preview.status_code == 200
    lib = preview.json()
    lib["feeds"] = lib["feeds"][:1]
    xml = export_opml(lib)["xml"]
    result = await admin.post(ADMIN + "/template/publish", json={"xml": xml})
    assert result.json()["version"] == 2
    assert (await finish(c)).status_code == 200
    for email, starter in [("two" + EMAIL, True), ("none" + EMAIL, False)]:
        new = await client()
        await verify(new, email)
        assert (await finish(new, email, starter)).status_code == 200
    assert [
        len(f.catalog(r[0])[1])
        for r in reg.sql("select uid from registration_accounts order by rowid")
    ] == [14, 1, 0]


@pytest.mark.anyio
async def test_existing_and_suspended(review):
    reg, f, client, _ = review
    existing = reg.service(
        "users",
        {"username": EMAIL, "password": "existing test password", "is_admin": False},
    )
    uid = existing["id"]
    reg.reg.admission(uid, False)
    c = await client()
    await verify(c)
    assert (await finish(c)).status_code == 409
    assert (
        uid not in reg.reg.allow
        and f.credentials(EMAIL + ":existing test password") == uid
    )
    assert not reg.sql("select 1 from registration_accounts").fetchone()


def test_profile_boundary(tmp_path):
    with pytest.raises(ValueError):
        create(tmp_path, registration_review=True, management=True, registry=object())
    with pytest.raises(ValueError):
        create(tmp_path, registration_review=True, management=True, playback_review=True)


@pytest.mark.parametrize("url", sorted(PUBLIC_SELECTORS))
def test_starter_only_exact_selectors(url):
    category = {"id": 1, "title": "Example"}

    def feed(value):
        return {"title": "Sample", "feed_url": value, "category": category}

    library = capture([category], [feed(url)])
    xml = export_opml(library)["xml"]
    assert snapshot(xml)["feeds"][0]["url"] == url
    assert parse_opml(xml)[0][2] is None
    for bad in [
        url + "&token=private",
        url + "&" + url.split("?")[1],
        url + "#extra",
        url + "%26key%3Dabc",
        url.replace("https://", "https://user:pass@"),
        url.replace("https://", "http://"),
        url.replace("?", "/other?"),
        url.replace("?", "?redirect=https://example.invalid&"),
        url.replace(".com/", ".com.example.invalid/").replace(
            ".au/", ".au.example.invalid/"
        ),
        url[:-1] + "0",
    ]:
        with pytest.raises(HTTPException):
            capture([category], [feed(bad)])
        with pytest.raises(HTTPException):
            snapshot(
                export_opml(library | {"feeds": [library["feeds"][0] | {"url": bad}]})[
                    "xml"
                ]
            )


@pytest.mark.anyio
async def test_starter_selectors_survive_partial_import(review):
    reg, fixture, client, _ = review
    admin, c = await client("alice"), await client()
    urls = sorted(PUBLIC_SELECTORS) + [
        f"https://feed{i}.example.invalid/rss" for i in range(15)
    ]
    assert len(urls) == 19
    cats = [{"id": i, "title": f"Section {i}"} for i in range(1, 8)]
    feeds = [
        {"title": f"Example {i}", "category": cats[i % 7], "feed_url": url}
        for i, url in enumerate(urls)
    ]
    xml = export_opml(capture(cats, feeds))["xml"]
    response = await admin.post(ADMIN + "/template/publish", json={"xml": xml})
    assert response.status_code == 200
    await verify(c)
    fixture.interrupt = "import"
    assert (await finish(c)).status_code == 503
    assert (await finish(c)).status_code == 200
    uid = reg.sql("select uid from registration_accounts").fetchone()[0]
    sections, actual = fixture.catalog(uid)
    assert len(sections) == 7 and len(actual) == 19
    # The upstream catalog has no guaranteed ordering. Compare every field by URL.
    assert {s["title"] for s in sections.values()} == {s["title"] for s in cats}
    assert {
        f["feed_url"]: (f["title"], f["category"]["title"]) for f in actual.values()
    } == {f["feed_url"]: (f["title"], f["category"]["title"]) for f in feeds}
    assert not fixture.rows(uid)
