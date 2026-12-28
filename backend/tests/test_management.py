"""No sockets. Each scenario gets an isolated synthetic instance."""

from contextlib import AsyncExitStack

import httpx
import pytest

from app.multi import create
from app.review_fixtures import PASSWORD
from app.subscriptions import public_url

pytestmark = pytest.mark.anyio
HOST = "http://127.0.0.1:8094"


@pytest.fixture
async def review(tmp_path):
    async with AsyncExitStack() as stack:
        app = create(tmp_path, management=True)
        await stack.enter_async_context(app.router.lifespan_context(app))

        async def client(name, password=PASSWORD, status=200):
            c = await stack.enter_async_context(
                httpx.AsyncClient(
                    transport=httpx.ASGITransport(app=app),
                    base_url=HOST + "/api/",
                    headers={"origin": HOST, "x-reader": "1"},
                )
            )
            result = await c.post(
                "auth/login", json={"username": name, "password": password}
            )
            assert result.status_code == status, result.text
            if status == 200:
                c.headers["x-reader-device"] = result.json()["device"]
            return c

        yield app, client


async def post(c, action, status=200, **body):
    path = action if "/" in action or action == "import" else "account/" + action
    r = await c.post("manage/" + path, json=body)
    assert r.status_code == status, r.text
    return r.json()


async def get(c, path="manage/library"):
    return (await c.get(path)).raise_for_status().json()


async def test_subscription(review):
    _app, login = review
    a = await login("alice")
    b = await login("bob")
    before = await get(b)
    assert len(before["feeds"]) == 14
    await post(b, "library/edit-feed/1", 404, title="Denied")
    await post(b, "library/unsubscribe/1", 404, confirm=1)
    choices = await post(a, "library/discover/1", url="https://fiction.example.invalid")
    url = choices["choices"][0]["url"]
    cat = (await post(a, "library/new-category/1", title="Science"))["created"]
    feed = (
        await post(
            a, "library/subscribe/1", url=url, category=cat, title="Science weekly"
        )
    )["created"]
    await post(a, "library/subscribe/1", 400, url=url, category=cat)
    page = await get(a, f"entries?feed={feed}&category={cat}&view=all")
    assert page["total"] == 3 and all(r["feedId"] == feed for r in page["items"])
    await post(
        a, f"library/edit-feed/{feed}", disabled=True, hidden=True, title="New name"
    )
    await post(a, f"library/refresh/{feed}")
    assert "Eligible" in (await post(a, "library/refresh-all/1"))["message"]
    await post(a, f"library/edit-category/{cat}", title="Science desk", hidden=True)
    await post(a, f"library/delete-category/{cat}", 422, confirm=cat)
    await post(a, f"library/delete-category/{cat}", confirm=cat, category=1)
    assert next(f["category"] for f in (await get(a))["feeds"] if f["id"] == feed) == 1
    await post(a, "library/move/1", ids=[feed, 1], category=2)
    await post(a, f"library/unsubscribe/{feed}", confirm=feed)
    assert (await a.get("entries/" + str(page["items"][0]["id"]))).status_code == 404
    assert await get(b) == before


async def test_opml(review):
    app, login = review
    a = await login("alice")
    b = await login("bob")
    for url in [
        "https://user:secret@example.invalid/rss",
        "https://example.invalid/feed?key=hidden",
        "http://127.0.0.1",
        "file:///tmp/data",
        "https://example.invalid/private",
    ]:
        assert public_url(url) is None
    await post(a, "import", 422, xml="<!DOCTYPE x><opml/>")
    xml = '<opml><body><outline text="Sample"><outline text="A" xmlUrl="https://example.invalid/feed"/><outline text="B" xmlUrl="https://example.invalid/feed"/><outline text="Hidden" xmlUrl="https://example.invalid/?token=demo"/></outline></body></opml>'
    plan = await post(a, "import", xml=xml)
    assert plan["new"] == plan["invalid"] == plan["duplicates"] == 1
    assert "token" not in str(plan)
    await post(b, "import", 409, xml=xml, confirm=plan["confirm"])
    await post(a, "import", xml=xml, confirm=plan["confirm"])
    await post(a, "import", 409, xml=xml, confirm=plan["confirm"])
    assert (await post(a, "import", xml=xml))["new"] == 0
    app.state.fixture.db.execute(
        "update feeds set feed_url='https://example.invalid/feed?token=demo' where id=1"
    )
    exported = await get(a, "manage/export")
    assert exported["excluded"] == 1 and "token" not in exported["xml"]
    assert "token" not in str(await get(a, "manage/library?refresh=true"))


async def test_accounts(review):
    _app, login = review
    a = await login("alice")
    b = await login("bob")
    for name in ["users", "audit"]:
        assert (await b.get("manage/" + name)).status_code == 403
    await post(b, "role", 403, target=2, current=PASSWORD, admin=True)
    await post(a, "access", 403, target=1, current=PASSWORD)
    await post(a, "access", 403, target=2, current="incorrect")
    await post(a, "access", target=2, current=PASSWORD)
    assert (await b.get("manage/library")).status_code == 401
    await login("bob", status=403)
    await post(a, "access", target=2, current=PASSWORD, enabled=True)
    b = await login("bob")
    await post(b, "profile", language="zh_CN", timezone="UTC")
    assert (await get(b, "manage/profile"))["language"] == "zh_CN"
    await post(b, "repair", current=PASSWORD)
    await post(a, "role", target=2, current=PASSWORD, admin=True)
    assert (await b.get("manage/users")).status_code == 401
    b = await login("bob")
    assert len(await get(b, "manage/users")) == 11
    await post(a, "sessions", target=2, current=PASSWORD)
    assert (await b.get("manage/profile")).status_code == 401
    created = await post(
        a,
        "create",
        username="testperson",
        password="review-new",
        current=PASSWORD,
        enabled=True,
    )
    c = await login("testperson", "review-new")
    await post(
        a, "reset", target=created["created"], current=PASSWORD, password="review-reset"
    )
    assert (await c.get("manage/profile")).status_code == 401
    c = await login("testperson", "review-reset")
    await post(c, "password", current="review-reset", password="review-changed")
    c = await login("testperson", "review-changed")
    await post(c, "disconnect", current="review-changed")
    assert (await c.get("manage/profile")).status_code == 401
    assert "review-" not in str(await get(a, "manage/audit"))


async def test_recovery_after_uncertain_writes(review, monkeypatch):
    app, login = review
    c = await login("alice")
    fixture = app.state.fixture
    original = fixture.dispatch
    posts = []

    def interrupted(req, uid):
        response = original(req, uid)
        if req.method == "POST" and req.url.path == "/v1/feeds":
            posts.append(req.url.path)
            if len(posts) == 1:
                raise httpx.ReadTimeout("Lost acknowledgement")
        return response

    monkeypatch.setattr(fixture, "dispatch", interrupted)
    xml = '<opml><body><outline text="News"><outline text="First" xmlUrl="https://first.example.invalid/feed"/><outline text="Second" xmlUrl="https://second.example.invalid/feed"/></outline></body></opml>'
    plan = await post(c, "import", xml=xml)
    await post(c, "import", 409, xml=xml, confirm=plan["confirm"])
    assert len(posts) == 1
    retry = await post(c, "import", xml=xml)
    assert retry["resuming"] and retry["duplicates"] == retry["new"] == 1
    await post(c, "import", xml=xml, confirm=retry["confirm"])
    assert len(posts) == 2 and len((await get(c))["feeds"]) == 16


async def test_move_failure_stops_delete(review, monkeypatch):
    app, login = review
    c = await login("alice")
    fixture = app.state.fixture
    original = fixture.dispatch
    writes = []

    def fail(req, uid):
        if req.method in ("PUT", "DELETE"):
            writes.append(req.method)
            if len(writes) == 2:
                raise httpx.ReadTimeout("mock")
        return original(req, uid)

    monkeypatch.setattr(fixture, "dispatch", fail)
    await post(c, "library/delete-category/1", 409, confirm=1, category=2)
    assert writes == ["PUT", "PUT"]
    lib = await get(c)
    assert any(cat["id"] == 1 for cat in lib["categories"])
    assert len(lib["feeds"]) == 14


async def test_identity_and_admission_survive_restart(tmp_path):
    from app.accounts import Login

    app = create(tmp_path, management=True)
    async with app.router.lifespan_context(app):
        registry = app.state.registry
        registry.login(Login(username="bob", password=PASSWORD))
        before = registry.row(2)
        app.state.fixture.db.execute("update people set username='robert' where id=2")
        registry.admission(2, False)
    app = create(tmp_path, management=True)
    async with app.router.lifespan_context(app):
        registry = app.state.registry
        assert 2 not in registry.allow and 11 not in registry.allow
        registry.admission(2, True)
        raw, _ = registry.login(Login(username="robert", password=PASSWORD))
        after = registry.session(raw)
        assert after["uid"] == 2 and after["username"] == "robert"
        for k in ["ciphertext", "kid", "workspace"]:
            assert before[k] == after[k]


async def test_security_boundaries(review, tmp_path):
    app, login = review
    a = await login("alice")
    assert (
        await a.post(
            "manage/account/access",
            json={},
            headers={"origin": "https://other.invalid"},
        )
    ).status_code == 403
    assert (
        await a.post("manage/import", json={"xml": "x" * 1048577})
    ).status_code == 413
    assert (
        await a.get("manage/library", headers={"x-reader-device": "invalid"})
    ).status_code == 401
    await post(a, "library/edit-feed/1", 422, password="dummy")
    app.state.fixture.people[1]["is_admin"] = False
    assert (await a.get("manage/users")).status_code == 403
    assert (await a.get("manage/audit")).status_code == 403
    unrelated = tmp_path / "unrelated"
    unrelated.mkdir()
    (unrelated / "existing").write_text("keep")
    with pytest.raises(RuntimeError):
        create(unrelated, management=True)
    with pytest.raises(ValueError):
        create(tmp_path, management=True, registry=object())
    assert len(list(unrelated.iterdir())) == 1


async def test_feed_scope_and_hidden_counts(review):
    _app, login = review
    c = await login("bob")
    f = (await get(c))["feeds"][0]
    fid = f["id"]
    query = f"view=all&feed={fid}&category={f['category']}"
    page = await get(c, "entries?" + query)
    snapshot = await get(c, "listening/snapshot?" + query)
    assert [r["id"] for r in snapshot["rows"]] == [r["id"] for r in page["items"]]
    before = await get(c, "counts")
    await post(c, f"library/edit-feed/{fid}", hidden=True)
    after = await get(c, "counts")
    assert before["unread"] - after["unread"] == f["unread"]
    assert after["feeds"][str(fid)] == f["unread"]
    assert (await get(c, "entries?" + query))["total"] == 4
    await post(c, f"library/unsubscribe/{fid}", confirm=fid)
    for item in page["items"]:
        assert item["id"] not in _app.state.spaces[2].audio.items
        assert item["id"] not in _app.state.spaces[2].translation.items


async def test_saved_history_search(review):
    import json

    _app, login = review
    c = await login("bob")
    page = await get(c, "entries?view=all&limit=100")
    read = next(item for item in page["items"] if item["status"] == "read")
    keyword = read["title"].split()[0].swapcase()
    params = {"view": "all", "search": keyword}
    results = (await c.get("entries", params=params)).raise_for_status().json()
    assert read["id"] in {r["id"] for r in results["items"]}
    snapshot = (
        (await c.get("listening/snapshot", params=params)).raise_for_status().json()
    )
    assert snapshot["total"] == results["total"]
    assert [r["id"] for r in snapshot["rows"]][:30] == [
        r["id"] for r in results["items"]
    ]
    assert (await get(c, "entries?view=all&search=missingkeywordxyz"))["total"] == 0
    for bad in ("", "    ", "x" * 121):
        assert (
            await c.get("entries", params={"view": "all", "search": bad})
        ).status_code == 422
    settings = {
        "reader.searches": json.dumps([{"query": keyword, "total": results["total"]}])
    }
    assert (await c.put("preferences", json=settings)).is_success
    assert (await get(c, "auth/session"))["preferences"]["reader.searches"] == settings[
        "reader.searches"
    ]
    other = await login("alice")
    assert "reader.searches" not in (await get(other, "auth/session"))["preferences"]
    assert (await c.put("preferences", json={"reader.searches": "[]"})).is_success
