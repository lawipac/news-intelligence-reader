import pytest

from app import deployment
from app.config import Endpoint


def test_private_endpoint(monkeypatch):
    monkeypatch.delenv("READER_PROFILE", raising=False)
    with pytest.raises(ValueError):
        Endpoint(deployment.INTERNAL, "test")
    monkeypatch.setenv("READER_PROFILE", "container")
    monkeypatch.setenv("READER_PUBLIC_URL", "https://reader.invalid")
    for address in (
        "http://miniflux:8081",
        "http://miniflux:8080/",
        "https://reader.invalid",
        "https://user:pass@host",
        "https://other.invalid/secret",
    ):
        monkeypatch.setenv("MINIFLUX_URL", address)
        with pytest.raises(ValueError):
            deployment.upstream()
    for value in (
        "http://127.0.0.1:8880",
        "http://169.254.169.254:8880",
        "http://8.8.8.8:8880",
        "http://10.0.0.1:8880?secret",
    ):
        monkeypatch.setenv("READER_KOKORO_BASE_URL", value)
        with pytest.raises(ValueError):
            deployment.studio("KOKORO")


@pytest.mark.anyio
async def test_deferred(monkeypatch):
    monkeypatch.setenv("READER_PROFILE", "container")
    states = iter(["Unavailable", "Timed out", "Available"])

    async def check(*args):
        return {"state": next(states)}

    async def tick(delay):
        assert delay == 5

    monkeypatch.setattr(deployment.studio_status, "probe", check)
    monkeypatch.setattr(deployment.asyncio, "sleep", tick)
    events = []
    assert await deployment.wait_available(
        "text", None, None, lambda: True, events.append
    )
    assert events == ["Waiting for Translation Studio"] * 2
    assert not await deployment.wait_available(
        "text", None, None, lambda: False, events.append
    )


@pytest.mark.anyio
@pytest.mark.parametrize("asset", ["en", "text", "zh"])
async def test_waiting_stage_resumes_after_outage(asset, monkeypatch):
    import sqlite3
    from types import SimpleNamespace

    from fastapi import HTTPException

    from app.asset_work import AssetWork

    monkeypatch.setenv("READER_PROFILE", "container")
    db = sqlite3.connect(":memory:")
    db.executescript("""
        create table stages(batch,article,asset,state,attempts,error,elapsed);
        insert into stages values(1,2,'text','ready',0,null,null);
        insert into stages values(1,2,'en','waiting',0,null,null);
        insert into stages values(1,2,'zh','waiting',0,null,null);
    """)

    def state():
        return db.execute(
            "select state from stages where asset=?", (asset,)
        ).fetchone()[0]

    probes = []
    calls = []

    async def probe(*args):
        probes.append(state())
        return {"state": "Unavailable" if len(probes) == 1 else "Available"}

    async def sleep(delay):
        assert delay in (2, 5, 8)

    async def generate(*args):
        calls.append(state())
        if len(calls) <= 3:
            raise HTTPException(503, "offline")
        return False

    monkeypatch.setattr(deployment.studio_status, "probe", probe)
    monkeypatch.setattr(deployment.asyncio, "sleep", sleep)
    work = AssetWork()
    work.db = db
    work.a = SimpleNamespace(
        items={2: object()}, worker=SimpleNamespace(record=lambda *_: 2), backoff=0
    )
    work.translations = None
    work.allowed = lambda *_: True
    work.generate_asset = generate
    await work.step(1, "synthetic", {"article": 2, "asset": asset}, 3, False)
    assert probes == ["working", "waiting"]
    assert calls == ["working"] * 4
    assert state() == "ready"
    db.close()
