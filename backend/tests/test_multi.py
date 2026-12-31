"""Guard the offline account boundary without the live application or its keys."""

import asyncio
from contextlib import asynccontextmanager

import httpx
import pytest
from fastapi import HTTPException

from app.accounts import Login, identity
from app.multi import COOKIE, HOST, create
from app.review_fixtures import PASSWORD
from app.workspaces import AccountWorker, Lane

ORIGIN = "http://" + HOST


@pytest.fixture
def anyio_backend():
    return "asyncio"


@asynccontextmanager
async def browser(app):
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url=ORIGIN,
            headers={"origin": ORIGIN, "x-reader": "1"},
        ) as c,
    ):
        yield c


async def login(c, user="alice", remember=False):
    r = await c.post(
        "/api/auth/login",
        json={"username": user, "password": PASSWORD, "remember": remember},
    )
    assert r.status_code == 200, r.text
    c.headers["x-reader-device"] = r.json()["device"]
    return r.json()


@pytest.fixture
async def multi(tmp_path):
    clock = [1660000000]
    app = create(tmp_path, clock=lambda: clock[0])
    async with browser(app) as c:
        yield c, app.state.fixture, app.state.registry, clock


def test_mock_only(tmp_path):
    from app.accounts import Accounts

    with pytest.raises(TypeError):
        Accounts(tmp_path, None)
    (tmp_path / "existing").touch()
    with pytest.raises(RuntimeError):
        create(tmp_path)


@pytest.mark.parametrize(
    "data",
    [
        {},
        {"id": True, "username": "u", "is_admin": True},
        {"id": 1, "username": "u", "is_admin": "false"},
    ],
)
def test_reject_invalid_roles(data):
    with pytest.raises(HTTPException):
        identity(data)


@pytest.mark.anyio
async def test_login_errors_and_admission(multi):
    c, f, r, _ = multi
    for data in (
        {"username": "bob", "password": "wrong"},
        {"username": "absent", "password": PASSWORD},
    ):
        res = await c.post("/api/auth/login", json=data)
        assert res.status_code == 401 and data["password"] not in res.text
    f.basic = False
    assert (
        await c.post(
            "/api/auth/login", json={"username": "alice", "password": PASSWORD}
        )
    ).status_code == 401
    f.basic = True
    r.allow = {2}
    assert (
        await c.post(
            "/api/auth/login", json={"username": "alice", "password": PASSWORD}
        )
    ).status_code == 403
    assert not f.db.execute("SELECT * FROM keys").fetchall()
    assert (
        await c.post(
            "/api/auth/login", headers={"origin": "http://invalid.example"}, json={}
        )
    ).status_code == 403
    assert (await c.get("/api/auth/session")).status_code == 401
    assert (
        await c.post("/api/auth/login", json={"password": PASSWORD})
    ).text == '{"detail":"Invalid request"}'


@pytest.mark.anyio
async def test_throttle(multi):
    c, _, _, clock = multi
    for _ in range(8):
        assert (
            await c.post(
                "/api/auth/login", json={"username": "bob", "password": "invalid"}
            )
        ).status_code == 401
    assert (
        await c.post("/api/auth/login", json={"username": "bob", "password": PASSWORD})
    ).status_code == 429
    clock[0] += 61
    await login(c, "bob")


@pytest.mark.anyio
async def test_lost_response_recovery_and_encryption(multi, tmp_path):
    c, f, r, _ = multi
    f.lost = True
    await login(c)
    token = f.db.execute("SELECT token FROM keys").fetchone()[0]
    assert r.secret(r.row(1)) == token
    raw = c.cookies[COOKIE]
    data = (tmp_path / "accounts.sqlite").read_bytes()
    assert all(v.encode() not in data for v in (raw, PASSWORD, token))
    assert token not in (await c.get("/api/auth/session")).text
    await login(c)
    assert f.db.execute("SELECT count(*) FROM keys").fetchone()[0] == 1
    assert r.secret(r.row(1)) == token
    r.db.execute("UPDATE accounts SET ciphertext=NULL")
    f.db.execute("UPDATE keys SET description='Reader-App'")
    f.db.execute(
        "INSERT INTO keys(user_id,description,token) VALUES(1,'Other','never-return')"
    )
    await login(c)
    assert r.secret(r.row(1)) == token
    assert b"never-return" not in (tmp_path / "accounts.sqlite").read_bytes()
    assert "never-return" not in (await c.get("/api/admin/users")).text


@pytest.mark.anyio
async def test_role_and_directory(multi):
    c, f, r, _ = multi
    await login(c, "bob")
    assert (await c.get("/api/admin/users")).status_code == 403
    assert (await c.get("/admin")).status_code == 403
    f.people[2]["is_admin"] = True
    f.people[3]["private"] = "secret"
    res = await c.get("/api/admin/users")
    assert len(res.json()["users"]) == 11
    assert "secret" not in res.text and r.row(3) is None
    f.people[2]["is_admin"] = False
    assert (await c.get("/api/admin/users")).status_code == 403
    f.down = True
    assert (await c.get("/api/admin/users")).status_code == 503
    assert r.row(2)["ciphertext"]


@pytest.mark.anyio
async def test_revocation_and_reauthentication(multi):
    c, f, r, clock = multi
    await login(c)
    old = r.secret(r.row(1))
    f.db.execute("DELETE FROM keys")
    clock[0] += 901
    assert (await c.get("/api/entries")).status_code == 401
    assert r.row(1)["ciphertext"] is None
    assert not f.db.execute("SELECT * FROM keys").fetchone()
    await login(c)
    assert r.secret(r.row(1)) != old
    del f.people[1]
    assert (await c.get("/api/admin/users")).status_code == 401
    assert (await c.get("/api/auth/session")).status_code == 401


@pytest.mark.anyio
async def test_expiration_and_remembered_restart(tmp_path):
    t = [1750000000]
    async with browser(create(tmp_path, clock=lambda: t[0])) as c:
        await login(c)
        t[0] += 43201
        assert (await c.get("/api/auth/session")).status_code == 401
        s = await login(c, remember=True)
        raw = c.cookies[COOKIE]
    async with browser(create(tmp_path, clock=lambda: t[0])) as c:
        c.cookies.set(COOKIE, raw)
        assert (await c.get("/api/auth/session")).json()["device"] == s["device"]
        t[0] += 2592001
        assert (await c.get("/api/auth/session")).status_code == 401


@pytest.mark.anyio
async def test_two_users_same_ids_and_devices(multi):
    c, _f, r, _clock = multi
    a = await login(c)
    raw = c.cookies[COOKIE]
    item = (await c.get("/api/entries?view=all")).json()["items"][0]
    i = item["id"]
    assert (
        await c.put(f"/api/entries/{i}/star", json={"starred": not item["starred"]})
    ).is_success
    assert (
        await c.put(
            "/api/listening/session",
            json={"rows": [{"id": i}], "position": 1, "listened": 2, "current": i},
        )
    ).is_success
    assert (await c.put("/api/preferences", json={"reader.mode": "zh"})).is_success
    assert (await c.put("/api/audio/preferences", json={"speed": 1.2})).is_success
    assert (await c.put("/api/audio/preferences", json={"gb": 11})).status_code == 422
    assert (
        await c.put("/api/preparation/schedule", json={"enabled": True, "minutes": 10})
    ).is_success
    s = (await c.get(f"/api/translation/{i}")).json()["source"]
    assert (await c.post(f"/api/translation/{i}", json={"source": s})).is_success
    b = await login(c, "bob")
    with pytest.raises(HTTPException):
        r.session(raw)
    assert not b["preferences"]
    assert (
        await c.get("/api/entries", headers={"x-reader-device": a["device"]})
    ).status_code == 401
    assert (await c.get(f"/api/entries/{i}")).json()["starred"] == item["starred"]
    assert (await c.get("/api/listening/session")).json()["queue"] is None
    assert (await c.get("/api/audio/preferences")).json()["speed"] == 1
    assert not (await c.get(f"/api/translation/{i}")).json()["active"]
    assert (await c.delete("/api/devices/" + a["device"])).is_success
    assert r.row(1)["workspace"] != r.row(2)["workspace"]
    assert (await c.get("/api/auth/session")).json()["username"] == "bob"
    ciphertext = r.row(1)["ciphertext"]
    r.db.execute("UPDATE accounts SET ciphertext=? WHERE uid=2", (ciphertext,))
    with pytest.raises(HTTPException):
        r.secret(r.row(2))


@pytest.mark.anyio
async def test_lease_and_revoke(multi):
    c, _f, r, clock = multi
    a = await login(c)
    first = c.cookies[COOKIE]
    second, _ = r.login(Login(username="alice", password=PASSWORD))
    b = r.session(second)
    assert len((await c.get("/api/devices")).json()) == 2
    assert (await c.post("/api/listening/lease/start")).json()["active"]

    def switch(raw, s):
        c.cookies.clear()
        c.cookies.set(COOKIE, raw)
        c.headers["x-reader-device"] = s["device"]

    switch(second, b)
    assert (await c.put("/api/listening/session", json={})).status_code == 409
    clock[0] += 21
    assert (await c.put("/api/listening/session", json={})).status_code == 422
    assert (await c.post("/api/listening/lease/start")).json()["active"]
    switch(first, a)
    assert not (await c.post("/api/listening/lease/keep")).json()["active"]
    assert (await c.post("/api/auth/logout?all_devices=true")).is_success
    switch(second, b)
    assert (await c.get("/api/devices")).status_code == 401


def test_fairness_and_cancellation():
    async def run():
        lane = Lane()
        a, b = AccountWorker(lane, 1), AccountWorker(lane, 2)
        seen = []

        async def do(worker, label, priority):
            async with worker.slot({"priority": priority}):
                seen.append(label)

        async with a.slot({"priority": 0}):
            jobs = [
                asyncio.create_task(do(*job))
                for job in [
                    (a, "a", 4),
                    (b, "b", 4),
                    (a, "urgent", 0),
                    (b, "cancel", 0),
                ]
            ]
            await asyncio.sleep(0)
            jobs[-1].cancel()
        await asyncio.gather(*jobs, return_exceptions=True)
        assert seen == ["urgent", "b", "a"]
        assert not lane.busy and not lane.waiting

    asyncio.run(run())


@pytest.mark.anyio
async def test_migration_rehearsal(tmp_path):
    import shutil

    from app.migration_review import AUDIO, HISTORY, TRANS, rehearse

    app = create(tmp_path)
    async with browser(app) as c:
        user = await login(c, "charlie")
        i = (await c.get("/api/entries?view=all")).json()["items"][0]["id"]
        item = (await c.get(f"/api/entries/{i}")).json()
        assert (
            await c.put(f"/api/entries/{i}/star", json={"starred": not item["starred"]})
        ).is_success
        assert (
            await c.put(
                "/api/listening/session",
                json={"rows": [{"id": i}], "position": 1, "listened": 2, "current": i},
            )
        ).is_success
        assert (await c.put("/api/audio/preferences", json={"speed": 1.2})).is_success
        assert (
            await c.put("/api/preparation/schedule", json={"enabled": False})
        ).is_success
        batch = await c.post("/api/preparation", json={"ids": [i], "mode": "bilingual"})
        assert batch.is_success
        for _ in range(100):
            if app.state.spaces[3].audio.cache.stats()["count"] == 2:
                break
            await asyncio.sleep(0.05)
        await asyncio.sleep(0.1)
    original = tmp_path / "accounts" / user["workspace"]
    legacy = tmp_path / "legacy"
    shutil.copytree(original / "audio/sample-owner-v1", legacy / AUDIO)
    shutil.copytree(original / "translation/sample", legacy / TRANS)
    (legacy / HISTORY).parent.mkdir(parents=True)
    shutil.copy2(original / "activity.sqlite3", legacy / HISTORY)
    original.rename(tmp_path / "original")
    with pytest.raises(ValueError):
        rehearse(tmp_path, 2, user["workspace"])
    entries = rehearse(tmp_path, 3, user["workspace"])
    assert entries == rehearse(tmp_path, 3, user["workspace"])
    assert sum(k.endswith(".wav") for k in entries) == 2
    assert entries["translation/sample/translations.sqlite"][1]["versions"] == 1
    assert entries["activity.sqlite3"][1]["activity"] == 1
    async with browser(create(tmp_path)) as c:
        await login(c, "charlie")
        assert (await c.get("/api/audio/cache")).json()["count"] == 2
        assert (await c.get("/api/listening/session")).json()["queue"]["current"] == i
        assert (await c.get("/api/audio/preferences")).json()["speed"] == 1.2
        await c.get("/api/entries?view=all")
        assert (await c.get(f"/api/translation/{i}")).json()["active"]
        await login(c, "bob")
        assert (await c.get("/api/audio/cache")).json()["count"] == 0


@pytest.mark.anyio
async def test_revoke_during_translation(multi):
    c, _, _, _ = multi
    await login(c)
    i = (await c.get("/api/entries")).json()["items"][0]["id"]
    source = (await c.get(f"/api/translation/{i}")).json()["source"]
    gate = asyncio.Event()
    triggered = asyncio.Event()
    from app.review_fixtures import mock_voice

    async def delay(req):
        triggered.set()
        await gate.wait()
        return mock_voice(req)

    workspace = c._transport.app.state.spaces[1]
    workspace.translation.client._transport = httpx.MockTransport(delay)
    work = asyncio.create_task(c.post(f"/api/translation/{i}", json={"source": source}))
    try:
        await asyncio.wait_for(triggered.wait(), 2)
        await login(c, "bob")
    finally:
        gate.set()
    assert (await work).status_code in (401, 403)
    assert not workspace.translation.status(i)["active"]
    await c.get("/api/entries")
    assert not (await c.get(f"/api/translation/{i}")).json()["active"]


@pytest.mark.anyio
async def test_provision_timeout_and_missing_media(multi):
    c, fixture, registry, _ = multi
    fixture.down = True
    assert (
        await c.post(
            "/api/auth/login", json={"username": "alice", "password": PASSWORD}
        )
    ).status_code == 503
    fixture.down = False
    user = await login(c)
    assert (await c.get("/api/audio/no-such-clip")).status_code == 404
    assert (await c.get("/api/entries/99999999")).status_code == 404
    assert (
        await c.put("/api/preferences", json={"reader.rate": "NaN"})
    ).status_code == 422
    assert (
        await c.put("/api/preferences", json={"reader.mode": "invalid"})
    ).status_code == 422
    assert (
        await c.put("/api/preferences", json={"sample.3f.pronunciation": "[null]"})
    ).status_code == 422
    assert (await c.put("/api/preferences", json={"reader.rate": "0.9"})).is_success
    assert (await c.get("/api/auth/session")).json()["preferences"] == {
        "reader.rate": "0.9"
    }
    registry.allow = {2}
    assert (await c.get("/api/devices")).status_code == 403
    assert (await c.get("/api/admin/users")).status_code == 403
    assert user["admin"]


@pytest.mark.anyio
async def test_cached_auth_budget(multi):
    import time

    c, _, registry, _ = multi
    await login(c)
    raw = c.cookies[COOKIE]
    timings = []
    for _ in range(500):
        start = time.perf_counter()
        assert registry.session(raw)["uid"] == 1
        timings.append((time.perf_counter() - start) * 1000)
    p95 = sorted(timings)[474]
    print("cached registry P95 ms", round(p95, 4))
    assert p95 < 20


@pytest.mark.anyio
async def test_bob_starred_preview_and_cached_repair(tmp_path):
    import json
    import sqlite3

    from app.review_translations import repair_placeholders

    async with browser(create(tmp_path)) as c:
        user = await login(c, "bob")
        items = (await c.get("/api/entries?view=all&limit=100")).json()["items"]
        assert len(items) == 49
        for item in items:
            i = item["id"]
            source = (await c.get(f"/api/translation/{i}")).json()["source"]
            r = await c.post(f"/api/translation/{i}", json={"source": source})
            active = r.json()["active"]
            assert f"第{i}期" in active["excerpt"]
            assert active["title"] != "清晨"
        assert len((await c.get("/api/entries?view=starred")).json()["items"]) == 12
    path = (
        tmp_path
        / "accounts"
        / user["workspace"]
        / "translation/sample/translations.sqlite"
    )
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    try:
        with db:
            for i in [2, 6, 10]:
                payload = json.loads(
                    db.execute(
                        "SELECT payload FROM versions WHERE article=?", (i,)
                    ).fetchone()[0]
                )
                payload.update(
                    title="清晨",
                    excerpt="渡轮已到港。",
                    policy="test",
                    version="b" * 64,
                )
                db.execute(
                    "UPDATE versions SET payload=? WHERE article=?",
                    (json.dumps(payload), i),
                )
        repair_placeholders(db)
        repair_placeholders(db)
        assert db.execute("SELECT count(*) FROM versions").fetchone()[0] == 52
    finally:
        db.close()
    async with browser(create(tmp_path)) as c:
        await login(c, "bob")
        await c.get("/api/entries?view=starred")
        for i, title, excerpt in [
            (2, "投资", "制造商"),
            (6, "隧道", "四个小时"),
            (10, "网络安全周报", "共用电脑"),
        ]:
            data = (await c.get(f"/api/translation/{i}")).json()
            assert title in data["active"]["title"]
            assert excerpt in data["active"]["excerpt"]
            assert data["versions"][1]["title"] == "清晨"
            r = await c.post(
                f"/api/translation/{i}", json={"source": data["source"], "force": True}
            )
            assert r.json()["active"]["title"] == data["active"]["title"]


@pytest.mark.anyio
async def test_meaningless_articles(multi, monkeypatch):
    c, fixture, _, _ = multi
    await login(c)
    first = (await c.get("/api/entries?view=all")).json()["items"][0]
    i = first["id"]
    rows = fixture.rows
    stub = {"title": "1234sampleletters5", "content": ""}
    monkeypatch.setattr(
        fixture,
        "rows",
        lambda uid: [r | stub if r["id"] == i else r for r in rows(uid)],
    )
    page = (await c.get("/api/entries?view=all&limit=1")).json()
    assert page["items"] == [] and page["omitted"] == 1
    queue = (await c.get("/api/listening/snapshot?view=all")).json()
    assert queue["rows"] and all(item["id"] != i for item in queue["rows"])
    root = "/api/translation/meaningless"
    result = (await c.get(root)).json()
    assert result["total"] == 1
    item = result["items"][0]
    src = item["source"]
    assert item["reason"] == "no meaningful text to translate"
    assert (await c.get("/api/translation/failures")).json()["total"] == 0
    for url in [
        f"/api/translation/{i}",
        f"/api/entries/{i}/audio",
        f"/api/entries/{i}/audio/regenerate",
        f"/api/mandarin/{i}/play",
        f"/api/mandarin/{i}/regenerate",
    ]:
        r = await c.post(url, json={"source": src})
        assert r.status_code == 422 and r.json()["detail"] == item["reason"], r.text
    target = f"{root}/{i}?source="
    assert (await c.delete(target + "0" * 64)).status_code == 409
    assert (await c.delete(target + src)).is_success
    assert (await c.get(f"/api/entries/{i}")).status_code == 404
    await c.get("/api/entries?view=all")
    assert (await c.get(root)).json()["total"] == 0
    await login(c, "bob")
    await c.get("/api/entries?view=all")
    assert (await c.get(root)).json()["total"] == 1
    stub["content"] = "A genuine excerpt from the publisher."
    assert (await c.get("/api/entries?view=all")).json()["items"][0]["id"] == i
    assert (await c.get(root)).json()["total"] == 0


@pytest.mark.anyio
async def test_mobile_article_translation(multi):
    c, *_ = multi
    path = "/api/translation/1/paragraph"
    assert (await c.post(path, json={})).status_code == 401
    await login(c)
    item = (await c.get("/api/entries?view=all")).json()["items"][0]
    root = f"/api/translation/{item['id']}"
    path = root + "/paragraph"
    before = (await c.get(root)).json()
    support = (await c.get(path)).json()
    assert support == {
        "source": before["source"],
        "model": "Qwen3-8B",
        "target": "zh-Hans",
        "maxChars": 480,
    }
    data = {"source": before["source"], "text": item["excerpt"]}
    result = await c.post(path, json=data)
    assert result.status_code == 200, result.text
    assert result.json()["model"] == "Qwen3-8B"
    assert result.json()["text"]
    assert result.headers["cache-control"] == "no-store"
    rejected = await c.post(
        path, json=data | {"text": "Missing synthetic translation."}
    )
    assert rejected.status_code == 422
    assert rejected.headers["x-reader-validation"] == "validation"
    assert (await c.get(root)).json() == before
    assert (
        await c.post(path, json=data, headers={"origin": "https://invalid.example"})
    ).status_code == 403
    assert (
        await c.post(path, json=data, headers={"x-reader-device": "wrong"})
    ).status_code == 401
    for invalid, status in [
        ({"source": "0" * 64}, 409),
        ({"text": " "}, 422),
        ({"text": "private content" * 40}, 422),
        ({"text": "private content" * 300}, 413),
        ({"cookie": "private content"}, 422),
        ({"model": "other"}, 422),
    ]:
        r = await c.post(path, json=data | invalid)
        assert r.status_code == status
        assert "private content" not in r.text
    await login(c, "bob")
    assert (await c.post(path, json=data)).status_code == 409


@pytest.mark.anyio
async def test_mobile_standalone_retry(tmp_path):
    import json
    from types import SimpleNamespace

    from app.translation import ArticleChunk, Translations

    calls = []

    def studio(request):
        payload = json.loads(request.content)
        calls.append(payload)
        assert payload["model"] == "Qwen3-8B"
        if payload["title"] == "Check amounts":
            return httpx.Response(422, json={"detail": "Check numeric values"})
        if payload["excerpt"] or payload["title"] != "A short paragraph.":
            return httpx.Response(422, json={"detail": "untrusted private text"})
        return httpx.Response(
            200,
            json={
                "title": "一段短文",
                "excerpt": "",
                "model": "Qwen3-8B",
                "policy": "fixture",
                "version": "a" * 64,
                "glossary": "b" * 64,
                "ms": 1,
                "validated": True,
                "target": "zh-Hans",
            },
        )

    svc = Translations(folder=tmp_path, transport=httpx.MockTransport(studio))
    svc.synthetic = True
    try:
        svc.remember(
            [SimpleNamespace(id=7, title="A separate headline", excerpt="Summary")]
        )
        source = svc.items[7][0]

        async def translate(text):
            return await svc.article_chunk(
                7, ArticleChunk(source=source, text=text), lambda: True
            )

        assert (await translate("A short paragraph."))["text"] == "一段短文"
        assert len(calls) == 2
        assert calls[-1]["excerpt"] == ""
        for text, count, reason in [
            ("Rejected twice", 2, "validation"),
            ("x" * 401, 1, "validation"),
            ("Check amounts", 2, "numbers"),
        ]:
            calls.clear()
            with pytest.raises(HTTPException) as exc:
                await translate(text)
            assert exc.value.status_code == 422
            assert len(calls) == count
            assert exc.value.headers == {"X-Reader-Validation": reason}
            assert "private" not in exc.value.detail
    finally:
        await svc.close()
