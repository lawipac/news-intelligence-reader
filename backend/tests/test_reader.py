import httpx
import pytest
from fastapi.testclient import TestClient

from app import main as m
from app import miniflux as mf

origin = "http://127.0.0.1:8080"


@pytest.fixture
def client(monkeypatch):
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
