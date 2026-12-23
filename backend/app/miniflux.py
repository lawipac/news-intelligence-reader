import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

import httpx
from bs4 import BeautifulSoup
from pydantic import BaseModel, PositiveInt


class Category(BaseModel):
    id: PositiveInt
    title: str


class Entry(BaseModel):
    id: PositiveInt
    feedId: PositiveInt
    categoryId: PositiveInt | None
    sourceTitle: str
    title: str
    excerpt: str
    originalUrl: str | None
    publishedAt: datetime | None
    createdAt: datetime | None
    language: str | None
    status: Literal["read", "unread"]
    starred: bool


class Detail(Entry):
    contentText: str


class Page(BaseModel):
    total: int
    offset: int
    limit: int
    items: list[Entry]


def plain(raw):
    if not raw:
        return ""
    if not isinstance(raw, str):
        raise TypeError
    soup = BeautifulSoup(raw[:500000], "html.parser")
    for node in soup.select("script,style,iframe,object,svg,template,noscript,head"):
        node.decompose()
    return " ".join(soup.get_text(" ", strip=True).split())


def link(url):
    try:
        if not isinstance(url, str) or any(
            c.isspace() or ord(c) < 32 or c in "\\<>" for c in url
        ):
            return None
        p = urlsplit(url)
        if (
            p.scheme in ("http", "https")
            and p.hostname
            and p.username is None
            and not p.query
            and not p.fragment
        ):
            return url
    except ValueError:
        pass
    return None


def date(value):
    try:
        d = datetime.fromisoformat(value)
        if d.tzinfo:
            return d.astimezone(UTC)
    except (ValueError, TypeError, OverflowError):
        pass
    return None


def project(row, detail=False):
    text = plain(row.get("content"))
    excerpt = text
    if len(text) > 350:
        cut = text.rfind(" ", 250, 350)
        excerpt = text[: cut if cut > 0 else 350] + "…"
    feed = row["feed"]
    return (Detail if detail else Entry)(
        id=row["id"],
        feedId=row["feed_id"],
        categoryId=(feed.get("category") or {}).get("id"),
        sourceTitle=plain(feed.get("title")) or "Unknown source",
        title=plain(row.get("title")) or "Untitled",
        excerpt=excerpt,
        originalUrl=link(row.get("url")),
        publishedAt=date(row.get("published_at")),
        createdAt=date(row.get("created_at")),
        language=row.get("language"),
        status=row["status"],
        starred=row["starred"],
        **({"contentText": text} if detail else {}),
    )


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


def fixture(request):
    cats = json.loads(
        (Path(__file__).parents[2] / "tests/fixtures/categories.json").read_text(
            encoding="utf8"
        )
    )
    path = request.url.path
    if path == "/v1/categories":
        return httpx.Response(200, json=cats)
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
                "published_at": (now - timedelta(minutes=18 + i * 47)).isoformat(),
                "status": "read" if i % 5 == 4 else "unread",
                "starred": i % 4 == 1,
                "feed": {"title": source, "category": cats[j % len(cats)]},
            }
        )
    if rows:
        rows[-1]["published_at"] = (now + timedelta(days=2)).isoformat()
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


def fetch(path, **params):
    with httpx.Client(
        base_url="https://mock.invalid/v1/",
        transport=httpx.MockTransport(fixture),
        timeout=15,
        trust_env=False,
        headers={"X-Auth-Token": "synthetic"},
    ) as client:
        return client.get(path, params=params).raise_for_status().json()
