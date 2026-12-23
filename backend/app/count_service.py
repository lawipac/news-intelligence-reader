"""Bounded counter aggregation. Cache only numeric projections."""

import asyncio
import time

import httpx

MAX_FALLBACK = 12


def number(value):
    if type(value) is not int or value < 0:
        raise ValueError
    return value


def native_counts(rows):
    if not isinstance(rows, list):
        raise TypeError
    result = {}
    for row in rows:
        key = number(row["id"])
        if not key or str(key) in result:
            raise ValueError
        result[str(key)] = number(row["total_unread"])
    return result


class CountService:
    def __init__(self, source):
        self.source = source
        self.mapping = None
        self.cached = None
        self.lock = asyncio.Lock()
        self.generation = 0
        self.dirty = False
        self.unread_dirty = False
        self.star_dirty = False

    def invalidate(self):
        self.generation += 1
        self.cached = None
        self.dirty = True

    def changed(self, before, after):
        if before.categoryId != after.categoryId or before.feedId != after.feedId:
            self.invalidate()
            return
        unread = before.status != after.status
        star = (before.starred and before.status == "unread") != (
            after.starred and after.status == "unread"
        )
        if unread or star:
            self.generation += 1
            self.dirty = True
            self.unread_dirty |= unread
            self.star_dirty |= star

    async def total(self, category=None, star=False, visible=True):
        path = f"categories/{category}/entries" if category else "entries"
        data = await self.source.get(
            path,
            status="unread",
            offset=0,
            limit=1,
            **({"globally_visible": "true"} if visible and category is None else {}),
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

    async def category_counts(self, ids, refresh):
        try:
            totals = native_counts(await self.source.get("categories", counts="true"))
            if set(totals) == set(ids):
                return "native category totals", totals
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code not in (400, 404, 405, 422):
                raise
        except (TypeError, ValueError, KeyError):
            pass
        # Feed counters include hidden subscriptions. Compare against the unfiltered total.
        try:
            return "feed counters", await self.aggregate(
                ids, await self.total(visible=False), refresh
            )
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code not in (404, 405):
                raise
        except (TypeError, ValueError, KeyError):
            pass
        categories = dict.fromkeys(ids)
        for key in ids[:MAX_FALLBACK]:
            try:
                categories[key] = await self.total(key)
            except (KeyError, TypeError, ValueError):
                continue
            except httpx.HTTPStatusError as err:
                if err.response.status_code != 404:
                    raise
        return "category totals", categories

    async def load(self, refresh):
        unread = await self.total()
        starred = await self.total(star=True)
        if starred > unread:
            raise ValueError
        ids = [str(c.id) for c in await self.source.categories()]
        strategy, categories = await self.category_counts(ids, refresh)
        return {
            "strategy": strategy,
            "unread": unread,
            "starredUnread": starred,
            "categories": categories,
            "starredCategories": {},
        }

    async def read(self, category=None, refresh=False):
        async with self.lock:
            generation = self.generation
            now = time.monotonic()
            if refresh or not self.cached or now >= self.cached[0]:
                data = await self.load(refresh)
                expires = now + 30
            else:
                expires, old = self.cached
                data = {**old, "starredCategories": old["starredCategories"].copy()}
                if self.unread_dirty:
                    data["unread"] = await self.total()
                    ids = [str(c.id) for c in await self.source.categories()]
                    data["strategy"], data["categories"] = await self.category_counts(
                        ids, False
                    )
                if self.star_dirty:
                    data["starredUnread"] = await self.total(star=True)
                    data["starredCategories"] = {}
                if data["starredUnread"] > data["unread"]:
                    data = await self.load(True)
                    expires = now + 30
            key = str(category)
            if (
                category
                and key in data["categories"]
                and key not in data["starredCategories"]
            ):
                data["starredCategories"][key] = await self.total(category, True)
            if generation == self.generation:
                self.cached = (expires, data)
                self.dirty = self.star_dirty = self.unread_dirty = False
            return {**data, "starredCategories": data["starredCategories"].copy()}
