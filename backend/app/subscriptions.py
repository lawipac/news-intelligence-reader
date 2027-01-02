"""Validated subscription operations and portable OPML for authenticated Reader users."""

import re
from urllib.parse import urlsplit
from xml.etree import ElementTree as ET

from fastapi import HTTPException
from pydantic import BaseModel, Field, PositiveInt, StrictBool


def require(condition, message="Check the supplied values", code=422):
    if not condition:
        raise HTTPException(code, message)


def public_url(value):
    # Never render credentials, opaque path tokens, query strings, or private feeds.
    try:
        if not isinstance(value, str) or any(
            ch.isspace() or ord(ch) < 32 for ch in value
        ):
            return None
        p = urlsplit(value)
        if (
            p.scheme not in ("https", "http")
            or not p.hostname
            or p.port not in (None,443 if p.scheme=="https" else 80)
            or p.username is not None
            or p.query
            or p.fragment
        ):
            return None
        if not re.fullmatch(
            r"[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}", p.hostname
        ) or p.hostname.endswith((".local", ".internal",".localhost",".home",".lan",".arpa")):
            return None
        if not re.fullmatch(r"(?:/[\w.~-]{0,48}){0,10}", p.path) or re.search(
            r"[A-Za-z0-9_-]{24,}|(?:token|secret|private|password)",
            p.path,
            re.IGNORECASE,
        ):
            return None
        return f"{p.scheme}://{p.hostname}{p.path}"
    except (TypeError, ValueError):
        return None


def checked_url(value):
    u = public_url(value)
    require(
        u,
        "Use a public HTTP(S) address without credentials, private tokens, or query parameters.",
    )
    return u


def title(value):
    require(
        isinstance(value, str)
        and 0 < len(value.strip()) <= 180
        and not re.search(r"[\x00-\x1f]", value),
        "Enter a title of up to 180 characters.",
    )
    return value.strip()


class Change(BaseModel, extra="forbid"):
    title: str | None = Field(None, max_length=180)
    url: str | None = Field(None, max_length=1024)
    category: PositiveInt | None = None
    disabled: StrictBool | None = None
    hidden: StrictBool | None = None
    ids: list[PositiveInt] = Field(default_factory=list, max_length=500)
    confirm: PositiveInt | None = None


class Import(BaseModel, extra="forbid"):
    xml: str = Field(max_length=524288, min_length=1)
    confirm: str | None = Field(None, max_length=64)


def parse_opml(xml, *, validate_url=public_url):
    require(
        len(xml.encode()) <= 524288 and "<!" not in xml,
        "Use OPML under 512 KiB without DTDs or entities.",
    )
    try:
        root = ET.fromstring(xml)
    except (ET.ParseError, ValueError):
        raise HTTPException(422, "Invalid OPML") from None
    require(root.tag == "opml" and root.find("body") is not None, "Missing OPML body")
    require(sum(1 for _ in root.iter()) <= 1500, "Too many outlines")

    def walk(node, category="", depth=0):
        require(depth <= 8, "Excessive nesting")
        for child in node.findall("outline"):
            label = child.get("text") or child.get("title") or ""
            if "xmlUrl" in child.attrib:
                yield category, label, validate_url(child.get("xmlUrl"))
            else:
                yield from walk(child, title(label), depth + 1)

    rows = list(walk(root.find("body")))
    require(0 < len(rows) <= 500, "Select an OPML with 1–500 feeds")
    return rows


def export_opml(catalog):
    root = ET.Element("opml", version="2.0")
    body = ET.SubElement(root, "body")
    nodes = {
        c["id"]: ET.SubElement(body, "outline", text=c["title"])
        for c in catalog["categories"]
    }
    excluded = 0
    for f in catalog["feeds"]:
        if f["url"]:
            ET.SubElement(
                nodes[f["category"]],
                "outline",
                type="rss",
                text=f["title"],
                xmlUrl=f["url"],
            )
        else:
            excluded += 1
    return {"xml": ET.tostring(root, encoding="unicode"), "excluded": excluded}


class Catalog:
    def __init__(self, call):
        self.call = call

    def list(self):
        categories = self.call("categories?counts=true")
        counts = self.call("feeds/counters")["unreads"]
        feeds = []
        for f in self.call("feeds"):
            feeds.append(
                {
                    "id": f["id"],
                    "title": f["title"],
                    "category": f["category"]["id"],
                    "url": public_url(f["feed_url"]),
                    "disabled": f["disabled"],
                    "hidden": f["hide_globally"],
                    "checked": f.get("checked_at"),
                    "errors": f.get("parsing_error_count", 0),
                    "error": "Feed parsing failed. Check the source and retry."
                    if f.get("parsing_error_count")
                    else "",
                    "unread": counts.get(str(f["id"]), 0),
                }
            )
        return {
            "categories": [
                {"id": c["id"], "title": c["title"], "hidden": c["hide_globally"]}
                for c in categories
            ],
            "feeds": feeds,
        }

    def update(self, kind, index, changes):
        path = f"{kind}/{index}"
        self.call(path, "PUT", changes)
        # Miniflux does not provide GET category by ID.
        if kind == "feeds":
            row = self.call(path)
            row["category_id"] = row["category"]["id"]
        else:
            row = next((r for r in self.call("categories") if r["id"] == index), {})
        require(
            all(row.get(k) == v for k, v in changes.items()),
            "Update not confirmed. Refresh before retrying.",
            409,
        )

    def add(self, url, category, label):
        require(category, "Choose a category")
        target = checked_url(url)
        if label:
            label = title(label)
        result = self.call(
            "feeds", "POST", {"category_id": category, "feed_url": target}
        )
        i = result["feed_id"]
        row = self.call(f"feeds/{i}")
        require(
            row["feed_url"] == target and row["category"]["id"] == category,
            "Subscription changed. Check the list.",
            409,
        )
        if label:
            self.update("feeds", i, {"title": label})
        return i

    def apply(self, action, i, c):
        if action == "discover":
            rows = self.call("discover", "POST", {"url": checked_url(c.url)})
            return {
                "choices": [
                    {
                        "title": x["title"],
                        "url": public_url(x["url"]),
                        "type": x["type"],
                    }
                    for x in rows
                    if public_url(x["url"])
                ]
            }
        if action == "subscribe":
            return {"created": self.add(c.url, c.category, c.title)}
        if action == "new-category":
            label = title(c.title)
            row = self.call(
                "categories", "POST", {"title": label, "hide_globally": bool(c.hidden)}
            )
            require(
                any(
                    r["id"] == row["id"] and r["title"] == label
                    for r in self.call("categories")
                ),
                "Creation uncertain",
                409,
            )
            return {"created": row["id"]}
        if action in ("edit-feed", "edit-category"):
            changes = {}
            if c.title is not None:
                changes["title"] = title(c.title)
            if c.hidden is not None:
                changes["hide_globally"] = c.hidden
            if action == "edit-feed":
                if c.url is not None:
                    changes["feed_url"] = checked_url(c.url)
                if c.category:
                    changes["category_id"] = c.category
                if c.disabled is not None:
                    changes["disabled"] = c.disabled
            require(changes)
            self.update("feeds" if action == "edit-feed" else "categories", i, changes)
        elif action in ("refresh", "refresh-all"):
            self.call(
                f"feeds/{i}/refresh" if action == "refresh" else "feeds/refresh", "PUT"
            )
            return {
                "message": "Eligible refresh requested"
                if action == "refresh-all"
                else "Refresh requested"
            }
        elif action in ("move", "delete-category"):
            ids = set(c.ids)
            if action == "move":
                require(ids, "Select at least one subscription.")
            if action == "delete-category":
                require(c.confirm == i and i != c.category)
                require(len(self.call("categories")) > 1, "Keep at least one category.")
                ids = {f["id"] for f in self.call(f"categories/{i}/feeds")}
            if ids:
                require(c.category, "Select a destination for all feeds")
                for n, fid in enumerate(sorted(ids)):
                    try:
                        self.update("feeds", fid, {"category_id": c.category})
                    except HTTPException:
                        raise HTTPException(
                            409,
                            f"{n} moves confirmed. Refresh and review the remainder.",
                        ) from None
            if action == "delete-category":
                require(
                    not self.call(f"categories/{i}/feeds"),
                    "Category changed. Deletion stopped.",
                    409,
                )
                self.call(f"categories/{i}", "DELETE")
                require(
                    all(r["id"] != i for r in self.call("categories")),
                    "Deletion uncertain",
                    409,
                )
        elif action == "unsubscribe":
            require(i == c.confirm)
            self.call(f"feeds/{i}", "DELETE")
            require(
                all(f["id"] != i for f in self.call("feeds")), "Removal uncertain", 409
            )
        else:
            raise HTTPException(404, "Unknown operation")
        return {"message": "Confirmed"}
