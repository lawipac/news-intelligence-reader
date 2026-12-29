import json
import os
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
                "url": None
                if i == 3
                else f"https://example.com/story/{i + 1}?at_medium=RSS&at_campaign=rss",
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


categories, initial = (
    ([], []) if os.getenv("READER_PROFILE") == "container" else samples()
)
state = {}
mutex = Lock()


def snapshot():
    with mutex:
        return [row | state.get(row["id"], {}) for row in initial]


def counts(rows=None):
    by_category = {str(c["id"]): 0 for c in categories}
    starred = by_category.copy()
    for row in snapshot() if rows is None else rows:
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
    if query := q.get("search"):
        terms = query.casefold().split()

        def matches_search(row):
            text = (row["title"] + " " + row.get("content", "")).casefold()
            return all(term in text for term in terms)

        rows = [r for r in rows if matches_search(r)]
    if q.get("globally_visible") == "true":
        rows = [
            r
            for r in rows
            if not r["feed"].get("hide_globally")
            and not r["feed"]["category"].get("hide_globally")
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


def preview_fixture(request, source=None):
    """An independent synthetic REST contract, unaffected by sample edits."""
    if request.method != "GET":
        return httpx.Response(405)
    path = request.url.path
    rows = initial if source is None else source
    if path == "/v1/version":
        return httpx.Response(
            200,
            json={
                "version": "2.3.5",
                "commit": "faecfa2f",
                "build_date": "2026-11-01T03:55:08Z",
                "go_version": "go1.27.3",
            },
        )
    if path == "/v1/categories":
        result = []
        for cat in categories:
            group = [r for r in rows if r["feed"]["category"]["id"] == cat["id"]]
            hidden = bool(group and group[0]["feed"]["category"].get("hide_globally"))
            data = {**cat, "hide_globally": hidden}
            if request.url.params.get("counts") == "true":
                data.update(
                    feed_count=len({r["feed_id"] for r in group}),
                    total_unread=sum(r["status"] == "unread" for r in group),
                )
            result.append(data)
        return httpx.Response(200, json=result)
    if path == "/v1/me":
        return httpx.Response(
            200, json={"id": 1, "username": "dev", "custom_js": "PRIVATE_FIXTURE"}
        )
    if path == "/v1/feeds":
        feeds = {
            r["feed_id"]: {
                "id": r["feed_id"],
                "category": r["feed"]["category"],
                "password": "PRIVATE_FIXTURE",
            }
            for r in rows
        }
        return httpx.Response(200, json=list(feeds.values()))
    if path == "/v1/feeds/counters":
        unread = {}
        for row in rows:
            key = str(row["feed_id"])
            unread[key] = unread.get(key, 0) + int(row["status"] == "unread")
        return httpx.Response(200, json={"unreads": unread})
    return fixture(request, rows)


def verification_fixture(request):
    """Include both kinds of hidden content without changing the web preview."""
    rows = []
    for item in initial:
        category = item["feed"]["category"]
        feed = {
            **item["feed"],
            "hide_globally": item["feed_id"] == 6,
            "category": {**category, "hide_globally": category["id"] == 7},
        }
        rows.append({**item, "feed": feed})
    return preview_fixture(request, rows)
