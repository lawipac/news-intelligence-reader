"""Run with python -m app.compatibility. No production transport or config."""

import asyncio
import json
import re

import httpx

from .live_miniflux import offline_source


async def verify(source):
    report = {"transport": "mock", "checks": {}}
    checks = report["checks"]

    async def probe(name, read, validate):
        try:
            async with asyncio.timeout(15):
                result = await read()
                if not validate(result):
                    raise ValueError
                checks[name] = "pass"
                return result
        except httpx.HTTPStatusError as exc:
            checks[name] = f"HTTP {exc.response.status_code}"
            if exc.response.status_code in (401, 403, 429):
                raise
        except (
            httpx.HTTPError,
            ValueError,
            KeyError,
            IndexError,
            TypeError,
            AttributeError,
            TimeoutError,
        ):
            checks[name] = "failed"
        return None

    try:
        version = await probe(
            "version",
            lambda: source.get("version"),
            lambda x: (
                isinstance(x["version"], str)
                and re.fullmatch(r"v?\d{1,4}\.\d{1,4}\.\d{1,4}", x["version"])
            ),
        )
        if version:
            report["fixtureVersion"] = version["version"]
        await probe(
            "authentication",
            lambda: source.get("me"),
            lambda x: type(x["id"]) is int and x["id"] > 0,
        )
        cats = await probe(
            "categories", source.categories, lambda x: isinstance(x, list)
        )
        for view in ("all", "unread", "starred"):
            page = await probe(
                view,
                lambda view=view: source.entries(view, None, 2, 0),
                lambda p: len(p.items) == min(2, p.total),
            )
            if view == "all" and page and page.items:
                item = page.items[0]
                await probe(
                    "detail",
                    lambda item=item: source.entry(item.id),
                    lambda d, item=item: d.id == item.id and d.status == item.status,
                )
                checks["timestamps"] = (
                    "pass" if item.createdAt and item.publishedAt else "unavailable"
                )
                if page.total > 2:
                    await probe(
                        "pagination",
                        lambda: source.entries("all", None, 1, 2),
                        lambda p, page=page: (
                            p.items[0].id not in {r.id for r in page.items}
                        ),
                    )
        if cats:
            await probe(
                "category",
                lambda: source.entries("unread", cats[0].id, 2, 0),
                lambda p: len(p.items) == min(2, p.total),
            )
        counts = await probe(
            "counts",
            lambda: source.counts(cats[0].id if cats else None),
            lambda d: (
                d["unread"] >= d["starredUnread"]
                and all(n is not None for n in d["categories"].values())
            ),
        )
        if counts:
            report["counterStrategy"] = counts["strategy"]
        for name in ("detail", "timestamps", "pagination", "category"):
            checks.setdefault(name, "skipped")
    except httpx.HTTPStatusError:
        report["stopped"] = True
    return report


if __name__ == "__main__":
    report = asyncio.run(verify(offline_source()))
    print(json.dumps(report, indent=2))
    raise SystemExit(int(any(v != "pass" for v in report["checks"].values())))
