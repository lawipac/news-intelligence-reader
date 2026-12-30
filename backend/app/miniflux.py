import asyncio
import re
from abc import ABC, abstractmethod
from datetime import UTC, datetime
from typing import Literal
from urllib.parse import parse_qsl, urlencode, urlsplit

import httpx
from bs4 import BeautifulSoup, Comment, NavigableString
from pydantic import BaseModel, PositiveInt, StrictBool

from . import mock_miniflux as mock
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
    starred: StrictBool
    activity: dict[str, datetime] = {}


class Block(BaseModel):
    kind: Literal["paragraph", "heading", "quote", "bullet", "number", "row"]
    text: str


def blocks(raw):
    """Walk text in document order, including malformed or deeply nested feeds."""
    soup = BeautifulSoup((raw or "")[:500000], "html.parser")
    result = []
    parts = []
    kinds = {
        "p": "paragraph",
        "div": "paragraph",
        "blockquote": "quote",
        "li": "bullet",
        "tr": "row",
        **{f"h{i}": "heading" for i in range(1, 7)},
    }

    def flush(kind):
        text = "\n".join(
            " ".join(line.split()) for line in "".join(parts).split("\n")
        ).strip()
        if text:
            result.append(Block(kind=kind, text=text))
        parts.clear()

    stack = [(soup, "paragraph")]
    while stack:
        node, kind = stack.pop()
        if node is None:
            flush(kind)
        elif isinstance(node, Comment):
            continue
        elif isinstance(node, NavigableString):
            parts.append(str(node).replace("\n", " "))
        elif node.name in {
            "script",
            "style",
            "iframe",
            "object",
            "svg",
            "template",
            "noscript",
            "head",
            "form",
            "video",
            "audio",
        }:
            continue
        elif node.name == "br":
            parts.append("\n")
        else:
            if node.name in kinds:
                flush(kind)
                if node.name == "li" and node.parent.name == "ol":
                    kind = "number"
                elif kind == "paragraph" or node.name not in ("div", "p"):
                    kind = kinds[node.name]
                stack.append((None, kind))
            if node.name in ("td", "th"):
                parts.append("  |  " if parts and parts[-1].strip() else " ")
            stack.extend((child, kind) for child in reversed(node.contents))
    flush("paragraph")
    return result


class Detail(Entry):
    blocks: list[Block]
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


TRACKING_KEYS = {
    "at_medium",
    "at_campaign",
    "at_link_origin",
    "at_link_type",
    "at_format",
    "at_ptr_name",
    "at_bbc_team",
    "at_link_id",
    "fbclid",
    "gclid",
    "mc_cid",
    "mc_eid",
}


def article_query(query, *, host="", path=""):
    """Drop campaign metadata and rebuild only known public identifiers."""
    # FT sometimes appends its syndication flag with a second '?' even
    # when a linked video already has a query. Never forward that flag.
    if host in {"www.ft.com", "ig.ft.com", "www.youtube.com"}:
        query = re.sub(
            r"(?:^|[?&])syn-[0-9a-fA-F]{8}=[01](?:\?syn-[0-9a-fA-F]{8}=[01])?\Z",
            "",
            query,
        )
    video = host == "www.youtube.com" and path == "/watch"
    public = []
    for key, value in parse_qsl(
        query, keep_blank_values=True, strict_parsing=True, max_num_fields=32
    ):
        name = key.lower()
        if name.startswith("utm_") or name in TRACKING_KEYS:
            continue
        if host == "www.smh.com.au" and key == "ref" and value == "rss":
            continue
        if video:
            if any(k == key for k, _ in public) or not (
                (key == "v" and re.fullmatch(r"[A-Za-z0-9_-]{11}", value))
                or (key == "t" and re.fullmatch(r"[0-9]{1,8}s?", value))
            ):
                raise ValueError
            public.append((key, value))
            continue
        if (
            key not in {"id", "p", "page", "article_id"}
            or not value.isascii()
            or not value.isdecimal()
            or len(value) > 16
            or len(public) >= 3
        ):
            raise ValueError
        public.append((key, value))
    if video and "v" not in dict(public):
        raise ValueError
    return urlencode(public)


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
            and p.port != 0
            and "%" not in p.netloc
            and p.fragment in ("", "section", "comments", "top")
        ):
            return p._replace(
                query=article_query(p.query, host=p.hostname, path=p.path)
            ).geturl()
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
        **(
            {"contentText": text, "blocks": blocks(row.get("content"))}
            if detail
            else {}
        ),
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


def collection(category):
    return f"categories/{category}/entries" if category else "entries"


def list_params(view, limit, offset):
    filters = {
        "unread": {"status": "unread"},
        "read": {"status": "read"},
        "starred": {"starred": "true"},
        "all": {},
    }[view]
    return dict(
        limit=limit, offset=offset, order="published_at", direction="desc", **filters
    )


class ReaderSource(ABC):
    preview: bool

    @abstractmethod
    async def get(self, path, **params): ...

    @abstractmethod
    async def counts(self, category=None, refresh=False): ...

    async def categories(self, refresh=False):
        rows = await self.get("categories")
        if not isinstance(rows, list):
            raise TypeError
        return [Category(id=row["id"], title=plain(row["title"])) for row in rows]

    async def entries(self, view, category, limit, offset, *, search=None):
        params = list_params(view, limit, offset)
        if search:
            params["search"] = search
        if self.preview and category is None:
            params["globally_visible"] = "true"
        data = await self.get(collection(category), **params)
        if (
            not isinstance(data["entries"], list)
            or type(data["total"]) is not int
            or data["total"] < 0
        ):
            raise ValueError
        items = await asyncio.to_thread(
            lambda: [project(row) for row in data["entries"][:limit]]
        )
        if any(
            (category and item.categoryId != category)
            or (view in ("read", "unread") and item.status != view)
            or (view == "starred" and not item.starred)
            for item in items
        ):
            raise ValueError
        return Page(
            historyAvailable=True,
            total=data["total"],
            offset=offset,
            limit=limit,
            items=items,
        )

    async def entry(self, entry_id):
        item = await asyncio.to_thread(
            project, await self.get(f"entries/{entry_id}"), True
        )
        if item.id != entry_id:
            raise ValueError
        return item


class SampleReader(ReaderSource):
    preview = False

    async def get(self, path, **params):
        return await asyncio.to_thread(fetch, path, **params)

    async def counts(self, category=None, refresh=False):
        return mock.counts()
