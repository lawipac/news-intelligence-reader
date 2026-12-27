import asyncio
import io
import json
import time
import wave
from types import SimpleNamespace

import httpx
import pytest
from conftest import login, origin
from fastapi.testclient import TestClient

from app import main as m
from app.audio_cache import Cache, Preferences, briefing, validate


def fixture_wav():
    buf = io.BytesIO()
    with wave.open(buf, "wb") as f:
        f.setparams((1, 2, 24000, 0, "NONE", ""))
        f.writeframes(b"\1" + bytes(47999))
    return buf.getvalue()


class Fake:
    rev = "1" * 64
    identity = "2" * 64
    offline = False
    fail = False
    calls = 0
    previews = 0

    async def __call__(self, r):
        assert r.url.host == "127.0.0.1" and r.url.port == 8880
        assert not {"cookie", "authorization", "x-auth-token"}.intersection(r.headers)
        if self.offline:
            raise httpx.ConnectError("offline")
        path = r.url.path
        if path == "/v1/voices":
            return httpx.Response(200, json={"voices": ["bf_emma", "bf_alice", "af_heart"]})
        if path.endswith("revision"):
            return httpx.Response(200, json={"revision": self.rev})
        if path.endswith("preview"):
            self.previews += 1
            return httpx.Response(200, json={"identity": self.identity})
        assert path == "/v1/audio/speech"
        self.payload = json.loads(r.content)
        self.calls += 1
        await asyncio.sleep(0.05)
        return httpx.Response(
            200,
            content=b"bad" if self.fail else fixture_wav(),
            headers={"Content-Type": "audio/wav", "X-Narration-ID": self.identity},
        )


@pytest.fixture
def audio(monkeypatch, tmp_path):
    monkeypatch.setenv("READER_TTS_ENABLED", "true")
    monkeypatch.setenv("READER_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("READER_PASSWORD_HASH", m.PasswordHasher().hash("fixture"))
    m.attempts.clear()
    m.reads.clear()
    fake = Fake()
    cls = m.audio.Audio
    monkeypatch.setattr(m.audio, "Audio", lambda: cls(httpx.MockTransport(fake)))
    with TestClient(
        m.app, base_url=origin, headers={"origin": origin, "x-reader": "1"}
    ) as c:
        assert c.get("/api/audio/cache").status_code == 401
        login(c)
        item = c.get("/api/entries").json()["items"][0]
        yield c, fake, f"/api/entries/{item['id']}/audio", item


def finish(c, j):
    for _ in range(100):
        if j["state"] in ("ready", "failed"):
            return j
        time.sleep(0.01)
        j = c.get("/api/audio/jobs/" + j["id"]).json()
    raise AssertionError("job stuck")


def test_cache(audio):
    c, f, path, item = audio
    assert c.post(path, headers={"x-reader": ""}).status_code == 403
    assert c.post("/api/entries/999999/audio").status_code == 404
    first = c.post(path, json={"input": "untrusted"}).json()
    assert first["id"] == c.post(path).json()["id"]
    j = finish(c, first)
    assert item["title"] in f.payload["input"] and "untrusted" not in f.payload["input"]
    url = "/api/audio/" + j["clip"]
    r = c.get(url, headers={"Range": "bytes=0-3"})
    assert r.status_code == 206 and r.content == b"RIFF"
    assert finish(c, c.post(path).json())["hit"] and f.calls == 1
    f.rev = "3" * 64
    assert finish(c, c.post(path).json())["hit"] and f.previews == 0
    f.identity = "4" * 64
    f.rev = "5" * 64
    fresh = finish(c, c.post(path).json())
    assert fresh["clip"] == j["clip"] and f.calls == 1
    assert c.get(url).is_success
    assert c.delete("/api/audio/cache").json()["count"] == 1
    assert c.post("/api/auth/logout").is_success
    assert c.get(url).status_code == 401


def test_failure(audio):
    c, f, path, _ = audio
    original = finish(c, c.post(path).json())["clip"]
    f.fail = True
    failed = finish(c, c.post(path + "/regenerate").json())
    assert failed["state"] == "failed" and failed["previous"] == original
    f.offline = True
    j = finish(c, c.post(path).json())
    assert j["hit"] and j["clip"] == original
    f.offline = f.fail = False
    assert finish(c, c.post(path + "/regenerate").json())["clip"] != original
    assert f.calls == 3


def test_preferences(audio):
    c, f, path, item = audio
    url = "/api/audio/preferences"
    assert c.put(url, json={"mix": "af_heart"}).status_code == 422
    assert c.put(url, json={"voice": "bad"}).status_code == 422
    assert c.put(url, json={"headline": True, "speed": 0.95}).is_success
    finish(c, c.post(path).json())
    assert f.payload["input"] == item["title"] and f.payload["speed"] == 0.95
    assert (
        c.post("/api/audio/status", json={"ids": [item["id"]]}).json()[str(item["id"])]
        == "cached"
    )


def test_storage(tmp_path):
    item = SimpleNamespace(id=2, title="Example", excerpt="Example. New details.")
    c = Cache(tmp_path)
    key, q, _ = briefing(item, c.p)
    assert q["input"] == "Example.\nNew details."
    uid = c.publish(2, key, q, "id", "revision", fixture_wav())
    c.save(Preferences(speed=0.95))
    c.db.close()
    (c.folder / ("a" * 32 + ".part")).touch()
    c = Cache(tmp_path)
    assert c.p.speed == 0.95 and not list(c.folder.glob("*.part"))
    assert c.valid(c.get(uid))
    c.path(c.get(uid)).write_bytes(b"bad")
    assert not c.valid(c.get(uid))
    c.prune(clear=True)
    assert c.stats()["count"] == 0
    c.db.close()
    with pytest.raises(ValueError):
        validate(fixture_wav()[:-2])


def test_off(client):
    login(client)
    assert client.get("/api/audio/preferences").status_code == 404


def test_sample_launcher(monkeypatch):
    import sample_audio

    env = dict(
        sample_audio.os.environ,
        READER_PASSWORD_HASH="test-only",
        READER_ENABLE_LIVE_READS="true",
        READER_ALLOW_LIVE_WRITES="true",
        READER_WRITE_MODE="interactive",
    )
    monkeypatch.setattr(sample_audio.os, "environ", env)
    sample_audio.configure()
    assert env["READER_TTS_ENABLED"] == "true"
    assert m.config.live_endpoint() is None
    assert m.write_policy.configured(None) is None
    assert not m.config.preview()


def test_queue_timeout_and_recovery(tmp_path, monkeypatch):
    from app.audio import Audio

    monkeypatch.setenv("READER_DATA_DIR", str(tmp_path))

    async def simulate():
        a = Audio(httpx.MockTransport(Fake()))
        try:
            a.timeout = 0.02
            item = SimpleNamespace(id=1, title="Example", excerpt="English text.")
            j = a.submit(item, False)
            await asyncio.gather(*a.pending.values())
            assert j["state"] == "failed" and not a.pending
            a.timeout = 5
            j = a.submit(item, False)
            await asyncio.gather(*a.pending.values())
            assert j["state"] == "ready"
            a.cache.leases.clear()
            with a.cache.db:
                a.cache.db.execute("UPDATE clips SET used=0")
            a.cache.prune()
            assert a.cache.stats()["count"] == 1
        finally:
            await a.close()

    asyncio.run(simulate())


def test_mixed_sample():
    item = SimpleNamespace(
        id=49,
        title="Sydney and Life weekly briefing \u00b7 Edition 6",
        excerpt="\u6089\u5c3c\u7684\u6e05\u6668 \u00b7 Fishing boats pass the old wharf as the first ferry rounds the headland. From the sample archive \u00b7 Issue 49. This synthetic feed ends here.",
    )
    _key, q, _ = briefing(item, Preferences())
    assert (
        q["input"]
        == item.title
        + ".\nFishing boats pass the old wharf as the first ferry rounds the headland. From the sample archive \u00b7 Issue 49. This synthetic feed ends here."
    )
    assert item.excerpt.startswith("\u6089")
    item.title = "\u6089\u5c3c"
    item.excerpt = "Ren\u00e9e visited S\u00e3o Paulo."
    assert briefing(item, Preferences())[1]["input"] == item.excerpt
    item.excerpt = "\u6089\u5c3c"
    assert not briefing(item, Preferences())[1]["input"]


@pytest.mark.parametrize("account,enabled", [(1, True), (3, False), (3, True)])
def test_dev_audio_authorization(client, monkeypatch, account, enabled):
    from app import config, mock_miniflux
    from app.live_miniflux import DevelopmentReader

    def handler(req):
        assert req.method == "GET"
        if req.url.path == "/v1/me":
            return httpx.Response(200, json={"username": "dev", "id": account})
        return mock_miniflux.preview_fixture(req)

    reader = DevelopmentReader(
        config.Endpoint("https://news.lawipac.com", "mock-only"),
        httpx.MockTransport(handler),
    )
    monkeypatch.setattr(m, "source", reader)
    for name, value in {
        "READER_TTS_ENABLED": "true",
        "READER_DEV_AUDIO": str(enabled),
        "MINIFLUX_EXPECTED_USERNAME": "dev",
        "MINIFLUX_EXPECTED_USER_ID": "3",
    }.items():
        monkeypatch.setenv(name, value)
    fake = Fake()
    cls = m.audio.Audio
    monkeypatch.setattr(
        m.audio, "Audio", lambda **options: cls(httpx.MockTransport(fake), **options)
    )
    login(client)
    assert client.get("/api/audio/cache").status_code == 403
    assert client.get("/api/preparation").status_code == 403
    info = client.get("/api/connection").json()
    if account != 3 or not enabled:
        assert client.get("/api/preparation").status_code == 404
        assert (
            not info.get("audio") and client.get("/api/audio/cache").status_code == 404
        )
        return
    assert info["audio"]
    assert m.current_audio().cache.folder.name == "news-lawipac-dev-3-v1"
    item = client.get("/api/entries").json()["items"][0]
    job = finish(client, client.post(f"/api/entries/{item['id']}/audio").json())
    url = "/api/audio/" + job["clip"]
    assert not client.get("/api/preparation").json()["armed"]
    batch = client.post("/api/preparation", json={"ids": [item["id"]]}).json()["id"]
    assert wait_batch(client, batch)["cached"] == 1
    assert client.put(
        "/api/preparation/schedule", json={"enabled": True, "cycle": 1}
    ).is_success
    service = m.current_audio().preparation
    client.portal.call(service.cycle, service.due + 1)
    scheduled = next(
        row
        for row in client.get("/api/preparation").json()["batches"]
        if row["priority"] == 4
    )
    assert wait_batch(client, scheduled["id"])["ready"] == 1
    assert client.get(url).status_code == 200
    client.post("/api/auth/logout")
    login(client)
    assert client.get(url).status_code == 403
    assert client.get("/api/connection").json()["audio"]
    assert client.get(url).status_code == 200
    assert not client.get("/api/preparation").json()["armed"]
    reader.account_id = 1
    assert client.get("/api/preparation").status_code == 404
    assert client.get(url).status_code == 404


def test_snapshot_and_recovery(audio):
    c, fake, _, item = audio
    url = "/api/listening/"
    snap = c.get(url + "snapshot?view=all").json()
    assert len(snap["rows"]) == 49 and not snap["partial"] and not fake.calls
    assert all(set(row) == {"id", "title"} for row in snap["rows"])
    assert c.get(url + "snapshot?view=all&category=0").status_code == 422
    assert c.put(
        "/api/audio/preferences", json={"queue_limit": 3, "gap_ms": 0}
    ).is_success
    limited = c.get(url + "snapshot?view=all").json()
    assert limited["partial"] and len(limited["rows"]) == 3
    progress = {
        "rows": [{"id": item["id"]}],
        "current": item["id"],
        "position": 2.1,
        "listened": 3,
    }
    assert (
        c.put(url + "session", json=progress, headers={"x-reader": ""}).status_code
        == 403
    )
    assert c.put(url + "session", json=progress).is_success
    assert c.get(url + "session").json()["queue"]["position"] == 2.1
    assert c.get(url + "resolve/" + str(item["id"])).is_success
    assert (
        c.put(
            url + "session", json={**progress, "rows": progress["rows"] * 2}
        ).status_code
        == 422
    )
    assert (
        c.put(
            url + "session",
            json={**progress, "rows": [{"id": 55555}], "current": 55555},
        ).status_code
        == 409
    )
    assert not fake.calls


def test_queue_expiry_and_cache(tmp_path):
    from app.listening import restore

    cache = Cache(tmp_path)
    with cache.db:
        cache.db.execute("INSERT INTO listening VALUES(1,0,'{}')")
    assert restore(cache.db) is None
    item = SimpleNamespace(id=1, title="Test title", excerpt="Example text")
    assert briefing(item, Preferences()) == briefing(
        item, Preferences(gap_ms=100, reverse=True, queue_limit=30)
    )
    cache.db.close()


def test_cached_play_returns_without_polling(audio):
    c, provider, path, _ = audio
    first = finish(c, c.post(path).json())
    result = c.post(path).json()
    assert result["state"] == "ready"
    assert result["clip"] == first["clip"] and provider.calls == 1


def wait_batch(c, b, state="done"):
    for _ in range(180):
        rows = c.get("/api/preparation").json()["batches"]
        row = next(r for r in rows if r["id"] == b)
        if row["state"] == state:
            return row
        time.sleep(0.015)
    raise AssertionError(row)


def test_preserve_and_replace(audio):
    c, f, path, item = audio
    url = "/api/preparation"
    ids = [item["id"]] * 2
    first = finish(c, c.post(path).json())
    assert c.put(
        "/api/audio/preferences", json={"voice": "bf_emma", "speed": 0.95}
    ).is_success
    f.offline = True
    assert finish(c, c.post(path).json())["clip"] == first["clip"]
    row = c.post("/api/audio/metadata", json={"ids": ids}).json()[str(ids[0])]
    assert row["voice"] == "bf_alice"
    batch = c.post(url, json={"ids": ids}).json()["id"]
    assert wait_batch(c, batch)["cached"] == 1
    assert c.post(url, json={"ids": ids, "force": True}).status_code == 422
    f.offline = False
    f.fail = True
    batch = c.post(url, json={"ids": ids, "force": True, "confirmed": 1}).json()["id"]
    assert wait_batch(c, batch)["failed"] == 1
    assert finish(c, c.post(path).json())["clip"] == first["clip"]
    f.fail = False
    assert c.post(f"{url}/{batch}/retry").is_success
    assert wait_batch(c, batch)["ready"] == 1
    assert finish(c, c.post(path).json())["clip"] != first["clip"]
    assert f.payload["voice"] == "bf_emma" and f.calls == 3


def test_batch_controls(audio):
    c, f, _, _ = audio
    ids = [i["id"] for i in c.get("/api/entries").json()["items"][:8]]
    url = "/api/preparation"
    assert c.post(url, json={"ids": [999999]}).status_code == 409
    b = c.post(url, json={"ids": ids}).json()["id"]
    assert c.put("/api/audio/preferences", json={"speed": 0.95}).is_success
    assert "settings" in wait_batch(c, b, "paused")["reason"]
    time.sleep(0.12)
    assert f.calls <= 1
    assert c.post(f"{url}/{b}/resume").is_success
    assert c.post(f"{url}/{b}/cancel").is_success
    assert wait_batch(c, b, "cancelled")["remaining"] >= 6
    assert c.post(f"{url}/{b}/resume").status_code == 409
    assert (
        c.put(url + "/schedule", json={"enabled": True, "cycle": 51}).status_code == 422
    )
    assert not c.get(url).json()["armed"]
    assert c.put(url + "/schedule", json={"enabled": True}).is_success
    assert c.get(url).json()["armed"]
    assert c.post("/api/auth/logout").is_success
    assert c.get(url).status_code == 401


def test_synthetic_schedule_and_restart(monkeypatch, tmp_path):
    from app.audio import Audio
    from app.preparation import Schedule, Selection

    monkeypatch.setenv("READER_DATA_DIR", str(tmp_path))
    fake = Fake()

    async def simulate():
        a = Audio(httpx.MockTransport(fake))
        s = a.preparation
        s.bind(m.mf.SampleReader(), lambda k: k == "active")
        # Both cycles must fall on the same local day for the daily cap.
        from datetime import datetime

        now = datetime.fromtimestamp(time.time()).replace(hour=12).timestamp()
        await s.cycle(now)
        assert not s.summary()["batches"]
        s.schedule(
            Schedule(enabled=True, view="union", cycle=2, daily=2), "active", now - 901
        )
        await s.cycle(now)
        await asyncio.gather(*s.tasks.values())
        assert fake.calls == 2
        await s.cycle(now + 901)
        assert len(s.summary()["batches"]) == 1
        b = s.create(Selection(ids=list(a.items)[:5]), "active")
        await a.close()
        a = Audio(httpx.MockTransport(fake))
        try:
            s = a.preparation
            s.bind(m.mf.SampleReader(), lambda k: k == "active")
            assert s.get(b)["state"] == "paused" and not s.summary()["armed"]
            s.control(b, "resume", "expired")
            await s.tasks[b]
            assert s.get(b)["state"] == "paused"
            s.control(b, "resume", "active")
            await s.tasks[b]
            assert s.get(b)["state"] == "done" and fake.calls == 5
        finally:
            await a.close()

    asyncio.run(simulate())


def test_priority_and_cached_bypass(monkeypatch, tmp_path):
    from app.audio import Audio

    monkeypatch.setenv("READER_DATA_DIR", str(tmp_path))
    fake = Fake()
    order = []

    async def record(r):
        if r.url.path.endswith("speech"):
            order.append(json.loads(r.content)["input"])
        return await fake(r)

    async def simulate():
        a = Audio(httpx.MockTransport(record))
        rows = [
            SimpleNamespace(id=i, title="Synthetic " + str(i), excerpt="")
            for i in range(5)
        ]
        try:
            a.submit(rows[0], False)
            await asyncio.gather(*a.pending.values())
            a.submit(rows[1], False, 3)
            await asyncio.sleep(0.01)
            a.submit(rows[2], False, 4)
            shared = a.submit(rows[3], False, 3)
            a.submit(rows[4], False, 2)
            assert shared is a.submit(rows[3], False)
            rows[0].title = "Edited headline"
            hit = a.submit(rows[0], False)
            await a.pending[hit["signature"]]
            assert hit["hit"] and len(order) == 2
            await asyncio.gather(*a.pending.values())
            assert order == ["Synthetic " + str(i) for i in (0, 1, 3, 4, 2)]
        finally:
            await a.close()

    asyncio.run(simulate())


def test_storage_pressure_and_legacy(tmp_path):
    from app.audio_cache import digest

    c = Cache(tmp_path)
    item = SimpleNamespace(id=1, title="Legacy", excerpt="Test")
    key, q, _ = briefing(item, Preferences(headline=True))
    old = digest(json.dumps([1, True, q], sort_keys=True).encode())
    uid = c.publish(1, old, q, "id", "revision", fixture_wav())
    c.adopt(item)
    assert c.lookup(key)["id"] == uid
    c.pin(uid)
    second = c.publish(2, "en:briefing:2", q, "id", "revision", fixture_wav())
    with c.db:
        c.db.execute("UPDATE clips SET bytes=490000000")
    c.save(Preferences(gb=1))
    assert c.get(uid) and not c.get(second)
    c.db.close()


def test_audio_contract_diagnostics_and_cache_outage(audio, monkeypatch):
    c, f, path, item = audio
    data = c.get("/api/auth/session").json()
    assert data["api_version"] == 2 and data["capabilities"]["audio_preparation"]
    job = finish(c, c.post(path).json())
    f.offline = True
    assert c.get("/api/audio/system").json() == {"ready": False}
    assert finish(c, c.post(path).json())["clip"] == job["clip"]
    import shutil

    def unavailable(_):
        raise OSError("private path")

    monkeypatch.setattr(shutil, "disk_usage", unavailable)
    result = c.get("/api/audio/diagnostics")
    d = result.json()
    assert d["free_bytes"] is None and d["pending"] == d["active_batches"] == 0
    assert d["metrics"]["hit"]["count"] == 1 and d["voice"] == "bf_alice"
    assert item["title"] not in result.text and "private path" not in result.text
    c.post("/api/auth/logout")
    assert c.get("/api/audio/diagnostics").status_code == 401


def test_storage_failure_and_repair(audio, monkeypatch):
    import shutil

    c, _f, path, _ = audio
    old = finish(c, c.post(path).json())["clip"]
    with monkeypatch.context() as fault:
        fault.setattr(shutil, "disk_usage", lambda _: SimpleNamespace(free=1))
        failed = finish(c, c.post(path + "/regenerate").json())
        assert failed["state"] == "failed" and failed["previous"] == old
    assert finish(c, c.post(path).json())["clip"] == old
    cache = m.current_audio().cache
    file = cache.folder / (old + ".wav")
    file.write_bytes(b"x" * file.stat().st_size)
    assert c.get("/api/audio/" + old).status_code == 404
    fixed = finish(c, c.post(path).json())
    assert fixed["clip"] != old and not fixed["hit"]
    (cache.folder / (fixed["clip"] + ".wav")).unlink()
    assert not finish(c, c.post(path).json())["hit"]
    assert not list(cache.folder.glob("*.part"))


@pytest.mark.parametrize("size", [10, 50, 100, 500])
def test_queue_scale(audio, monkeypatch, size):
    from app import mock_miniflux as samples

    c, f, _, _ = audio
    rows = [
        dict(
            samples.initial[0],
            id=i + 1,
            status="unread",
            title=f"Report number {i + 1}",
        )
        for i in range(size)
    ]
    monkeypatch.setattr(samples, "initial", rows)
    snapshot = c.get("/api/listening/snapshot?view=unread").json()
    assert not snapshot["partial"] and len(snapshot["rows"]) == size
    ids = [r["id"] for r in snapshot["rows"]]
    assert ids == list(range(1, size + 1))
    saved = {
        "rows": [{"id": i, "state": "waiting"} for i in ids],
        "current": size,
        "position": 1,
        "listened": 10,
    }
    assert c.put("/api/listening/session", json=saved).is_success
    assert c.get("/api/listening/session").json()["queue"]["rows"] == saved["rows"]
    assert f.calls == 0


def test_competing_batches_and_lost_play_response(audio):
    c, f, path, item = audio
    ids = [item["id"]]
    payload = {"ids": ids}
    first = c.post("/api/preparation", json=payload).json()["id"]
    second = c.post("/api/preparation", json=payload).json()["id"]
    c.post(path)  # simulate losing the reply
    replay = finish(c, c.post(path).json())
    assert wait_batch(c, first)["failed"] == wait_batch(c, second)["failed"] == 0
    assert replay["state"] == "ready" and f.calls == 1
    assert c.get("/api/audio/diagnostics").json()["pending"] == 0


def test_reconcile_interrupted_publication(tmp_path, monkeypatch):
    from app.audio import Audio
    from app.preparation import Selection

    monkeypatch.setenv("READER_DATA_DIR", str(tmp_path))

    async def simulate():
        a = Audio(httpx.MockTransport(Fake()))
        item = SimpleNamespace(
            id=1, title="Trial", excerpt="The new bridge opened today."
        )
        a.remember([item])
        b = a.preparation.create(Selection(ids=[1]), "owner")
        with a.cache.db:
            a.cache.db.execute(
                "UPDATE work SET state='working',lease=?", (time.time() + 120,)
            )
        key, q, _ = briefing(item, a.cache.p)
        a.cache.publish(1, key, q, "id", "rev", fixture_wav())
        await a.close()
        a = Audio(httpx.MockTransport(Fake()))
        try:
            assert a.preparation.get(b)["state"] == "done"
            assert a.preparation.summary()["batches"][0]["ready"] == 1
            assert a.cache.stats()["count"] == 1
        finally:
            await a.close()

    asyncio.run(simulate())


def test_range_lease_coalesces_disk_updates(tmp_path):
    c = Cache(tmp_path)
    try:
        item = SimpleNamespace(
            id=1, title="Morning news", excerpt="The wind has dropped."
        )
        sig, q, _ = briefing(item, c.p)
        uid = c.publish(1, sig, q, "id", "rev", fixture_wav())
        c.pin(uid)
        writes = c.db.total_changes
        c.leases[uid] -= 1
        expires = c.leases[uid]
        c.pin(uid)
        assert c.leases[uid] > expires and c.db.total_changes == writes
        c.leases[uid] -= 10
        c.pin(uid)
        assert c.db.total_changes == writes + 1
    finally:
        c.db.close()
