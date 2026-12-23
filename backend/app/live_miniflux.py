"""Read-only Miniflux contract. The web app only accepts MockTransport."""

import asyncio
import json
import re
import time
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime

import httpx

from .config import Endpoint
from .count_service import CountService
from .miniflux import ReaderSource
from .mock_miniflux import preview_fixture

PATH = re.compile(
    r"(?:version|me|categories|feeds(?:/counters)?|entries(?:/[1-9][0-9]*)?|categories/[1-9][0-9]*/entries)"
)
MAX_BYTES = 8_000_000


def retry_delay(header):
    if header.isdecimal() and len(header) <= 8:
        return max(1, int(header))
    try:
        return max(
            1, (parsedate_to_datetime(header) - datetime.now(UTC)).total_seconds()
        )
    except (TypeError, ValueError, OverflowError):
        return 30


class ReadOnlyMiniflux(ReaderSource):
    preview = True

    def __init__(self, endpoint, transport):
        if not isinstance(transport, httpx.MockTransport):
            raise TypeError("Only synthetic HTTP transport is enabled")
        self.endpoint = endpoint
        self.transport = transport
        self.slots = asyncio.Semaphore(4)
        self.cooldown = 0
        self.counters = CountService(self)
        self.category_cache = None
        self.category_lock = asyncio.Lock()

    async def _request(self, path, params):
        async with self.slots:
            if time.monotonic() < self.cooldown:
                raise httpx.HTTPStatusError(
                    "Rate limited",
                    request=httpx.Request("GET", self.endpoint.origin),
                    response=httpx.Response(429),
                )
            async with (
                httpx.AsyncClient(
                    base_url=self.endpoint.origin.rstrip("/") + "/v1/",
                    transport=self.transport,
                    follow_redirects=False,
                    trust_env=False,
                    verify=True,
                    timeout=httpx.Timeout(10, connect=5),
                    headers={"X-Auth-Token": self.endpoint.token},
                ) as client,
                client.stream("GET", path, params=params) as response,
            ):
                if response.status_code == 429 or (
                    response.status_code == 503 and "retry-after" in response.headers
                ):
                    self.cooldown = time.monotonic() + retry_delay(
                        response.headers.get("retry-after", "")
                    )
                response.raise_for_status()
                if (
                    response.headers.get("content-type", "").split(";")[0].strip()
                    != "application/json"
                ):
                    raise ValueError
                data = bytearray()
                async for chunk in response.aiter_bytes():
                    if len(data) + len(chunk) > MAX_BYTES:
                        raise ValueError
                    data.extend(chunk)
                return json.loads(data)

    async def get(self, path, **params):
        if not PATH.fullmatch(path) or params.keys() - {
            "counts",
            "globally_visible",
            "limit",
            "offset",
            "order",
            "direction",
            "status",
            "starred",
        }:
            raise ValueError("Unsupported read")
        for attempt in range(2):
            try:
                return await self._request(path, params)
            except httpx.HTTPStatusError as exc:
                if (
                    attempt
                    or exc.response.status_code not in (502, 503, 504)
                    or "retry-after" in exc.response.headers
                ):
                    raise
            except (httpx.TimeoutException, httpx.ReadError):
                if attempt:
                    raise
            await asyncio.sleep(0.1)

    async def categories(self, refresh=False):
        async with self.category_lock:
            if (
                refresh
                or not self.category_cache
                or time.monotonic() >= self.category_cache[0]
            ):
                values = await super().categories()
                self.category_cache = (time.monotonic() + 300, values)
            return self.category_cache[1]

    async def counts(self, category=None, refresh=False):
        return await self.counters.read(category, refresh)


def offline_source():
    return ReadOnlyMiniflux(
        Endpoint("https://preview.invalid", "synthetic"),
        httpx.MockTransport(preview_fixture),
    )
