import asyncio
import sqlite3

import httpx
import pytest
from conftest import login
from write_fixture import Fixture

from app import config, history, main
from app import write_policy as policy
from app.entry_service import Expected
from app.miniflux_writer import Writer
from app.write_verification import STEPS, exercise


@pytest.fixture
def upstream(client, monkeypatch):
    fake = Fixture()
    monkeypatch.setattr(main, "source", fake.reader)
    monkeypatch.setattr(
        main, "writer", Writer(fake.reader, policy.Policy("interactive", 1))
    )
    return fake


def connect(c):
    login(c)
    assert c.get("/api/connection").status_code == 200


def put(c, key="status", value="read", status="unread", starred=False, entry=1):
    path = "star" if key == "starred" else "status"
    return c.put(
        f"/api/entries/{entry}/{path}?category=1",
        json={key: value, "expected": {"status": status, "starred": starred}},
    )


def test_guard(client, upstream):
    assert put(client).status_code == 401
    login(client)
    assert put(client).status_code == 403
    client.get("/api/connection")
    url = "/api/entries/1/status"
    for body in (
        {"status": "removed"},
        {"status": "read", "entry_ids": [1, 2]},
        {"status": "read"},
    ):
        assert client.put(url, json=body).status_code == 422
    assert (
        client.put(
            url, json={}, headers={"origin": "https://other.invalid"}
        ).status_code
        == 403
    )
    assert client.put(url, json={}, headers={"x-reader": "0"}).status_code == 403
    assert not upstream.writes


def test_verification(client, upstream, monkeypatch):
    writer = Writer(upstream.reader, policy.Policy("verification", 1, 1))
    monkeypatch.setattr(main, "writer", writer)
    connect(client)
    assert put(client, entry=2).status_code == 403
    assert put(client, "starred", True).status_code == 409
    for i, (field, value) in enumerate(STEPS):
        row = upstream.rows[0]
        result = put(client, field, value, row["status"], row["starred"]).json()
        assert result["entry"][field] == value and result["outcome"] == "Confirmed"
        assert result["counts"]["unread"] == (39 if i == 0 else 40)
        assert policy.journal().exists() == (i % 2 == 0)
        assert "1" in result["counts"]["starredCategories"]
    assert put(client).status_code == 409
    assert upstream.writes == [{"entry_ids": [1], key: value} for key, value in STEPS]
    assert set(client.get("/api/entries/1").json()["activity"]) == {
        "read",
        "unread",
        "star",
        "unstar",
    }
    assert not history.database().exists()
    assert not history.scoped(("interactive", 1))[0].exists()


def test_conflict_noop(client, upstream):
    connect(client)
    assert put(client, starred=True).status_code == 409
    assert not upstream.writes
    assert put(client).json()["outcome"] == "Confirmed"
    assert put(client).json()["outcome"] == "Already synchronized"
    assert len(upstream.writes) == 1
    assert client.get("/api/entries/1/activity").json()["saved"]
    with sqlite3.connect(history.scoped(("interactive", 1))[0]) as db:
        assert db.execute("select count(*) from activity").fetchone() == (1,)
    assert not history.scoped(("interactive", 2))[0].exists()


@pytest.mark.parametrize(
    "failure", [401, 403, 429, 500, 503, 307, "before", "after", "counts"]
)
def test_loss(client, upstream, failure):
    connect(client)
    upstream.failure = failure
    result = put(client)
    if failure in (401, 403):
        assert result.status_code == 401
        assert client.get("/api/categories").status_code == 401
    elif failure in ("after", "counts"):
        assert result.json()["entry"]["status"] == "read"
        if failure == "counts":
            assert result.json()["refreshCounts"]
            assert client.get("/api/counts").status_code == 502
    else:
        assert result.status_code >= 400
        assert put(client).status_code >= 400
        if failure != 429:
            assert (
                client.get("/api/entries/1/state").json()["entry"]["status"] == "unread"
            )
    assert len(upstream.writes) == 1


def test_history_failure(client, upstream, monkeypatch):
    connect(client)

    def fail(*args):
        raise sqlite3.OperationalError()

    monkeypatch.setattr(history, "record", fail)
    result = put(client).json()
    assert result["outcome"] == "Confirmed" and result["background"]
    assert client.get("/api/entries/1/activity").json() == {"saved": False}
    assert len(upstream.writes) == 1


def test_wrong_account(client, upstream, monkeypatch):
    monkeypatch.setattr(
        main, "writer", Writer(upstream.reader, policy.Policy("interactive", 2))
    )
    login(client)
    assert client.get("/api/connection").status_code == 401
    assert not upstream.writes


def test_configuration(client, monkeypatch):
    for k, v in {
        "READER_WRITE_MODE": "verification",
        "READER_WRITE_TEST_ENTRY_ID": "1",
        "MINIFLUX_EXPECTED_USER_ID": "1",
        "READER_ALLOW_LIVE_WRITES": "true",
        "READER_READ_ONLY": "false",
        "READER_ENABLE_LIVE_READS": "true",
        "READER_MOCK_MODE": "false",
        "MINIFLUX_EXPECTED_USERNAME": "dev",
        "MINIFLUX_URL": "https://news.lawipac.com",
        "MINIFLUX_API_TOKEN": "dummy",
    }.items():
        monkeypatch.setenv(k, v)
    with pytest.raises(RuntimeError):
        policy.configured(None)
    assert policy.configured("dev:1:1").target == 1
    assert config.live_endpoint(True)
    policy.journal().parent.mkdir(parents=True, exist_ok=True)
    policy.journal().touch()
    with pytest.raises(RuntimeError):
        policy.configured("dev:1:1")
    monkeypatch.setenv("READER_WRITE_MODE", "interactive")
    monkeypatch.setenv("READER_WRITE_TEST_ENTRY_ID", "")
    with pytest.raises(RuntimeError):
        policy.configured(None)


def test_concurrent(client, upstream):
    async def run():
        def action():
            return main.writer.run(
                1,
                lambda: None,
                "status",
                "read",
                Expected(status="unread", starred=False),
            )

        return await asyncio.gather(action(), action())

    assert {r["outcome"] for r in asyncio.run(run())} == {
        "Confirmed",
        "Already synchronized",
    }
    assert len(upstream.writes) == 1


def test_runner(client, upstream):
    writer = Writer(upstream.reader, policy.Policy("verification", 1, 1))
    result = asyncio.run(exercise(writer, lambda: None))
    assert result == {"steps": 4, "restored": True}
    assert len(upstream.writes) == 4
    assert not policy.journal().exists()
    with pytest.raises(ValueError):
        asyncio.run(exercise(writer, lambda: None))


def test_runner_restores_after_counter_failure(client, upstream, monkeypatch):
    writer = Writer(upstream.reader, policy.Policy("verification", 1, 1))
    original = upstream.reader.counts

    async def fail_once(*args):
        if len(upstream.writes) == 1:
            raise httpx.ReadError("counter unavailable")
        return await original(*args)

    monkeypatch.setattr(upstream.reader, "counts", fail_once)
    with pytest.raises(ValueError, match="incomplete"):
        asyncio.run(exercise(writer, lambda: None))
    assert len(upstream.writes) == 2
    assert upstream.rows[0]["status"] == "unread"
    assert not policy.journal().exists()


def test_interrupted_restore_preserves_intent(client, upstream, monkeypatch):
    writer = Writer(upstream.reader, policy.Policy("verification", 1, 1))
    monkeypatch.setattr(main, "writer", writer)
    connect(client)
    assert put(client).status_code == 200
    upstream.failure = "before"
    assert put(client, "status", "unread", "read").status_code == 409
    assert policy.journal().exists()
    assert len(upstream.writes) == 2
    assert put(client, "status", "unread", "read").status_code == 409
    assert len(upstream.writes) == 2
    assert "write-canary" not in policy.journal().read_text()


def test_cancellation_releases_lock(client, upstream, monkeypatch):
    async def scenario():
        started = asyncio.Event()

        async def stalled(*args):
            started.set()
            await asyncio.Event().wait()

        monkeypatch.setattr(main.writer, "_send", stalled)
        task = asyncio.create_task(
            main.writer.run(
                1,
                lambda: None,
                "starred",
                True,
                Expected(status="unread", starred=False),
            )
        )
        await started.wait()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert 1 in main.writer.uncertain
        assert (await main.writer.run(1, lambda: None))["outcome"] == "Reconciled"
        assert not main.writer.uncertain

    asyncio.run(scenario())


def test_recheck_account_before_send(client, upstream, monkeypatch):
    connect(client)
    original = upstream.handle

    def replaced(req):
        if req.url.path == "/v1/me":
            return httpx.Response(200, json={"username": "dev", "id": 2})
        return original(req)

    monkeypatch.setattr(upstream.reader.transport, "handler", replaced)
    main.writer.identity_until = 0
    assert put(client).status_code == 401
    assert not upstream.writes


def test_read_only_no_write_capability(client, monkeypatch):
    monkeypatch.setenv("READER_WRITE_MODE", "interactive")
    with pytest.raises(RuntimeError):
        policy.configured(None)
    monkeypatch.setenv("READER_WRITE_MODE", "disabled")
    monkeypatch.setenv("READER_WRITE_TEST_ENTRY_ID", "999")
    with pytest.raises(RuntimeError):
        policy.configured(None)


def test_warm_path(client, upstream, monkeypatch):
    calls = []

    def log(req):
        calls.append((req.method, req.url.path, dict(req.url.params)))
        return upstream.handle(req)

    monkeypatch.setattr(upstream.reader.transport, "handler", log)
    connect(client)
    pool = upstream.reader.client
    assert client.get("/api/counts?category=1").is_success
    calls.clear()
    result = put(client, "starred", True).json()
    assert result["background"] and result["refreshCounts"]
    assert [c[:2] for c in calls] == [
        ("GET", "/v1/entries/1"),
        ("PUT", "/v1/entries"),
        ("GET", "/v1/entries/1"),
    ]
    assert upstream.reader.client is pool
    calls.clear()
    assert client.get("/api/counts?category=1").json()["starredUnread"] == 11
    assert len(calls) == 2 and all(c[2].get("starred") == "true" for c in calls)
    calls.clear()
    assert (
        put(client, "starred", True, status="read", entry=5).json()["refreshCounts"]
        is False
    )
    assert len(calls) == 3
    calls.clear()
    assert put(client, entry=3).is_success
    counts = client.get("/api/counts").json()
    assert counts["unread"] == 39 and counts["starredUnread"] == 11
    assert len(calls) == 5 and calls[-1][1] == "/v1/categories"
    assert client.get("/api/connection").is_success
    assert [c[1] for c in calls[-2:]] == ["/v1/version", "/v1/me"]


def test_deferred_history(client, upstream, monkeypatch):
    from threading import Event

    gate = Event()
    done = Event()

    def delayed(*args):
        gate.wait(3)
        done.set()

    monkeypatch.setattr(history, "record", delayed)
    connect(client)
    try:
        assert put(client).json()["outcome"] == "Confirmed"
        assert not done.is_set()
    finally:
        gate.set()
    assert client.get("/api/entries/1/activity").json()["saved"]
    assert done.is_set()


def test_pool_shutdown():
    async def scenario():
        reader = Fixture().reader
        pool = reader.client
        await reader.identify()
        assert reader.client is pool
        await reader.close()
        assert pool.is_closed

    asyncio.run(scenario())
