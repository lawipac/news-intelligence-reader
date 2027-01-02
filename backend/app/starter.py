"""Portable subscription snapshots. Never import upstream settings or article data."""

import re
from xml.etree import ElementTree as ET

from .subscriptions import export_opml, parse_opml, public_url, require, title

# Reviewed public selectors only. Compare the entire XML-decoded URL so that
# extra parameters, alternate hosts and encoded delimiters cannot pass.
PUBLIC_SELECTORS = frozenset(
    {
        "https://www.itnews.com.au/RSS/rss.ashx?type=Category&ID=406",
        "https://www.itnews.com.au/RSS/rss.ashx?type=Category&ID=37",
        "https://www.ft.com/news-feed?format=rss",
        (
            "https://api.theregister.com/api/v1/article?query=tag:security"
            "&orderBy=published&site_id=2&remapper=rss&limit=25"
        ),
    }
)


def starter_url(value):
    if not isinstance(value, str):
        return None
    if "?" in value or "#" in value:
        return value if value in PUBLIC_SELECTORS else None
    return public_url(value)


def snapshot(xml):
    rows = parse_opml(xml, validate_url=starter_url)
    body = ET.fromstring(xml).find("body")
    names = {}
    for node in body:
        require(
            node.tag == "outline"
            and "xmlUrl" not in node.attrib
            and all(
                child.tag == "outline" and "xmlUrl" in child.attrib and not len(child)
                for child in node
            ),
            "Use one category level with feeds underneath.",
        )
        name = title(node.get("text") or node.get("title"))
        require(
            name.casefold() not in {s.casefold() for s in names}, "Duplicate category"
        )
        names[name] = len(names) + 1
    require(len(names) <= 100, "Too many categories")
    feeds = []
    seen = set()
    for category, label, url in rows:
        require(
            url
            and url.startswith("https://")
            and url not in seen
            and not re.search(
                r"(?i)(?:^|\.)(?:nip\.io|sslip\.io|localtest\.me)$", url.split("/")[2]
            ),
            "Use unique public HTTPS feeds without credentials or unapproved parameters.",
        )
        feeds.append({"title": title(label), "category": names[category], "url": url})
        seen.add(url)
    categories = [{"id": i, "title": name} for name, i in names.items()]
    return {"categories": categories, "feeds": feeds}


def capture(categories, feeds):
    clean = {
        "categories": [{"id": c["id"], "title": title(c["title"])} for c in categories],
        "feeds": [
            {
                "title": title(f["title"]),
                "category": f["category"]["id"],
                "url": starter_url(f["feed_url"]),
            }
            for f in feeds
        ],
    }
    result = export_opml(clean)
    require(
        not result["excluded"],
        "Remove private or unsupported subscriptions before capture.",
    )
    return snapshot(result["xml"])


def initialize(client, token, library):
    headers = {"X-Auth-Token": token}

    def request(method, path, **kwargs):
        result = client.request(method, "/v1/" + path, headers=headers, **kwargs)
        require(
            result.status_code in (200, 201, 204),
            "Subscription setup pending. Retry to resume.",
            503,
        )
        return result

    cats = request("GET", "categories").json()
    feeds = request("GET", "feeds").json()
    names = [c["title"] for c in library["categories"]]
    if (
        len(cats) == 1
        and not feeds
        and cats[0]["title"] == "All"
        and "All" not in names
    ):
        request("PUT", f"categories/{cats[0]['id']}", json={"title": names[0]})
        cats = request("GET", "categories").json()
    for name in names:
        if not any(c["title"] == name for c in cats):
            request("POST", "categories", json={"title": name})
    present = {f["feed_url"] for f in feeds}
    missing = [f for f in library["feeds"] if f["url"] not in present]
    if missing:
        xml = export_opml(library | {"feeds": missing})["xml"]
        request("POST", "import", content=xml.encode())
    actual = {
        (f["feed_url"], f["category"]["title"]) for f in request("GET", "feeds").json()
    }
    require(
        all((f["url"], names[f["category"] - 1]) in actual for f in library["feeds"])
        and set(names) <= {c["title"] for c in request("GET", "categories").json()},
        "Subscription setup incomplete. Retry to resume.",
        503,
    )
