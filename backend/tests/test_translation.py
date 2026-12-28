import asyncio
from types import SimpleNamespace

import httpx
import pytest
from conftest import login
from fastapi import HTTPException

from app import translation as t


def response(model=t.PRIMARY):
    return httpx.Response(
        200,
        json={
            "title": "标题",
            "excerpt": "新闻",
            "model": model,
            "policy": "test",
            "glossary": "a" * 64,
            "version": "b" * 64,
            "ms": 42,
            "validated": True,
            "target": "zh-Hans",
        },
    )


@pytest.fixture
def enabled(monkeypatch, tmp_path):
    p = tmp_path / "key"
    p.write_text("x" * 40)
    monkeypatch.setenv("READER_TRANSLATION_KEY_FILE", str(p))
    monkeypatch.setenv("READER_TRANSLATION_ENABLED", "true")
    monkeypatch.setenv("READER_DATA_DIR", str(tmp_path))


def test_default_off(client):
    login(client)
    assert client.post("/api/translation/status", json={"ids": []}).status_code == 404


def test_routes(enabled, client, monkeypatch):
    path = "/api/translation/"
    assert client.get(path + "1").status_code == 401
    login(client)
    assert client.get("/api/auth/session").json()["translation"]
    assert (
        client.post(
            path + "status", json={"ids": []}, headers={"origin": "http://invalid"}
        ).status_code
        == 403
    )
    client.get("/api/entries?view=all")

    def fake(req):
        import json

        assert req.headers["authorization"] == "Bearer " + "x" * 40
        data = json.loads(req.content)
        assert set(data) == {"title", "excerpt", "model", "target"}
        return response(data["model"])

    from app import main

    monkeypatch.setattr(
        main.app.state.translation.client, "_transport", httpx.MockTransport(fake)
    )
    path += "1"
    j = {"source": client.get(path).json()["source"]}
    assert client.post(path, json=dict(j, title="injection")).status_code == 422
    old = client.post(path, json=j).json()["active"]
    assert old["model"] == t.PRIMARY
    assert client.post(path, json=j).json()["active"] == old
    new = client.post(path, json=dict(j, model="HY-MT1.5-7B", force=True)).json()[
        "active"
    ]
    assert new["id"] != old["id"]
    assert client.post(path, json=j).json()["active"] == new
    assert (
        client.put(path, json=dict(j, action="restore", version=old["id"])).json()[
            "active"
        ]
        == old
    )
    assert (
        len(
            client.put(path, json=dict(j, action="remove", version=new["id"])).json()[
                "versions"
            ]
        )
        == 1
    )
    for reason in ("Check numeric values", "private upstream text", ["invalid"]):
        rejected = []

        def reject(req, reason=reason, rejected=rejected):
            rejected.append(req)
            return httpx.Response(422, json={"detail": reason})

        monkeypatch.setattr(
            main.app.state.translation.client, "_transport", httpx.MockTransport(reject)
        )
        failure = client.post(path, json=dict(j, force=True))
        assert len(rejected) == (2 if reason == "Check numeric values" else 1)
        assert failure.status_code == 422
        assert ("number or amount" in failure.text) == (
            reason == "Check numeric values"
        )
        assert "private upstream" not in failure.text
        assert client.get(path).json()["active"] == old
    attempts = []

    def fallback(req):
        import json

        model = json.loads(req.content)["model"]
        attempts.append(model)
        if model == t.PRIMARY:
            return httpx.Response(422, json={"detail": "Missing Chinese text"})
        return response(model)

    monkeypatch.setattr(
        main.app.state.translation.client, "_transport", httpx.MockTransport(fallback)
    )
    accepted = client.post(path, json=dict(j, force=True)).json()
    assert attempts == [t.PRIMARY, "HY-MT1.5-7B"]
    assert accepted["active"]["model"] == "HY-MT1.5-7B"
    assert old["id"] in [v["id"] for v in accepted["versions"]]
    assert client.delete("/api/translation?confirmation=clear").is_success
    assert not client.get(path).json()["versions"]


def test_isolation_dedup_failure_and_stale(enabled):
    async def exercise():
        calls = []

        async def handler(req):
            calls.append(req)
            await asyncio.sleep(0.02)
            if len(calls) == 2:
                raise httpx.ReadTimeout("down")
            return response()

        s = t.Translations(transport=httpx.MockTransport(handler))
        a = SimpleNamespace(title="Report", excerpt="Original", id=1)
        s.remember([a])
        j = t.Job(source=s.status(1)["source"])

        def submit():
            return s.submit(1, j, lambda: True)

        await asyncio.gather(submit(), submit())
        assert len(calls) == 1
        j.force = True
        with pytest.raises(HTTPException):
            await submit()
        assert len(s.status(1, True)["versions"]) == 1 and not s.pending
        task = asyncio.create_task(submit())
        await asyncio.sleep(0.005)
        a.title = "New"
        s.remember([a])
        with pytest.raises(HTTPException):
            await task
        assert not s.status(1)["active"] and s.status(1)["outdated"]
        await s.close()
        for dev in [True, False]:
            store = t.Translations(dev)
            a.title = "Report"
            store.remember([a])
            assert bool(store.status(1)["active"]) != dev
            await store.close()

    asyncio.run(exercise())


@pytest.mark.parametrize(
    "fault",
    [
        "busy",
        "unvalidated",
        "wrong provider",
        "invalid structure",
        "expired",
        "gpu unavailable",
        "English only",
        "残留```json",
        "文字 ] }",
    ],
)
def test_failed_regeneration_preserves_active_version(enabled, fault):
    async def exercise():
        allowed = True
        calls = 0

        async def handler(req):
            nonlocal allowed, calls
            calls += 1
            if calls == 2:
                if fault in ("English only", "残留```json", "文字 ] }"):
                    return httpx.Response(
                        200,
                        json=dict(response().json(), title=fault, excerpt="English"),
                    )
                if fault == "expired":
                    allowed = False
                if fault == "busy":
                    return httpx.Response(409)
                if fault == "gpu unavailable":
                    return httpx.Response(503)
                if fault == "wrong provider":
                    return response("HY-MT1.5-7B")
                if fault == "invalid structure":
                    return httpx.Response(200, json={"title": "incomplete"})
                if fault == "unvalidated":
                    return httpx.Response(
                        200, json={**response().json(), "validated": False}
                    )
            return response()

        s = t.Translations(transport=httpx.MockTransport(handler))
        s.remember([SimpleNamespace(id=1, title="Harbour", excerpt="Water")])
        j = t.Job(source=s.status(1)["source"], force=True)
        old = await s.submit(1, j, lambda: allowed)
        with pytest.raises(HTTPException):
            await s.submit(1, j, lambda: allowed)
        assert s.status(1, True) == old and calls == 2 and not s.pending
        allowed = True
        assert len((await s.submit(1, j, lambda: allowed))["versions"]) == 2
        await s.close()

    asyncio.run(exercise())


def test_playback_admission_precedes_translation(enabled):
    async def exercise():
        order = []

        async def handler(request):
            order.append("translation")
            return response()

        worker = t.Dispatcher()
        s = t.Translations(worker=worker, transport=httpx.MockTransport(handler))
        s.remember([SimpleNamespace(id=1, title="Harbour", excerpt="Water")])
        j = t.Job(source=s.status(1)["source"], priority=5)

        async def playback():
            async with worker.slot({"priority": 0}):
                order.append("playback")

        async with worker.slot({"priority": 3}):
            first = asyncio.create_task(s.submit(1, j, lambda: True))
            await asyncio.sleep(0)
            second = asyncio.create_task(playback())
            await asyncio.sleep(0)
            assert len(worker.waiting) == 2
        await asyncio.gather(first, second)
        assert order == ["playback", "translation"]
        await s.close()

    asyncio.run(exercise())


def test_live_translation_gate(monkeypatch):
    from app import main
    from app.config import Endpoint
    from app.live_miniflux import DevelopmentReader

    def offline(request):
        pytest.fail("No network expected")

    dev = DevelopmentReader(
        Endpoint("https://news.lawipac.com", "fixture"), httpx.MockTransport(offline)
    )
    monkeypatch.setattr(main, "source", dev)
    monkeypatch.setattr(main, "writer", None)
    monkeypatch.setenv("READER_TRANSLATION_ENABLED", "true")
    monkeypatch.setenv("READER_DEV_TRANSLATION", "true")
    monkeypatch.setenv("MINIFLUX_EXPECTED_USERNAME", "dev")
    monkeypatch.setenv("MINIFLUX_EXPECTED_USER_ID", "3")
    assert not main.translation_enabled()
    dev.account_id = 1
    assert not main.translation_enabled()
    dev.account_id = 3
    assert main.translation_enabled()
    for name, bad in [
        ("MINIFLUX_EXPECTED_USERNAME", "other"),
        ("MINIFLUX_EXPECTED_USER_ID", "1"),
        ("READER_DEV_TRANSLATION", "false"),
        ("READER_TRANSLATION_ENABLED", "false"),
    ]:
        with monkeypatch.context() as change:
            change.setenv(name, bad)
            assert not main.translation_enabled()
    asyncio.run(dev.close())


def test_failed_category(enabled, client, monkeypatch):
    from app import main

    path = "/api/translation/"
    failures = path + "failures"
    assert client.get(failures).status_code == 401
    login(client)
    client.get("/api/entries?view=all")
    s = main.app.state.translation
    error = httpx.MockTransport(
        lambda req: httpx.Response(422, json={"detail": "Check numeric values"})
    )
    monkeypatch.setattr(s.client, "_transport", error)
    jobs = {}
    for i in range(1, 13):
        jobs[i] = {"source": client.get(path + str(i)).json()["source"]}
        assert client.post(path + str(i), json=jobs[i]).status_code == 422
    assert client.post(path + "1", json=jobs[1]).status_code == 422
    page = client.get(failures).json()
    assert page["total"] == 12 and len(page["items"]) == 10
    assert len(client.get(failures + "?offset=10").json()["items"]) == 2
    assert "number" in client.get(path + "1").json()["failure"]
    monkeypatch.setattr(
        s.client, "_transport", httpx.MockTransport(lambda req: response())
    )
    assert client.post(path + "1", json=jobs[1]).json()["active"]
    monkeypatch.setattr(s.client, "_transport", error)
    assert client.post(path + "1", json={**jobs[1], "force": True}).status_code == 422
    assert client.get(failures).json()["total"] == 11
    client.portal.call(
        s.remember, [SimpleNamespace(id=2, title="Updated", excerpt="Changed")]
    )
    assert client.get(failures).json()["total"] == 10


def test_failure_persistence_and_isolation(enabled, tmp_path):
    async def exercise():
        transport = httpx.MockTransport(lambda req: httpx.Response(503))
        for account, expected in [("alice", 0), ("bob", 0), ("alice", 1)]:
            s = t.Translations(folder=tmp_path / account, transport=transport)
            s.remember([SimpleNamespace(id=1, title="Sample", excerpt="Story")])
            assert bool(s.status(1).get("failure")) == bool(expected)
            if account == "alice" and not expected:
                with pytest.raises(HTTPException):
                    await s.submit(
                        1,
                        t.Job(source=s.status(1)["source"]),
                        lambda: True,
                        admission=4,
                    )
            await s.close()

    asyncio.run(exercise())
