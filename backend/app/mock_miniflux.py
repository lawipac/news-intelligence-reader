import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from threading import Lock

import httpx

stories = [
    (
        "The Circuit",
        "A smaller chip brings language models closer to the edge",
        "Engineers are rethinking how much memory a language model needs. A new generation of processors could put more of the work on the device in your pocket.",
    ),
    (
        "Market Journal",
        "Why the next wave of investment is heading to regional Australia",
        "Lower land costs and access to renewable energy are drawing manufacturers beyond the capital cities. Local councils are weighing the pressure on housing and transport.",
    ),
    (
        "Signal Desk",
        "Passkeys arrive at the office, one device at a time",
        "A pilot program offers a glimpse of how teams are handling shared computers and lost phones.",
    ),
    (
        "Evidence Review",
        "What the latest commuting figures actually measure",
        "A closer look at the sample shows why a trip and a passenger are two different units.",
    ),
    (
        "Ledger Weekly",
        "The quiet shift to instant settlement",
        "Small businesses are testing new ways to reconcile payments as soon as funds arrive.",
    ),
    (
        "City Works",
        "Inside the tunnels beneath a growing city",
        "A maintenance crew has just four hours each night to inspect the line before the first morning train.",
    ),
    (
        "Harbour Notes",
        "A dawn walk along the western harbour",
        "悉尼的清晨 · Fishing boats pass the old wharf as the first ferry rounds the headland.",
    ),
]


sample_time = datetime.now(UTC)


def samples():
    cats = json.loads(
        (Path(__file__).parents[2] / "tests/fixtures/categories.json").read_text(
            encoding="utf8"
        )
    )
    rows = []
    now = sample_time
    for i in range(49 if cats else 0):
        j = i % len(stories)
        source, title, body = stories[j]
        if i >= len(stories):
            title = f"{cats[j]['title']} weekly briefing · Edition {i // len(stories)}"
        rows.append(
            {
                "id": i + 1,
                "feed_id": j + 1,
                "title": title,
                "content": f"<p>{body}</p><p>From the sample archive · Issue {i + 1}. This synthetic feed ends here.</p>",
                "url": f"https://example.com/story/{i + 1}",
                "created_at": (now - timedelta(minutes=10 + i * 47)).isoformat(),
                "published_at": (now - timedelta(minutes=18 + i * 47)).isoformat(),
                "status": "read" if i % 5 == 4 else "unread",
                "starred": i % 4 == 1,
                "feed": {"title": source, "category": cats[j % len(cats)]},
            }
        )
    if rows:
        rows[-1]["published_at"] = (now + timedelta(days=2)).isoformat()

    return cats, rows


categories, initial = samples()
state = {}
mutex = Lock()


def snapshot():
    with mutex:
        return [row | state.get(row["id"], {}) for row in initial]


def counts():
    by_category = {str(c["id"]): 0 for c in categories}
    starred = by_category.copy()
    for row in snapshot():
        if row["status"] == "unread":
            key = str(row["feed"]["category"]["id"])
            by_category[key] += 1
            if row["starred"]:
                starred[key] += 1
    return {
        "unread": sum(by_category.values()),
        "starredUnread": sum(starred.values()),
        "categories": by_category,
        "starredCategories": starred,
    }


def fixture(request, source=None):
    path = request.url.path
    if request.method != "GET":
        return httpx.Response(405)
    if path == "/v1/categories":
        return httpx.Response(200, json=categories)
    rows = snapshot() if source is None else list(source)
    if path.startswith("/v1/entries/"):
        return (
            httpx.Response(
                200, json=next(r for r in rows if r["id"] == int(path.split("/")[-1]))
            )
            if path.split("/")[-1] in {str(r["id"]) for r in rows}
            else httpx.Response(404)
        )
    q = request.url.params
    if path.startswith("/v1/categories/"):
        rows = [
            r for r in rows if r["feed"]["category"]["id"] == int(path.split("/")[3])
        ]
    rows = [
        r
        for r in rows
        if r["status"] == q.get("status", r["status"])
        and ("starred" not in q or r["starred"])
    ]
    rows.sort(key=lambda r: r["published_at"], reverse=True)
    start = int(q["offset"])
    return httpx.Response(
        200, json={"total": len(rows), "entries": rows[start : start + int(q["limit"])]}
    )


async def change(entry_id, field, desired):
    # The mock bookmark endpoint only toggles. Never retry this call.
    with mutex:
        row = next(r for r in initial if r["id"] == entry_id)
        overrides = state.setdefault(entry_id, {})
        if field == "starred":
            overrides[field] = not overrides.get(field, row[field])
        else:
            overrides["status"] = desired


def preview_fixture(request):
    """An independent synthetic REST contract, unaffected by sample edits."""
    if request.method != "GET":
        return httpx.Response(405)
    path = request.url.path
    if path == "/v1/version":
        return httpx.Response(200, json={"version": "0.0.0"})
    if path == "/v1/me":
        return httpx.Response(200, json={"id": 1, "custom_js": "PRIVATE_FIXTURE"})
    if path == "/v1/feeds":
        feeds = {
            r["feed_id"]: {
                "id": r["feed_id"],
                "category": r["feed"]["category"],
                "password": "PRIVATE_FIXTURE",
            }
            for r in initial
        }
        return httpx.Response(200, json=list(feeds.values()))
    if path == "/v1/feeds/counters":
        unread = {}
        for row in initial:
            key = str(row["feed_id"])
            unread[key] = unread.get(key, 0) + int(row["status"] == "unread")
        return httpx.Response(200, json={"unreads": unread})
    return fixture(request, initial)
