"""Single-use, sequential verification transport. Never imported by the web app."""

import asyncio
import json
import os
import re

import httpx

from .config import Endpoint, flag

ORIGIN = "https://news.lawipac.com"
MAX_BYTES = 8_000_000
MAX_REQUESTS = 20
STEP_SECONDS = 15
TOTAL_SECONDS = 120
LIST_PATH = re.compile(r"(?:categories/[1-9][0-9]*/)?entries")
DETAIL_PATH = re.compile(r"entries/[1-9][0-9]*")
FILTERS = {
    "status": ("read", "unread"),
    "starred": ("true",),
    "globally_visible": ("true",),
    "order": ("published_at",),
    "direction": ("desc",),
}


class StopVerification(Exception):
    """Only fixed, non-sensitive reason codes may be reported."""


class Unsupported(Exception):
    pass


def allowed(path, params):
    if path == "categories":
        return not params or params == {"counts": "true"}
    if path in ("version", "me") or DETAIL_PATH.fullmatch(path):
        return not params
    if not LIST_PATH.fullmatch(path):
        return False
    if type(params.get("limit")) is not int or not 1 <= params["limit"] <= 5:
        return False
    if type(params.get("offset", 0)) is not int or params.get("offset", 0) not in (
        0,
        5,
    ):
        return False
    return all(
        value in FILTERS.get(key, ())
        for key, value in params.items()
        if key not in ("limit", "offset")
    )


def live_endpoint():
    # Explicit process environment only. Never import a browser token or read .env.
    if not (
        flag("READER_VERIFY_LIVE", "false")
        and flag("READER_READ_ONLY", "true")
        and not flag("READER_ALLOW_LIVE_WRITES", "false")
        and os.environ.get("MINIFLUX_URL") == ORIGIN
    ):
        raise ValueError("Live verification disabled")
    return Endpoint(ORIGIN, os.environ.get("READER_VERIFY_API_TOKEN", ""))


class VerificationHTTP:
    def __init__(self, endpoint, transport):
        if not isinstance(transport, httpx.MockTransport) and (
            transport is not None or endpoint != live_endpoint()
        ):
            raise ValueError("Unapproved origin")
        self.endpoint = endpoint
        self.transport = transport
        self.requests = 0
        self.lock = asyncio.Lock()

    async def get(self, path, *, optional=False, **params):
        if not allowed(path, params):
            raise StopVerification("disallowed_read")
        async with self.lock:
            if self.requests >= MAX_REQUESTS:
                raise StopVerification("request_budget")
            self.requests += 1
            async with (
                asyncio.timeout(STEP_SECONDS),
                httpx.AsyncClient(
                    transport=self.transport
                    if self.transport is not None
                    else httpx.AsyncHTTPTransport(
                        verify=True, trust_env=False, retries=0
                    ),
                    trust_env=False,
                    follow_redirects=False,
                    timeout=httpx.Timeout(10, connect=5),
                ) as client,
                client.stream(
                    "GET",
                    self.endpoint.origin + "/v1/" + path,
                    params=params,
                    headers={
                        "X-Auth-Token": self.endpoint.token,
                        "Accept": "application/json",
                        "Accept-Encoding": "identity",
                    },
                ) as response,
            ):
                status = response.status_code
                if 300 <= status < 400:
                    raise StopVerification("redirect")
                if status in (401, 403):
                    raise StopVerification("authentication")
                if status == 429:
                    raise StopVerification("rate_limited")
                if optional and status in (400, 404, 405, 422):
                    raise Unsupported
                if status != 200:
                    raise StopVerification("http_error")
                if (
                    response.headers.get("content-encoding", "identity").lower()
                    != "identity"
                ):
                    raise StopVerification("unexpected_encoding")
                if (
                    response.headers.get("content-type", "")
                    .split(";")[0]
                    .strip()
                    .lower()
                    != "application/json"
                ):
                    raise StopVerification("unexpected_content")
                body = bytearray()
                async for chunk in response.aiter_bytes():
                    if len(body) + len(chunk) > MAX_BYTES:
                        raise StopVerification("response_size")
                    body.extend(chunk)
                return json.loads(body)


def live_verifier():
    endpoint = live_endpoint()
    return VerificationHTTP(endpoint, None)
