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
            return httpx.Response(200, json={"voices": ["bf_emma", "af_heart"]})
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
    assert finish(c, c.post(path).json())["hit"] and f.previews == 1
    f.identity = "4" * 64
    f.rev = "5" * 64
    fresh = finish(c, c.post(path).json())
    assert fresh["clip"] != j["clip"] and f.calls == 2
    assert c.get(url).is_success
    assert c.delete("/api/audio/cache").json()["count"] == 2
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
    assert j["offline"] and j["clip"] == original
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
            assert not a.cache.stats()["count"]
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
    info = client.get("/api/connection").json()
    if account != 3 or not enabled:
        assert (
            not info.get("audio") and client.get("/api/audio/cache").status_code == 404
        )
        return
    assert info["audio"]
    assert m.current_audio().cache.folder.name == "news-lawipac-dev-3-v1"
    item = client.get("/api/entries").json()["items"][0]
    job = finish(client, client.post(f"/api/entries/{item['id']}/audio").json())
    url = "/api/audio/" + job["clip"]
    assert client.get(url).status_code == 200
    client.post("/api/auth/logout")
    login(client)
    assert client.get(url).status_code == 403
    assert client.get("/api/connection").json()["audio"]
    assert client.get(url).status_code == 200
    reader.account_id = 1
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
