"""Bounded counter aggregation. Cache only numeric projections."""

import asyncio
import time

import httpx

MAX_FALLBACK = 12


def number(value):
    if type(value) is not int or value < 0:
        raise ValueError
    return value


class CountService:
    def __init__(self, source):
        self.source = source
        self.mapping = None
        self.cached = None
        self.lock = asyncio.Lock()

    async def total(self, category=None, star=False):
        path = f"categories/{category}/entries" if category else "entries"
        data = await self.source.get(
            path,
            status="unread",
            offset=0,
            limit=1,
            **({"starred": "true"} if star else {}),
        )
        total = number(data["total"])
        rows = data["entries"]
        if not isinstance(rows, list) or bool(total) != bool(rows):
            raise ValueError
        if rows and (
            rows[0]["status"] != "unread" or (star and rows[0]["starred"] is not True)
        ):
            raise ValueError
        if (
            rows
            and category
            and str(rows[0]["feed"]["category"]["id"]) != str(category)
        ):
            raise ValueError
        return total

    async def aggregate(self, ids, expected, refresh):
        if refresh or not self.mapping or time.monotonic() >= self.mapping[0]:
            feeds = await self.source.get("feeds")
            mapping = {
                str(number(f["id"])): str(number(f["category"]["id"])) for f in feeds
            }
            if len(mapping) != len(feeds) or not mapping:
                raise ValueError
            self.mapping = (time.monotonic() + 300, mapping)
        mapping = self.mapping[1]
        counters = (await self.source.get("feeds/counters"))["unreads"]
        if not isinstance(counters, dict) or counters.keys() != mapping.keys():
            raise ValueError
        result = dict.fromkeys(ids, 0)
        for key, value in counters.items():
            result[mapping[key]] += number(value)
        if sum(result.values()) != expected:
            raise ValueError
        return result

    async def load(self, refresh):
        unread = await self.total()
        starred = await self.total(star=True)
        if starred > unread:
            raise ValueError
        ids = [str(c.id) for c in await self.source.categories()]
        try:
            strategy = "feed counters"
            categories = await self.aggregate(ids, unread, refresh)
        except (KeyError, TypeError, ValueError, httpx.HTTPStatusError) as exc:
            if isinstance(
                exc, httpx.HTTPStatusError
            ) and exc.response.status_code not in (404, 405):
                raise
            strategy = "category totals"
            categories = dict.fromkeys(ids)
            for key in ids[:MAX_FALLBACK]:
                try:
                    categories[key] = await self.total(key)
                except (KeyError, TypeError, ValueError):
                    continue
                except httpx.HTTPStatusError as err:
                    if err.response.status_code != 404:
                        raise
        return {
            "strategy": strategy,
            "unread": unread,
            "starredUnread": starred,
            "categories": categories,
            "starredCategories": {},
        }

    async def read(self, category=None, refresh=False):
        async with self.lock:
            if refresh or not self.cached or time.monotonic() >= self.cached[0]:
                self.cached = (time.monotonic() + 30, await self.load(refresh))
            data = self.cached[1]
            if (
                category
                and str(category) in data["categories"]
                and str(category) not in data["starredCategories"]
            ):
                data["starredCategories"][str(category)] = await self.total(
                    category, True
                )
            return {**data, "starredCategories": data["starredCategories"].copy()}
