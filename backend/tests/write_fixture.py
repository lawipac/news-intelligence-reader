"""Mutable upstream for offline tests only."""

import json

import httpx

from app import config, mock_miniflux
from app.live_miniflux import DevelopmentReader


class Fixture:
    def __init__(self):
        self.rows = [r.copy() for r in mock_miniflux.initial]
        self.writes = []
        self.failure = None
        self.reader = DevelopmentReader(
            config.Endpoint("https://mock.invalid", "write-canary"),
            httpx.MockTransport(self.handle),
        )

    def handle(self, req):
        assert (
            req.url.host == "mock.invalid"
            and req.headers["X-Auth-Token"] == "write-canary"
        )
        if req.method == "GET":
            if self.failure == "counts" and req.url.params.get("limit") == "1":
                return httpx.Response(500)
            return mock_miniflux.preview_fixture(req, self.rows)
        assert (
            req.method == "PUT" and req.url.path == "/v1/entries" and not req.url.query
        )
        body = json.loads(req.content)
        self.writes.append(body.copy())
        ids = body.pop("entry_ids")
        assert len(ids) == 1 and list(body) in (["starred"], ["status"])
        if isinstance(self.failure, int):
            return httpx.Response(
                self.failure, headers={"Location": "https://other.invalid"}
            )
        if self.failure == "before":
            raise httpx.ReadTimeout("synthetic")
        self.rows[ids[0] - 1].update(body)
        if self.failure == "after":
            raise httpx.ReadTimeout("synthetic")
        return httpx.Response(204)
