import json

import httpx
import pytest
from conftest import login, origin
from fastapi.testclient import TestClient
from test_audio import Fake, finish, fixture_wav
from test_translation import response

from app import main as m
from app.audio_cache import Cache
from app.mandarin import Preferences, briefing


@pytest.mark.parametrize(
    "title,excerpt,headline,expected",
    [
        ("标题", "新闻", False, "标题。——新闻"),
        ("标题？", " 新闻 ", False, "标题？——新闻"),
        ("标题", "新闻", True, "标题"),
        ("标题", " ", False, "标题"),
    ],
)
def test_mandarin_title_pause(title, excerpt, headline, expected):
    state = {
        "source": "fixture",
        "active": {"id": 1, "title": title, "excerpt": excerpt},
    }
    _, request, _ = briefing(1, state, Preferences(headline=headline))
    assert request["input"] == expected


@pytest.fixture
def bilingual(monkeypatch, tmp_path):
    key = tmp_path / "key"
    key.write_text("x" * 40)
    for flag in ["TTS_ENABLED", "TRANSLATION_ENABLED", "MANDARIN_ENABLED"]:
        monkeypatch.setenv("READER_" + flag, "true")
    for flag in ["TRANSLATION", "MANDARIN"]:
        monkeypatch.setenv("READER_" + flag + "_KEY_FILE", str(key))
    monkeypatch.setenv("READER_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("READER_PASSWORD_HASH", m.PasswordHasher().hash("fixture"))
    english = Fake()
    cls = m.audio.Audio
    calls = []

    def mock(r):
        assert r.headers["Authorization"] == "Bearer " + "x" * 40
        calls.append(r.url.path)
        if r.url.path.endswith("revision"):
            return httpx.Response(200, json={"revision": "f" * 64})
        if r.url.path.endswith("translate"):
            return response()
        assert json.loads(r.content)["input"] == "标题。——新闻"
        return httpx.Response(
            200,
            content=fixture_wav(),
            headers={"Content-Type": "audio/wav", "X-Narration-ID": "2" * 64},
        )

    monkeypatch.setattr(m.audio, "Audio", lambda: cls(httpx.MockTransport(english)))
    with TestClient(
        m.app, base_url=origin, headers={"origin": origin, "x-reader": "1"}
    ) as c:
        assert c.post("/api/mandarin/1/play").status_code == 401
        a = m.app.state.audio
        monkeypatch.setattr(a.zh.http, "_transport", httpx.MockTransport(mock))
        login(c)
        assert c.get("/api/auth/session").json()["mandarin"]
        c.get("/api/entries?view=all")
        monkeypatch.setattr(
            m.app.state.translation.client, "_transport", httpx.MockTransport(mock)
        )
        yield c, a, calls


def test_restore_and_regeneration(bilingual):
    c, _a, calls = bilingual

    def run(action="play"):
        return finish(c, c.post("/api/mandarin/1/" + action).json())

    old = run()["clip"]
    assert calls == ["/v1/translate", "/v1/revision", "/v1/synthesize"]
    assert c.put("/api/audio/preferences", json={"zh_voice": "zf_xiaoyi"}).is_success
    assert run()["clip"] == old and len(calls) == 3
    prev = c.get("/api/translation/1").json()
    c.post(
        "/api/translation/1", json={"force": True, "source": prev["source"]}
    ).raise_for_status()
    assert run()["clip"] != old
    assert c.get("/api/mandarin/storage").json()["previous"] > 0
    c.put(
        "/api/translation/1",
        json={
            "action": "restore",
            "version": prev["active"]["id"],
            "source": prev["source"],
        },
    ).raise_for_status()
    assert run()["clip"] == old
    assert run("regenerate")["clip"] != old
    assert c.get("/api/audio/" + old).is_success
    assert c.post("/api/mandarin/9999/play").status_code == 404


def test_offline_cache_and_invalid_replacement(bilingual, monkeypatch):
    c, a, _calls = bilingual
    url = "/api/mandarin/1/"
    first = finish(c, c.post(url + "play").json())
    monkeypatch.setattr(
        a.zh.http, "_transport", httpx.MockTransport(lambda r: httpx.Response(503))
    )
    assert finish(c, c.post(url + "regenerate").json())["state"] == "failed"
    assert c.post(url + "play").json()["clip"] == first["clip"]
    assert c.put("/api/audio/preferences", json={"zh_voice": "bad"}).status_code == 422
    assert finish(c, c.post("/api/entries/1/audio").json())["state"] == "ready"


def test_mandarin_disabled(client):
    login(client)
    assert client.get("/api/mandarin/system").status_code == 404


def test_no_adoption_or_cross_language_deletion(tmp_path):
    c = Cache(tmp_path)
    for lang in ["en", "zh"]:
        c.publish(
            1,
            lang + ":1",
            {"input": "x", "voice": "zm_yunyang"},
            "id",
            "rev",
            fixture_wav(),
        )
    from types import SimpleNamespace

    c.adopt(SimpleNamespace(id=1))
    assert c.lookup("zh:1")
    c.prune(clear=True, language="zh")
    assert c.lookup("en:1") and not c.lookup("zh:1")
    c.db.close()


def test_dev_mandarin_verification_requires_read_only_verified_account(monkeypatch):
    import asyncio

    from app.config import Endpoint
    from app.live_miniflux import DevelopmentReader

    dev = DevelopmentReader(
        Endpoint("https://news.lawipac.com", "fixture"),
        httpx.MockTransport(lambda req: pytest.fail("Unexpected request")),
    )
    monkeypatch.setattr(m, "source", dev)
    monkeypatch.setattr(m, "writer", None)
    monkeypatch.setenv("MINIFLUX_EXPECTED_USERNAME", "dev")
    monkeypatch.setenv("MINIFLUX_EXPECTED_USER_ID", "3")
    for flag in (
        "TTS_ENABLED",
        "DEV_AUDIO",
        "TRANSLATION_ENABLED",
        "DEV_TRANSLATION",
        "MANDARIN_ENABLED",
        "VERIFY_DEV_MANDARIN",
        "READ_ONLY",
    ):
        monkeypatch.setenv("READER_" + flag, "true")
    assert not m.mandarin_enabled()
    dev.account_id = 1
    assert not m.mandarin_enabled()
    dev.account_id = 3
    assert m.mandarin_enabled()
    assert "mandarin" not in m.session_info()
    for flag in ("VERIFY_DEV_MANDARIN", "DEV_AUDIO", "DEV_TRANSLATION", "READ_ONLY"):
        with monkeypatch.context() as patch:
            patch.setenv("READER_" + flag, "false")
            assert not m.mandarin_enabled()
    monkeypatch.setattr(m, "writer", object())
    assert not m.mandarin_enabled()
    asyncio.run(dev.close())


def test_persistent_mandarin_requires_dev_and_verified_session(monkeypatch):
    import asyncio

    from app.config import Endpoint
    from app.live_miniflux import DevelopmentReader
    from app.miniflux_writer import Writer
    from app.write_policy import Policy

    dev = DevelopmentReader(
        Endpoint("https://news.lawipac.com", "fixture"),
        httpx.MockTransport(lambda req: pytest.fail("Unexpected request")),
    )
    monkeypatch.setattr(m, "source", dev)
    monkeypatch.setattr(m, "writer", Writer(dev, Policy("interactive", 3)))
    monkeypatch.setenv("MINIFLUX_EXPECTED_USERNAME", "dev")
    monkeypatch.setenv("MINIFLUX_EXPECTED_USER_ID", "3")
    monkeypatch.setenv("READER_VERIFY_DEV_MANDARIN", "false")
    flags = (
        "TTS_ENABLED",
        "DEV_AUDIO",
        "TRANSLATION_ENABLED",
        "DEV_TRANSLATION",
        "MANDARIN_ENABLED",
        "DEV_MANDARIN",
    )
    for flag in flags:
        monkeypatch.setenv("READER_" + flag, "true")
    assert not m.mandarin_enabled()
    dev.account_id = 3
    assert m.mandarin_enabled()
    assert "mandarin" not in m.session_info()
    with pytest.raises(m.HTTPException) as exc:
        asyncio.run(m.authorize_audio(m.Request({"type": "http", "headers": []})))
    assert exc.value.status_code == 401
    for flag in flags:
        with monkeypatch.context() as patch:
            patch.delenv("READER_" + flag)
            assert not m.mandarin_enabled()
    for policy in [Policy("verification", 3, 1), Policy("interactive", 4)]:
        monkeypatch.setattr(m, "writer", Writer(dev, policy))
        assert not m.mandarin_enabled()
    monkeypatch.setattr(m, "writer", None)
    assert m.mandarin_enabled()
    dev.account_id = 4
    assert not m.mandarin_enabled()
    asyncio.run(dev.close())


def test_melo_default_and_explicit_yunyang(tmp_path):
    c = Cache(tmp_path, keep_active=True)
    assert c.p.zh_provider == "default" and c.p.zh_voice == "ZH"
    with c.db:
        c.db.execute(
            "INSERT INTO prefs VALUES(1,?)",
            (Preferences(zh_provider="ko", voice="bm_daniel").model_dump_json(),),
        )
    c.db.close()
    c = Cache(tmp_path, keep_active=True)
    assert c.p.zh_provider == "default" and c.p.voice == "bm_daniel"
    c.save(Preferences(zh_provider="ko"))
    c.db.close()
    c = Cache(tmp_path, keep_active=True)
    assert c.p.zh_provider == "ko" and c.p.zh_voice == "zm_yunyang"
    c.save(Preferences())
    c.db.close()
    c = Cache(tmp_path, keep_active=True)
    assert c.p.zh_provider == "default" and c.p.voice == "bf_alice"
    c.db.close()
