import asyncio
import time
from datetime import datetime

import httpx
import pytest
from conftest import login
from test_mandarin import bilingual as bilingual  # noqa: PLC0414

from app import main
from app.scheduling import Schedule

API = "/api/preparation"


@pytest.fixture(autouse=True)
def reset_limits():
    main.attempts.clear()
    main.reads.clear()
    yield
    main.attempts.clear()
    main.reads.clear()


def wait(c, b):
    for _ in range(300):
        row = next(r for r in c.get(API).json()["batches"] if r["id"] == b)
        if row["state"] != "running":
            return row
        time.sleep(0.01)
    raise AssertionError("stuck")


def batch(c, mode="bilingual", **kwargs):
    r = c.post(API, json={"ids": [1, 2], "mode": mode, **kwargs})
    r.raise_for_status()
    return wait(c, r.json()["id"])


@pytest.mark.parametrize(
    ("mode", "count"),
    [("english", 1), ("translation", 1), ("mandarin", 2), ("bilingual", 3)],
)
def test_missing(bilingual, mode, count):
    c, _a, calls = bilingual
    row = batch(c, mode)
    assert row["state"] == "done" and row["ready"] == 2, row
    assert len(row["assets"]) == count
    before = len(calls)
    assert batch(c, mode)["cached"] == 2
    assert len(calls) == before
    assert len(c.get(API + "/" + row["id"] + "/details").json()) == count * 2
    assert c.get("/api/listening/session").json()["queue"] is None


def test_selective(bilingual):
    c, a, calls = bilingual
    batch(c)

    def state():
        return {
            r["signature"]: r["id"]
            for r in a.cache.db.execute("SELECT * FROM clips WHERE active=1")
        }

    old = c.portal.call(state)
    assert (
        c.post(API, json={"ids": [1], "force": True, "mode": "bilingual"}).status_code
        == 422
    )
    batch(c, "mandarin", force=True, confirmed=2)
    assert all(
        (c.portal.call(state)[k] == v) == k.startswith("en:") for k, v in old.items()
    )
    assert calls.count("/v1/translate") == 2
    batch(c, "translation", force=True, confirmed=2)
    assert c.post(API + "/readiness", json={"ids": [1]}).json() == [
        {"id": 1, "en": True, "text": True, "zh": False}
    ]
    batch(c, "mandarin", force=True, replacement="both", confirmed=2)
    assert calls.count("/v1/translate") == 6
    assert all(c.post(API + "/readiness", json={"ids": [1]}).json()[0].values())


def test_recovery(bilingual, monkeypatch):
    c, _a, _calls = bilingual
    t = main.app.state.translation
    with monkeypatch.context() as patch:
        patch.setattr(
            t.client,
            "_transport",
            httpx.MockTransport(
                lambda _: httpx.Response(422, json={"detail": "Invalid output"})
            ),
        )
        row = batch(c)
        assert row["failed"] == 2 and row["assets"][0]["completed"] == 2
    assert c.post(API + "/" + row["id"] + "/retry").is_success
    assert wait(c, row["id"])["ready"] == 2
    assert (
        len(
            [
                d
                for d in c.get(API + "/" + row["id"] + "/details").json()
                if d["asset"] == "en" and d["attempts"] == 1
            ]
        )
        == 2
    )


def test_unattended(bilingual):
    c, a, _ = bilingual
    s = a.preparation
    assert not c.get(API).json()["armed"]
    assert c.put(
        API + "/schedule",
        json={
            "persistent": True,
            "mode": "bilingual",
            "enabled": True,
            "minutes": 5,
            "cycle": 2,
            "daily": 2,
        },
    ).is_success
    assert c.post(API + "/run").is_success
    row = c.get(API).json()["batches"][0]
    assert wait(c, row["id"])["ready"] == 2
    assert c.post("/api/auth/logout").is_success
    assert s.permitted(s.owner)
    login(c)
    c.post(API + "/run").raise_for_status()
    assert c.get(API).json()["cycles"][0]["outcome"] == "Daily limit reached"
    c.put(API + "/schedule", json={"enabled": False}).raise_for_status()
    assert not s.permitted(s.service_key)
    assert c.post(API + "/run").status_code == 409


def test_window():
    plan = Schedule(start=23, end=6)
    for h in range(24):
        assert plan.inside(datetime(2026, 10, 4, h).timestamp()) == (h >= 23 or h < 6)
    with pytest.raises(ValueError):
        Schedule(start=4, end=4)


def test_schedule_restart(bilingual):
    c, a, _ = bilingual
    c.put(
        API + "/schedule",
        json={
            "mode": "bilingual",
            "persistent": True,
            "enabled": True,
            "minutes": 5,
            "cycle": 1,
        },
    ).raise_for_status()

    async def restart():
        from app.preparation import Preparation

        first = a.preparation
        await first.close()
        new = Preparation(a)
        new.bind(
            first.source,
            lambda _: False,
            translations=first.translations,
            unattended=lambda: True,
        )
        a.preparation = new
        assert new.permitted(new.owner) and new.due > time.time()
        await new.cycle(time.time(), manual=True)
        await asyncio.gather(*new.tasks.values())
        assert new.summary()["batches"][0]["ready"] == 1
        await new.cycle(time.time(), manual=True)
        await asyncio.gather(*new.tasks.values())
        assert len(new.summary()["batches"]) == 2
        assert len({r[0] for r in new.db.execute("SELECT article FROM work")}) == 2

    c.portal.call(restart)


def test_window_filter_and_disarm(bilingual):
    c, a, _ = bilingual
    plan = {
        "mode": "translation",
        "enabled": True,
        "persistent": True,
        "categories": [9999],
    }
    c.put(API + "/schedule", json=plan).raise_for_status()
    c.post(API + "/run").raise_for_status()
    assert not c.get(API).json()["batches"]
    a.preparation.unattended = lambda: False
    assert c.post(API + "/run").status_code == 409
    assert not c.get(API).json()["armed"]


def test_manual_cancel(bilingual):
    c, _, _ = bilingual
    created = c.post(API, json={"ids": list(range(1, 14)), "mode": "bilingual"}).json()[
        "id"
    ]
    c.post(API + "/" + created + "/pause").raise_for_status()
    assert wait(c, created)["state"] == "paused"
    c.post(API + "/" + created + "/cancel").raise_for_status()
    assert wait(c, created)["state"] == "cancelled"
    assert c.post(API + "/" + created + "/resume").status_code == 409


@pytest.mark.parametrize("identity", [3, 4])
def test_persistent_gate_mock_only(monkeypatch, tmp_path, identity):
    from app import config, mock_miniflux
    from app.live_miniflux import DevelopmentReader

    paths = []

    def transport(request):
        assert request.method == "GET"
        paths.append(request.url.path)
        if request.url.path == "/v1/me":
            return httpx.Response(200, json={"id": identity, "username": "dev"})
        if request.url.path == "/v1/entries":
            return httpx.Response(200, json={"total": 0, "entries": []})
        return mock_miniflux.preview_fixture(request)

    dev = DevelopmentReader(
        config.Endpoint("https://news.lawipac.com", "fixture"),
        httpx.MockTransport(transport),
    )
    monkeypatch.setattr(main, "source", dev)
    monkeypatch.setattr(main, "writer", None)
    monkeypatch.setenv("MINIFLUX_EXPECTED_USERNAME", "dev")
    monkeypatch.setenv("MINIFLUX_EXPECTED_USER_ID", "3")
    monkeypatch.setenv("READER_DATA_DIR", str(tmp_path))
    for flag in [
        "DEV_AUDIO",
        "TTS_ENABLED",
        "DEV_TRANSLATION",
        "TRANSLATION_ENABLED",
        "DEV_MANDARIN",
        "MANDARIN_ENABLED",
    ]:
        monkeypatch.setenv("READER_" + flag, "true")
    monkeypatch.delenv("READER_DEV_PREPARATION", raising=False)
    assert not main.dev_preparation_configured()
    monkeypatch.setenv("READER_DEV_PREPARATION", "true")

    async def run():
        async with main.lifespan(main.app):
            service = main.app.state.audio.preparation
            assert not paths and not service.owner
            service.schedule(
                Schedule(enabled=True, persistent=True, mode="bilingual"),
                None,
                time.time(),
            )
            if identity == 3:
                await service.cycle(time.time(), manual=True)
                assert paths == ["/v1/version", "/v1/me", "/v1/entries"]
            else:
                with pytest.raises(main.HTTPException):
                    await service.cycle(time.time(), manual=True)
                assert paths == ["/v1/version", "/v1/me"] and not service.plan.enabled

    asyncio.run(run())


def test_schedule_profile_changes(bilingual):
    c, a, _ = bilingual

    async def run():
        s = a.preparation
        for mode in ("english", "bilingual"):
            s.schedule(
                Schedule(enabled=True, persistent=True, mode=mode, cycle=1),
                None,
                time.time(),
            )
            await s.cycle(time.time(), manual=True)
            await asyncio.gather(*s.tasks.values())
        assert len(s.summary()["batches"]) == 2
        assert (
            s.db.execute("SELECT count(DISTINCT article) FROM work").fetchone()[0] == 1
        )

    c.portal.call(run)


def test_disk_full_keeps_recording(bilingual, monkeypatch):
    c, a, _ = bilingual
    batch(c)
    previous = c.post("/api/entries/1/audio").json()
    from test_audio import finish

    clip = finish(c, previous)["clip"]

    def unavailable(*args):
        raise OSError("No space")

    with monkeypatch.context() as patch:
        patch.setattr(a.cache, "publish", unavailable)
        paused = batch(c, "english", force=True, confirmed=2)
        assert paused["state"] == "paused" and "storage" in paused["reason"]
        assert finish(c, c.post("/api/entries/1/audio").json())["clip"] == clip
    c.post(API + "/" + paused["id"] + "/resume").raise_for_status()
    assert wait(c, paused["id"])["ready"] == 2


def test_queue_storage_protection(bilingual):
    c, a, _ = bilingual
    batch(c)

    def check():
        import json

        cache = a.cache
        with cache.db:
            cache.db.execute(
                "INSERT OR REPLACE INTO listening VALUES(1,?,?)",
                (
                    time.time(),
                    json.dumps({"current": 1, "rows": [{"id": 1, "state": "waiting"}]}),
                ),
            )
        cache.prune(clear=True)
        assert {r[0] for r in cache.db.execute("SELECT article FROM clips")} == {1}

    c.portal.call(check)
