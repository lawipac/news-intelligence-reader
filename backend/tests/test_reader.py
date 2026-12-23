import httpx
import pytest
from fastapi.testclient import TestClient

from app import main as m
from app import miniflux as mf

origin = "http://127.0.0.1:8080"


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setenv("READER_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("READER_READ_ONLY", "true")
    m.writes.clear()
    m.mock.state.clear()
    m.attempts.clear()
    m.reads.clear()
    m.sessions.clear()
    monkeypatch.setenv("READER_PASSWORD_HASH", m.PasswordHasher().hash("fixture"))
    with TestClient(
        m.app, base_url=origin, headers={"origin": origin, "x-reader": "1"}
    ) as c:
        yield c


def login(c):
    assert c.post("/api/auth/login", json={"password": "fixture"}).status_code == 200


def test_auth(client, monkeypatch):
    assert client.get("/api/categories").status_code == 401
    assert (
        client.post(
            "/api/auth/login", headers={"origin": "https://example.com"}
        ).status_code
        == 403
    )
    assert client.post("/api/auth/login", json={"password": "bad"}).status_code == 401
    login(client)
    assert client.post("/api/auth/logout", headers={"x-reader": ""}).status_code == 403
    assert client.post("/api/auth/logout").is_success
    assert client.get("/api/entries").status_code == 401
    login(client)
    monkeypatch.setattr(m, "clock", lambda: 10**12)
    assert client.get("/api/entries").status_code == 401


def test_reader(client):
    login(client)
    assert len(client.get("/api/categories").json()) == 7
    page = client.get("/api/entries").json()
    assert len(page["items"]) == 30
    assert all(r["status"] == "unread" for r in page["items"])
    assert (
        client.get("/api/entries?offset=30").json()["items"][0]["id"]
        != page["items"][0]["id"]
    )
    assert client.get("/api/entries?category=123").json()["items"] == []
    assert client.get("/api/entries?limit=101").status_code == 422
    assert client.get("/api/entries/1").json()["contentText"]
    assert client.put("/api/entries/1").status_code == 405
    assert client.get("/api/entries/999").status_code == 404


def test_projection(client, monkeypatch, caplog):
    login(client)
    row = mf.fetch("entries/1")
    row.update(
        content="<script>CANARY</script><p>中文 &amp; test</p>",
        url="javascript:CANARY",
        published_at="invalid",
        custom_js="CANARY",
    )
    row["feed"]["password"] = "CANARY"
    monkeypatch.setattr(mf, "fetch", lambda path: row)
    response = client.get("/api/entries/1")
    assert "CANARY" not in response.text + caplog.text
    assert response.json()["contentText"] == "中文 & test"
    assert response.json()["originalUrl"] is None
    assert response.json()["publishedAt"] is None
    row["content"] = None
    assert client.get("/api/entries/1").json()["contentText"] == ""
    row["content"] = "中" * 500
    assert len(client.get("/api/entries/1").json()["excerpt"]) == 351


@pytest.mark.parametrize(
    ("status", "expected"), [(401, 502), (429, 429), (500, 502), (200, 502), (0, 504)]
)
def test_errors(client, monkeypatch, status, expected):
    login(client)

    def fail(request):
        if not status:
            raise httpx.ReadTimeout("CANARY")
        return httpx.Response(status, text="CANARY")

    monkeypatch.setattr(mf, "fixture", fail)
    result = client.get("/api/entries")
    assert result.status_code == expected
    assert "CANARY" not in result.text


@pytest.fixture
def editor(client, monkeypatch):
    login(client)
    monkeypatch.setenv("READER_READ_ONLY", "false")
    return client


def test_gates(client, monkeypatch):
    url = "/api/entries/1/star"
    assert client.get("/api/counts").status_code == 401
    assert client.put(url, json={"starred": True}).status_code == 401
    login(client)
    assert client.put(url, json={"starred": True}).status_code == 403
    monkeypatch.setenv("READER_READ_ONLY", "false")
    assert (
        client.put(url, json={"starred": True}, headers={"x-reader": ""}).status_code
        == 403
    )
    assert client.put(url, json={"starred": "yes"}).status_code == 422
    assert (
        client.put("/api/entries/999/star", json={"starred": True}).status_code == 404
    )
    for name, value in [
        ("READER_MOCK_MODE", "false"),
        ("READER_ALLOW_LIVE_WRITES", "true"),
    ]:
        with monkeypatch.context() as patch:
            patch.setenv(name, value)
            with pytest.raises(RuntimeError):
                m.writable()


def test_history_and_counts(editor):
    url = "/api/entries/1"
    start = editor.get("/api/counts").json()
    assert start["unread"] == sum(start["categories"].values()) == 40
    assert editor.get(url).json()["createdAt"]
    for field, body in [
        ("star", {"starred": True}),
        ("status", {"status": "read"}),
        ("status", {"status": "unread"}),
        ("star", {"starred": False}),
    ]:
        result = editor.put(url + "/" + field, json=body)
        assert result.is_success
        counts = result.json()["counts"]
        assert counts == editor.get("/api/counts").json()
        if body.get("starred"):
            assert counts["starredUnread"] == start["starredUnread"] + 1
            assert (
                counts["starredCategories"]["1"] == start["starredCategories"]["1"] + 1
            )
        if body.get("status") == "read":
            assert counts["unread"] == 39
            assert counts["categories"]["1"] == start["categories"]["1"] - 1
            assert counts["starredUnread"] == start["starredUnread"]
    assert counts == start
    m.mock.state.clear()
    activity = editor.get(url).json()["activity"]
    assert set(activity) == {"read", "unread", "star", "unstar"}
    assert activity["read"] <= activity["unread"]
    assert (
        editor.get("/api/entries?category=1").json()["items"][0]["activity"] == activity
    )


@pytest.mark.parametrize("after", [True, False])
def test_ambiguous_toggle(editor, monkeypatch, after):
    original = m.mock.change
    calls = []

    async def lost(*args):
        calls.append(args)
        if after:
            await original(*args)
        raise httpx.ReadTimeout("CANARY")

    monkeypatch.setattr(m.mock, "change", lost)
    url = "/api/entries/1/"
    result = editor.put(url + "star", json={"starred": True})
    assert result.status_code == (200 if after else 409)
    assert "CANARY" not in result.text
    item = editor.get(url + "state").json()["entry"]
    assert item["starred"] == after
    assert ("star" in item["activity"]) == after
    if after:
        assert editor.put(url + "star", json={"starred": True}).is_success
    assert len(calls) == 1


def test_timeout_releases_lock(editor, monkeypatch):
    import asyncio

    async def stall(*args):
        await asyncio.sleep(2)

    with monkeypatch.context() as patch:
        patch.setattr(m.mock, "change", stall)
        patch.setattr(m.service, "TOTAL_SECONDS", 0.05)
        assert (
            editor.put("/api/entries/1/star", json={"starred": True}).status_code == 504
        )
    assert editor.get("/api/entries/1/state").json()["entry"]["starred"] is False
    assert editor.put("/api/entries/1/star", json={"starred": True}).is_success


def test_history_failure(editor, monkeypatch):
    def fail(*args):
        raise OSError("CANARY")

    monkeypatch.setattr(m.history, "record", fail)
    result = editor.put("/api/entries/1/star", json={"starred": True}).json()
    assert result["entry"]["starred"]
    assert "could not be saved" in result["warning"]
    assert "CANARY" not in str(result)


def test_concurrent_star(editor, monkeypatch):
    import asyncio
    from concurrent.futures import ThreadPoolExecutor

    calls = []
    change = m.mock.change

    async def slow(*args):
        calls.append(args)
        await asyncio.sleep(0.05)
        await change(*args)

    monkeypatch.setattr(m.mock, "change", slow)

    def star(_):
        return editor.put("/api/entries/1/star", json={"starred": True})

    with ThreadPoolExecutor(2) as pool:
        assert all(
            result.json()["entry"]["starred"] for result in pool.map(star, range(2))
        )
    assert len(calls) == 1


def test_busy_article_does_not_block_other_entries(editor, monkeypatch):
    import asyncio

    lock = asyncio.Lock()
    asyncio.run(lock.acquire())
    monkeypatch.setitem(m.service.locks, 1, lock)
    monkeypatch.setattr(m.service, "LOCK_SECONDS", 0.01)
    result = editor.put("/api/entries/1/status", json={"status": "read"})
    assert result.status_code == 409
    assert editor.put("/api/entries/2/status", json={"status": "read"}).is_success
    assert editor.get("/api/entries/1").json()["status"] == "unread"
