"""Check the 2.3.5 REST contract. Offline unless explicitly authorized and configured."""

import argparse
import asyncio
import json

import httpx

from . import verification_http as wire
from .config import Endpoint
from .count_service import native_counts, number
from .miniflux import date, project
from .mock_miniflux import verification_fixture

VERSION = "2.3.5"
COMMIT = "faecfa2fac61a91f4f69550bb1afd506c4b51749"
CHECKS = (
    "version",
    "authentication",
    "categories",
    "native_counts",
    "unfiltered_unread",
    "unread",
    "all",
    "read",
    "starred",
    "starred_unread",
    "visibility",
    "ordering",
    "pagination",
    "category_unread",
    "category_starred",
    "category_starred_unread",
    "category_count",
    "detail",
    "timestamps",
    "state_preserved",
)


def require(condition):
    if not condition:
        raise wire.StopVerification("contract_mismatch")


def positive(value):
    require(type(value) is int and value > 0)
    return value


def category_map(rows):
    require(isinstance(rows, list))
    result = {}
    for row in rows:
        key = positive(row["id"])
        require(
            key not in result
            and isinstance(row["title"], str)
            and type(row["hide_globally"]) is bool
        )
        result[key] = row["hide_globally"]
    return result


def state(row):
    require(row["status"] in ("read", "unread") and type(row["starred"]) is bool)
    return positive(row["id"]), row["status"], row["starred"]


class Checks:
    def __init__(self, client):
        self.client = client
        self.current = "version"
        self.results = dict.fromkeys(CHECKS, "skipped")
        self.report = {
            "transport": "mock"
            if isinstance(client.transport, httpx.MockTransport)
            else "live",
            "checks": self.results,
        }
        self.hidden = {}

    def mark(self, name, outcome="pass"):
        self.current = name
        self.results[name] = outcome

    async def identity(self):
        version = await self.client.get("version")
        commit = version["commit"]
        if (
            version["version"] != VERSION
            or not isinstance(commit, str)
            or not 8 <= len(commit) <= 40
            or not COMMIT.startswith(commit)
        ):
            raise wire.StopVerification("release_mismatch")
        self.mark("version")
        self.report.update(version=VERSION, commit=COMMIT[:8])
        self.current = "authentication"
        profile = await self.client.get("me")
        positive(profile["id"])
        if profile.get("username") != "dev":
            raise wire.StopVerification("account_mismatch")
        self.mark("authentication")

    async def categories(self):
        self.current = "categories"
        self.hidden = category_map(await self.client.get("categories"))
        self.mark("categories", "pass" if self.hidden else "inconclusive")
        self.current = "native_counts"
        try:
            rows = await self.client.get("categories", counts="true", optional=True)
            require(category_map(rows) == self.hidden)
            if rows and any(
                "total_unread" not in row or "feed_count" not in row for row in rows
            ):
                raise wire.Unsupported
            totals = native_counts(rows)
            for row in rows:
                number(row["feed_count"])
            self.mark("native_counts", "pass" if rows else "inconclusive")
            return totals
        except wire.Unsupported:
            self.mark("native_counts", "unsupported")
            return None

    async def page(
        self, name, *, category=None, visible=True, limit=5, offset=0, **filters
    ):
        self.current = name
        path = f"categories/{category}/entries" if category else "entries"
        if visible and not category:
            filters["globally_visible"] = "true"
        try:
            data = await self.client.get(
                path,
                limit=limit,
                offset=offset,
                order="published_at",
                direction="desc",
                optional=name
                in (
                    "starred",
                    "starred_unread",
                    "category_starred",
                    "category_starred_unread",
                ),
                **filters,
            )
        except wire.Unsupported:
            self.mark(name, "unsupported")
            return None, []
        total = number(data["total"])
        rows = data["entries"] if data["entries"] is not None or total else []
        require(
            isinstance(rows, list) and len(rows) == min(limit, max(total - offset, 0))
        )
        seen = set()
        for row in rows:
            key, status, starred = state(row)
            require(key not in seen)
            seen.add(key)
            require(
                status == filters.get("status", status)
                and ("starred" not in filters or starred)
            )
            feed = row["feed"]
            cid = positive(feed["category"]["id"])
            require(cid in self.hidden and (not category or category == cid))
            if visible and not category:
                require(not self.hidden[cid] and not feed.get("hide_globally", False))
            project(row)
        self.mark(name, "pass" if rows else "inconclusive")
        return total, rows

    async def detail(self, row):
        before = state(row)
        path = f"entries/{before[0]}"
        self.current = "detail"
        first = await self.client.get(path)
        self.current = "state_preserved"
        if state(first) != before:
            raise wire.StopVerification("state_changed")
        self.current = "detail"
        item = project(first, True)
        require(
            item.feedId == row["feed_id"]
            and item.categoryId == row["feed"]["category"]["id"]
        )
        self.mark("detail", "pass" if item.contentText else "inconclusive")
        self.mark(
            "timestamps",
            "pass" if item.createdAt and item.publishedAt else "inconclusive",
        )
        self.current = "state_preserved"
        if state(await self.client.get(path)) != before:
            raise wire.StopVerification("state_changed")
        self.mark("state_preserved")

    async def run(self):
        await self.identity()
        counts = await self.categories()
        full, unfiltered = await self.page(
            "unfiltered_unread", visible=False, status="unread", limit=1
        )
        visible, unread = await self.page("unread", status="unread")
        _, all_rows = await self.page("all")
        await self.page("read", status="read")
        await self.page("starred", starred="true")
        _, starred_unread = await self.page(
            "starred_unread", starred="true", status="unread"
        )
        hidden_example = any(
            self.hidden[r["feed"]["category"]["id"]] or r["feed"].get("hide_globally")
            for r in unfiltered
        )
        self.mark(
            "visibility",
            "pass" if full > visible and hidden_example else "inconclusive",
        )
        if counts is not None and sum(counts.values()) != full:
            self.mark("native_counts", "inconclusive")
        dates = [date(r.get("published_at")) for r in all_rows]
        self.mark("ordering", "inconclusive")
        if len(dates) > 1 and all(dates):
            require(dates == sorted(dates, reverse=True))
            self.mark("ordering")
        if len(all_rows) == 5:
            _, second = await self.page("pagination", offset=5)
            if {r["id"] for r in all_rows}.intersection(r["id"] for r in second):
                self.mark("pagination", "inconclusive")
        chosen = (
            starred_unread[0]["feed"]["category"]["id"]
            if starred_unread
            else next((int(k) for k, v in (counts or {}).items() if v), None)
        )
        if not chosen and unread:
            chosen = unread[0]["feed"]["category"]["id"]
        if chosen:
            total, scoped = await self.page(
                "category_unread", category=chosen, status="unread"
            )
            if counts is not None:
                self.mark(
                    "category_count",
                    "pass" if total == counts[str(chosen)] else "inconclusive",
                )
            await self.page("category_starred", category=chosen, starred="true")
            await self.page(
                "category_starred_unread",
                category=chosen,
                starred="true",
                status="unread",
            )
            unread = unread or scoped
        if unread:
            await self.detail(unread[0])


async def verify(client):
    checks = Checks(client)
    try:
        async with asyncio.timeout(wire.TOTAL_SECONDS):
            await checks.run()
    except wire.StopVerification as error:
        checks.report["stop"] = str(error)
    except (TimeoutError, httpx.TimeoutException):
        checks.report["stop"] = "timeout"
    except httpx.HTTPError:
        checks.report["stop"] = "transport_error"
    except (
        TypeError,
        ValueError,
        KeyError,
        IndexError,
        AttributeError,
        OverflowError,
        RecursionError,
    ):
        checks.report["stop"] = "invalid_response"
    if "stop" in checks.report:
        checks.mark(checks.current, "fail")
    checks.report["requests"] = client.requests
    checks.report["result"] = (
        "failed"
        if "stop" in checks.report
        else ("pass" if set(checks.results.values()) == {"pass"} else "partial")
    )
    return checks.report


def offline_verifier(handler=verification_fixture):
    return wire.VerificationHTTP(
        Endpoint("https://preview.invalid", "synthetic"), httpx.MockTransport(handler)
    )


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument(
        "--live-read-only",
        action="store_true",
        help="Requires separate operator authorization and explicit process environment",
    )
    args = parser.parse_args(argv)
    try:
        client = wire.live_verifier() if args.live_read_only else offline_verifier()
        report = asyncio.run(verify(client))
    except (ValueError, RuntimeError, OSError):
        print(json.dumps({"result": "failed", "stop": "configuration_error"}))
        return 1
    print(json.dumps(report, indent=2))
    return {"pass": 0, "failed": 1, "partial": 2}[report["result"]]


if __name__ == "__main__":
    raise SystemExit(main())
