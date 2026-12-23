import httpx
import pytest
from conftest import login

from app import config, main, miniflux, mock_miniflux
from app.live_miniflux import DevelopmentReader


@pytest.fixture
def runtime(monkeypatch):
    calls = []
    responses = {}

    def handler(req):
        assert req.method == "GET" and req.url.host == "mock.invalid"
        assert req.headers["X-Auth-Token"] == "fixture-token"
        calls.append(req.url.path)
        return responses.get(req.url.path) or mock_miniflux.preview_fixture(req)

    reader = DevelopmentReader(
        config.Endpoint("https://mock.invalid", "fixture-token"),
        httpx.MockTransport(handler),
    )
    monkeypatch.setattr(main, "source", reader)
    monkeypatch.setattr(main.history, "attach", lambda _: pytest.fail("SQLite read"))
    return calls, responses


def test_session_boundary(client, runtime):
    calls, _ = runtime
    assert client.get("/api/connection").status_code == 401
    login(client)
    assert client.get("/api/auth/session").json()["source"] == "live"
    for path in ("categories", "entries", "counts", "entries/1", "entries/1/state"):
        assert client.get("/api/" + path).status_code == 403
    assert not calls
    info = client.get("/api/connection").json()
    assert info["account"] == "dev" and info["version"] == "2.3.5"
    assert calls == ["/v1/version", "/v1/me"]
    for path in ("status", "star"):
        assert client.put("/api/entries/1/" + path, json={}).status_code == 403
    assert client.get("/api/entries").json()["historyAvailable"] is False
    detail = client.get("/api/entries/1").json()
    assert detail["blocks"] and not detail["activity"]
    assert client.get("/api/counts").json()["strategy"] == "native category totals"
    client.post("/api/auth/logout")
    login(client)
    assert client.get("/api/counts").status_code == 403


@pytest.mark.parametrize(
    "path,response",
    [
        (
            "/v1/version",
            httpx.Response(200, json={"version": "2.3.6", "commit": "faecfa2f"}),
        ),
        ("/v1/me", httpx.Response(200, json={"username": "wrong"})),
        ("/v1/me", httpx.Response(403)),
        ("/v1/me", httpx.Response(401)),
    ],
)
def test_identity_failure(client, runtime, path, response):
    calls, responses = runtime
    responses[path] = response
    login(client)
    result = client.get("/api/connection")
    assert result.status_code == 401 and "wrong" not in result.text
    assert client.get("/api/entries").status_code == 401
    assert calls[-1] == path


def test_revocation(client, runtime):
    _, responses = runtime
    login(client)
    client.get("/api/connection")
    client.get("/api/counts")
    responses["/v1/entries"] = httpx.Response(401)
    assert client.get("/api/entries").status_code == 401
    assert main.source.counters.cached is None
    assert client.get("/api/categories").status_code == 401


@pytest.mark.parametrize(
    "key,value",
    [
        ("READER_MOCK_MODE", "true"),
        ("READER_READ_ONLY_PREVIEW", "true"),
        ("READER_ALLOW_LIVE_WRITES", "true"),
        ("READER_READ_ONLY", "false"),
        ("MINIFLUX_EXPECTED_USERNAME", "other"),
        ("MINIFLUX_URL", "https://wrong.invalid"),
        ("MINIFLUX_API_TOKEN", ""),
    ],
)
def test_settings(monkeypatch, key, value):
    assert config.live_endpoint() is None
    monkeypatch.setenv("READER_ENABLE_LIVE_READS", "true")
    monkeypatch.setenv("READER_MOCK_MODE", "false")
    monkeypatch.setenv("MINIFLUX_EXPECTED_USERNAME", "dev")
    monkeypatch.setenv("MINIFLUX_URL", "https://news.lawipac.com")
    monkeypatch.setenv("MINIFLUX_API_TOKEN", "dummy")
    assert config.live_endpoint().token == "dummy"
    monkeypatch.setenv(key, value)
    with pytest.raises((RuntimeError, ValueError)):
        config.live_endpoint()


def test_blocks():
    raw = "<h1>A</h1><p>First<br>Second</p><blockquote><p>quote</p></blockquote><ul><li>one</li></ul><ol><li>two</li></ol><tr><td>甲</td><td>乙</td></tr><script>reject</script><img src='https://example.invalid'>"
    assert [(b.kind, b.text) for b in miniflux.blocks(raw)] == [
        ("heading", "A"),
        ("paragraph", "First\nSecond"),
        ("quote", "quote"),
        ("bullet", "one"),
        ("number", "two"),
        ("row", "甲 | 乙"),
    ]


def test_replaced_account(client, runtime):
    _, responses = runtime
    login(client)
    assert client.get("/api/connection").status_code == 200
    assert client.get("/api/counts").status_code == 200
    responses["/v1/me"] = httpx.Response(200, json={"id": 2, "username": "dev"})
    assert client.get("/api/connection").status_code == 401
    assert client.get("/api/counts").status_code == 401
    assert main.source.category_cache is None


def test_response_echo(client, runtime):
    _, responses = runtime
    login(client)
    client.get("/api/connection")
    responses["/v1/categories"] = httpx.Response(
        200, json=[{"id": 1, "title": "fixture-token"}]
    )
    response = client.get("/api/categories")
    assert response.status_code == 502
    assert "fixture-token" not in response.text
