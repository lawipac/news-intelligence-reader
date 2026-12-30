import asyncio

import httpx
import pytest
from conftest import login

from app import config, main, miniflux
from app import mock_miniflux as mock
from app.compatibility import offline_verifier, verify
from app.live_miniflux import ReadOnlyMiniflux


def adapter(handler):
    return ReadOnlyMiniflux(
        config.Endpoint("https://fixture.invalid", "TOKEN_CANARY"),
        httpx.MockTransport(handler),
    )


@pytest.fixture
def reader(client, monkeypatch):
    login(client)
    calls = []

    def handler(request):
        assert request.method == "GET"
        assert request.url.host == "fixture.invalid"
        assert request.headers["X-Auth-Token"] == "TOKEN_CANARY"
        assert "TOKEN_CANARY" not in str(request.url)
        calls.append(request.url.path)
        return mock.preview_fixture(request)

    monkeypatch.setattr(main, "source", adapter(handler))
    return client, calls


def test_boundary(reader, monkeypatch, caplog):
    client, calls = reader
    monkeypatch.setenv("READER_READ_ONLY", "false")
    assert client.get("/api/auth/session").json() == {
        "authenticated": True,
        "editable": False,
        "source": "preview",
    }
    for suffix in ["status", "star"]:
        assert client.put("/api/entries/1/" + suffix, json={}).status_code == 403
    assert client.get("/api/entries/1/state").status_code == 403
    assert calls == []
    mock.state[1] = {"starred": True}
    main.history.record(1, "read")
    item = client.get("/api/entries/1").json()
    assert item["activity"] == {} and item["starred"] is False
    assert client.get("/api/entries?view=all&offset=30&limit=3").json()["total"] == 49
    assert client.get("/api/entries?category=2&view=starred").json()["total"] == 2
    assert client.get("/api/entries?view=unread").json()["total"] == 40
    assert "TOKEN_CANARY" not in caplog.text + repr(main.source.endpoint)


def test_counts(reader):
    client, calls = reader
    data = client.get("/api/counts?category=2").json()
    assert data["unread"] == 40 and data["starredUnread"] == 10
    assert data["categories"]["2"] == 6 and data["starredCategories"]["2"] == 1
    size = len(calls)
    assert client.get("/api/counts?category=2").json() == data
    assert len(calls) == size
    assert client.get("/api/counts?refresh=true").is_success
    assert data["strategy"] == "native category totals"
    assert "/v1/feeds" not in calls
    assert "/v1/feeds/counters" not in calls


def test_fallback_and_unknown():
    def fallback(req):
        if req.url.path == "/v1/categories" and "counts" in req.url.params:
            return httpx.Response(404)
        if req.url.path == "/v1/feeds/counters":
            return httpx.Response(200, json={"unreads": {"1": 999}})
        if req.url.path == "/v1/categories/1/entries":
            return httpx.Response(404)
        return mock.preview_fixture(req)

    data = asyncio.run(adapter(fallback).counts())
    assert data["strategy"] == "category totals"
    assert data["categories"]["1"] is None
    assert data["categories"]["2"] == 6


@pytest.mark.parametrize(
    ("status", "expected", "attempts"),
    [
        (301, 502, 1),
        (403, 502, 1),
        (401, 502, 1),
        (503, 502, 1),
        (429, 429, 1),
        (200, 502, 1),
        (0, 504, 2),
    ],
)
def test_failure(client, monkeypatch, status, expected, attempts):
    login(client)
    calls = []

    def fail(req):
        calls.append(req.url.host)
        if not status:
            raise httpx.ReadTimeout("TOKEN_CANARY")
        return httpx.Response(
            status,
            headers={
                "Location": "https://elsewhere.invalid",
                "Retry-After": "10",
                "Content-Type": "application/json",
            },
            text="TOKEN_CANARY",
        )

    monkeypatch.setattr(main, "source", adapter(fail))
    result = client.get("/api/entries")
    assert result.status_code == expected
    assert "TOKEN_CANARY" not in result.text
    if status == 429:
        assert client.get("/api/categories").status_code == 429
    assert calls == ["fixture.invalid"] * attempts


def test_compatibility():
    report = asyncio.run(verify(offline_verifier()))
    assert len(report["checks"]) == 20 and set(report["checks"].values()) == {"pass"}
    assert "PRIVATE_FIXTURE" not in str(report)
    assert "TOKEN_CANARY" not in str(report)
    report = asyncio.run(verify(offline_verifier(lambda req: httpx.Response(401))))
    assert report["stop"] == "authentication" and report["requests"] == 1


def test_configuration(monkeypatch):
    for url in [
        "http://fixture.invalid",
        "https://a:b@fixture.invalid",
        "https://fixture.invalid/?x=y",
        "https://fixture.invalid/v1",
    ]:
        with pytest.raises(ValueError):
            config.Endpoint(url, "synthetic")
    with pytest.raises(ValueError):
        config.Endpoint("https://fixture.invalid", "")
    with pytest.raises(TypeError):
        ReadOnlyMiniflux(None, None)
    monkeypatch.setenv("READER_READ_ONLY_PREVIEW", "true")
    assert config.preview()
    monkeypatch.setenv("READER_READ_ONLY", "false")
    with pytest.raises(RuntimeError):
        config.preview()
    for path in ("../me", "entries/1/bookmark", "https://example.com", "users"):
        with pytest.raises(ValueError):
            asyncio.run(adapter(mock.preview_fixture).get(path))


def test_publisher_urls():
    assert miniflux.link("https://example.com/story?id=123")
    for suffix in (
        "?token=x",
        "?%74oken=x",
        "?page=1&signature=abc",
        "#credential",
        "?id=private",
        "?id=1;secret=2",
    ):
        assert miniflux.link("https://example.com/story" + suffix) is None
    assert (
        miniflux.plain(
            "<table><tr><td>甲</td><td>乙</td></tr></table><script>secret</script>"
        )
        == "甲 乙"
    )


def test_transient_retry_and_concurrency():
    calls = active = peak = 0

    async def handler(req):
        nonlocal calls, active, peak
        calls += 1
        if calls == 1:
            return httpx.Response(503)
        active += 1
        peak = max(peak, active)
        await asyncio.sleep(0.01)
        active -= 1
        return mock.preview_fixture(req)

    source = adapter(handler)

    async def run():
        await asyncio.gather(*(source.get("categories") for _ in range(8)))

    asyncio.run(run())
    assert calls == 9 and peak == 4


def test_report_with_no_entries():
    def empty(req):
        if req.url.path.endswith("/entries"):
            return httpx.Response(200, json={"entries": [], "total": 0})
        return mock.preview_fixture(req)

    report = asyncio.run(verify(offline_verifier(empty)))
    assert report["checks"]["detail"] == "skipped"
    assert report["checks"]["pagination"] == "skipped"
    assert report["result"] == "partial"


def test_oversized(client, monkeypatch):
    from app import live_miniflux

    login(client)
    monkeypatch.setattr(main, "source", adapter(mock.preview_fixture))
    monkeypatch.setattr(live_miniflux, "MAX_BYTES", 12)
    assert client.get("/api/entries").status_code == 502


@pytest.mark.parametrize(
    ("suffix", "clean"),
    [
        ("?at_medium=RSS&at_campaign=rss", ""),
        (
            "?utm_source=feed&UTM_MEDIUM=rss&gclid=a&fbclid=b&article_id=27",
            "?article_id=27",
        ),
        ("?p=22&utm_campaign=rss&page=3#section", "?p=22&page=3#section"),
        ("?utm_source=x&access_token=secret", None),
        ("?at_medium=RSS&%73ignature=secret", None),
        ("?utm_medium=x#access_token=secret", None),
        ("?utm_source=feed&unknown=value", None),
    ],
)
def test_feed_links(suffix, clean):
    base = "https://publisher.invalid/news/42"
    assert miniflux.link(base + suffix) == (None if clean is None else base + clean)


@pytest.mark.parametrize(
    "url",
    [
        None,
        "javascript:alert(1)",
        "data:text/plain,foo",
        "https://user:pass@publisher.invalid/story",
        "https://user%40publisher.invalid/story",
        "//publisher.invalid",
    ],
)
def test_reject_private_links(url):
    assert miniflux.link(url) is None


@pytest.mark.parametrize(
    ("base", "suffix", "clean"),
    [
        ("https://www.ft.com/content/example", "?syn-a1b2c3d4=1", ""),
        ("https://www.ft.com/video/example", "?syn-a1b2c3d4=1?syn-a1b2c3d4=1", ""),
        ("https://ig.ft.com/example/", "?syn-a1b2c3d4=0", ""),
        ("https://www.smh.com.au/story.html", "?ref=rss&utm_source=news", ""),
        (
            "https://www.youtube.com/watch",
            "?v=Demo_id-123?syn-a1b2c3d4=1",
            "?v=Demo_id-123",
        ),
        (
            "https://www.youtube.com/watch",
            "?v=Demo_id-123&t=2s?syn-a1b2c3d4=1",
            "?v=Demo_id-123&t=2s",
        ),
        ("https://www.ft.com/content/example", "?token=private&syn-a1b2c3d4=1", None),
        ("https://www.ft.com/content/example", "?syn-a1b2c3d4=1?key=private", None),
        ("https://www.smh.com.au/story.html", "?ref=private", None),
        ("https://www.smh.com.au/story.html", "?ref=rss&signature=private", None),
        ("https://publisher.invalid/news", "?ref=rss", None),
        ("https://www.ft.com.example.invalid/news", "?syn-a1b2c3d4=1", None),
        ("https://www.youtube.com/watch", "?v=Demo_id-123&v=Demo_id-123", None),
        ("https://www.youtube.com/watch", "?v=Demo_id-123&t=2s?key=private", None),
        ("https://www.youtube.com/watch", "?v=Demo_id-123&access_token=private", None),
        ("https://www.youtube.com/watch", "?v=short", None),
        ("https://www.youtube.com/watch", "?t=2s", None),
        ("https://publisher.invalid/watch", "?v=Demo_id-123", None),
    ],
)
def test_publisher_feed_markers(base, suffix, clean):
    assert miniflux.link(base + suffix) == (None if clean is None else base + clean)
