import hashlib

import httpx
import pytest
from test_bilingual_preparation import batch
from test_mandarin import bilingual as bilingual  # noqa: PLC0414


@pytest.mark.parametrize(
    "code, expected",
    [(401, "Check credentials"), (404, "Check compatibility"), (503, "Unavailable")],
)
def test_status_isolated(bilingual, monkeypatch, code, expected):
    client, a, _ = bilingual

    def fake(req):
        assert req.method == "GET"
        if req.url.port == 8882:
            return httpx.Response(code, json={"detail": "sensitive input"})
        if req.url.port == 8881:
            raise httpx.ReadTimeout("sensitive input")
        return httpx.Response(
            200,
            json={
                "voices": 28,
                "sample_rate": 24000,
                "device": "cuda",
                "revision": "a" * 64,
                "secret": "sensitive input",
            },
        )

    for http in (a.http, a.zh.http, a.preparation.translations.client):
        monkeypatch.setattr(http, "_transport", httpx.MockTransport(fake))
    res = client.get("/api/preparation/status")
    assert "sensitive" not in res.text
    assert [r["state"] for r in res.json()] == ["Available", "Timed out", expected]


def test_report_and_integrity(bilingual):
    c, a, calls = bilingual
    batch(c)

    def hashes():
        return {
            f.name: hashlib.sha256(f.read_bytes()).digest()
            for f in a.cache.folder.glob("*.wav")
        }

    before = hashes()
    assert len(before) == 4
    a.cache.p.voice = "bm_daniel"
    a.cache.p.zh_provider = "ko"
    a.cache.p.zh_voice = "zf_xiaoyi"
    a.cache.p.speed = 0.9
    n = len(calls)
    assert batch(c)["cached"] == 2
    assert hashes() == before and len(calls) == n
    result = c.post("/api/preparation/report", json={"ids": [1, 1, 2]}).json()
    assert len(result) == 2 and all(
        r["en"] and r["zh"] and not r["failed"] for r in result
    )
    assert c.post("/api/preparation/report", json={"ids": [999999]}).status_code == 409


def test_voice_samples(tmp_path, monkeypatch):
    import asyncio

    from test_audio import fixture_wav

    from app import voice_review as review
    from sample_acceptance import corpus

    assert len({row["text"] for row in review.SAMPLES}) == 100
    assert (
        review.Draft(rules={"AI": "first", "OpenAI": "second"}).apply("OpenAI ai")
        == "second ai"
    )
    assert review.Draft().apply("Volume IX") == "Volume nine"
    calls = []

    async def render(self, q):
        assert q["voice"] == "zm_yunyang"
        calls.append(q["input"])
        return "", "", fixture_wav()

    monkeypatch.setattr("app.mandarin.Provider.render", render)
    asyncio.run(corpus(tmp_path))
    asyncio.run(corpus(tmp_path))
    assert len(calls) == 100


def test_cookie_isolation():
    from fastapi import FastAPI, Request, Response
    from fastapi.testclient import TestClient

    from sample_acceptance import isolated_cookie

    app = FastAPI()

    @app.get("/")
    def session(request: Request, response: Response):
        response.set_cookie("reader", "new", httponly=True)
        return request.cookies

    c = TestClient(isolated_cookie(app))
    res = c.get("/", headers={"cookie": "reader=dev; reader_3f=sample"})
    assert res.json() == {"reader": "sample"}
    assert res.cookies["reader_3f"] == "new" and "reader" not in res.cookies
    assert c.get("/", headers={"cookie": "reader=dev"}).json() == {}


def test_failed_items_in_scope(bilingual, monkeypatch):
    c, a, _ = bilingual
    with monkeypatch.context() as patch:
        patch.setattr(
            a.preparation.translations.client,
            "_transport",
            httpx.MockTransport(
                lambda req: httpx.Response(422, json={"detail": "Invalid output"})
            ),
        )
        row = batch(c)

    def report():
        return c.post("/api/preparation/report", json={"ids": [1]}).json()[0]

    assert set(report()["failed"]) == {"text", "zh"}
    from test_bilingual_preparation import wait

    assert c.post("/api/preparation/" + row["id"] + "/retry").is_success
    assert wait(c, row["id"])["ready"] == 2
    assert not report()["failed"]
