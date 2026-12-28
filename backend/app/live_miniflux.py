"""Read-only Miniflux contract. Only the explicitly configured development reader permits HTTPS."""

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
    r"(?:version|me|categories|feeds(?:/counters)?|entries(?:/[1-9][0-9]*)?|(?:categories|feeds)/[1-9][0-9]*/entries)"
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
        if not isinstance(transport, httpx.MockTransport) and not (
            isinstance(self, DevelopmentReader) and transport is None
        ):
            raise TypeError("Only synthetic HTTP transport is enabled")
        self.endpoint = endpoint
        self.transport = transport
        self._client = None
        self.slots = asyncio.Semaphore(4)
        self.cooldown = 0
        self.counters = CountService(self)
        self.category_cache = None
        self.category_lock = asyncio.Lock()

    @property
    def client(self):
        if self._client is None:
            self._client = httpx.AsyncClient(
                base_url=self.endpoint.origin.rstrip("/") + "/v1/",
                transport=self.transport,
                trust_env=False,
                follow_redirects=False,
                limits=httpx.Limits(
                    max_connections=4, max_keepalive_connections=4, keepalive_expiry=30
                ),
                timeout=httpx.Timeout(10, connect=5),
                headers={"X-Auth-Token": self.endpoint.token},
                event_hooks={"request": [self._strip_cookies]},
            )
        return self._client

    @staticmethod
    async def _strip_cookies(request):
        request.headers.pop("cookie", None)

    async def close(self):
        if self._client is not None:
            await self._client.aclose()
            self._client = None

    async def _request(self, path, params):
        async with self.slots:
            if time.monotonic() < self.cooldown:
                raise httpx.HTTPStatusError(
                    "Rate limited",
                    request=httpx.Request("GET", self.endpoint.origin),
                    response=httpx.Response(429),
                )
            async with self.client.stream("GET", path, params=params) as response:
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
                if self.endpoint.token.encode() in data and isinstance(
                    self, DevelopmentReader
                ):
                    raise ValueError
                return json.loads(data)

    async def get(self, path, **params):
        if not PATH.fullmatch(path) or params.keys() - {
            "counts",
            "globally_visible",
            "search",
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


class IdentityError(Exception):
    pass


class DevelopmentReader(ReadOnlyMiniflux):
    """One immutable development credential per process. No write transport."""

    expected_name = "dev"
    account_id: int | None = None

    async def verified_build(self):
        return self.validate_build(await self.get("version"))

    @staticmethod
    def validate_build(build):
        commit = build.get("commit") if isinstance(build, dict) else None
        if (
            not isinstance(commit, str)
            or not 8 <= len(commit) <= 40
            or not "faecfa2fac61a91f4f69550bb1afd506c4b51749".startswith(commit)
            or build.get("version") != "2.3.5"
        ):
            raise IdentityError("Unsupported Miniflux version")
        return build

    async def identify(self):
        build = await self.verified_build()
        account = await self.get("me")
        account_id = account.get("id") if isinstance(account, dict) else None
        if (
            type(account_id) is not int
            or account_id <= 0
            or account.get("username") != self.expected_name
            or self.account_id not in (None, account_id)
        ):
            raise IdentityError("Miniflux account mismatch")
        self.account_id = account_id
        return {"account": self.expected_name, "version": build["version"]}
