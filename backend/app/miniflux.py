from datetime import UTC, datetime
from typing import Literal
from urllib.parse import urlsplit

import httpx
from bs4 import BeautifulSoup
from pydantic import BaseModel, PositiveInt

from .mock_miniflux import fixture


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
    activity: dict[str, datetime] = {}


class Detail(Entry):
    historyAvailable: bool = True
    contentText: str


class Page(BaseModel):
    historyAvailable: bool = True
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


def fetch(path, **params):
    with httpx.Client(
        base_url="https://mock.invalid/v1/",
        transport=httpx.MockTransport(fixture),
        timeout=5,
        trust_env=False,
        headers={"X-Auth-Token": "synthetic"},
    ) as client:
        return client.get(path, params=params).raise_for_status().json()
