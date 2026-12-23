"""No real credentials, network transport, or application settings."""

import asyncio
import json

import httpx
import pytest

from app import compatibility as cli
from app import mock_miniflux as mock
from app import verification_http as wire
from app.config import Endpoint
from app.live_miniflux import ReadOnlyMiniflux


def run(handler=mock.verification_fixture):
    return asyncio.run(cli.verify(cli.offline_verifier(handler)))


def test_full_plan_is_sequential_and_read_only():
    calls = []

    async def handle(request):
        assert request.method == "GET" and request.url.host == "preview.invalid"
        assert request.headers["X-Auth-Token"] == "synthetic"
        assert int(request.url.params.get("limit", 0)) <= 5
        assert "synthetic" not in str(request.url)
        assert "cookie" not in request.headers
        calls.append(request.url.path)
        response = mock.verification_fixture(request)
        response.headers["set-cookie"] = "ignored=value"
        return response

    report = run(handle)
    assert report["requests"] == len(calls) == 16
    assert calls[:4] == ["/v1/version", "/v1/me", "/v1/categories", "/v1/categories"]
    assert calls[-1] == calls[-2] and calls[-1].startswith("/v1/entries/")
    assert report["result"] == "pass" and report["transport"] == "mock"
    for canary in (
        "PRIVATE_FIXTURE",
        "synthetic",
        "custom_js",
        "example.com",
        mock.initial[0]["title"],
    ):
        assert canary not in json.dumps(report)


@pytest.mark.parametrize(
    ("status", "reason"),
    [
        (302, "redirect"),
        (401, "authentication"),
        (403, "authentication"),
        (429, "rate_limited"),
        (503, "http_error"),
    ],
)
def test_no_retry_or_redirect(status, reason):
    def fail(req):
        return httpx.Response(
            status, headers={"Location": "https://other.invalid/token"}, text="CANARY"
        )

    report = run(fail)
    assert report["stop"] == reason and report["requests"] == 1
    assert "CANARY" not in str(report)


@pytest.mark.parametrize(
    ("path", "data", "reason", "requests"),
    [
        ("version", {"version": "2.3.6", "commit": "faecfa2f"}, "release_mismatch", 1),
        (
            "version",
            {"version": "2.3.5", "commit": "faecfa2fBAD"},
            "release_mismatch",
            1,
        ),
        ("me", {"id": 1, "username": "other"}, "account_mismatch", 2),
    ],
)
def test_identity_stops_before_articles(path, data, reason, requests):
    def handle(req):
        if req.url.path == "/v1/" + path:
            return httpx.Response(200, json=data)
        return mock.verification_fixture(req)

    report = run(handle)
    assert report["stop"] == reason and report["requests"] == requests
    assert report["checks"]["detail"] == "skipped"


@pytest.mark.parametrize(("field", "occurrence"), [("status", 1), ("starred", 2)])
def test_state_difference_aborts(field, occurrence):
    details = 0

    def handler(req):
        nonlocal details
        response = mock.verification_fixture(req)
        if req.url.path.startswith("/v1/entries/"):
            details += 1
            if details == occurrence:
                item = response.json()
                item[field] = "read" if field == "status" else not item["starred"]
                return httpx.Response(200, json=item)
        return response

    report = run(handler)
    assert report["stop"] == "state_changed"
    assert details == occurrence and report["checks"]["state_preserved"] == "fail"


def test_empty_account_has_no_evidence():
    report = run(lambda req: mock.preview_fixture(req, []))
    assert report["result"] == "partial"
    assert report["checks"]["unread"] == "inconclusive"
    assert report["checks"]["starred_unread"] == "inconclusive"
    assert report["checks"]["detail"] == "skipped"
    assert report["checks"]["state_preserved"] == "skipped"


def test_optional_unsupported_and_unknown_dates():
    def handler(req):
        if req.url.params.get("counts"):
            return httpx.Response(400)
        response = mock.verification_fixture(req)
        if req.url.path.startswith("/v1/entries/"):
            return httpx.Response(200, json={**response.json(), "created_at": None})
        return response

    report = run(handler)
    assert report["result"] == "partial"
    assert report["checks"]["native_counts"] == "unsupported"
    assert report["checks"]["timestamps"] == "inconclusive"
    assert report["checks"]["state_preserved"] == "pass"


@pytest.mark.parametrize(
    "path,params",
    [
        ("entries/1/bookmark", {}),
        ("entries/1/fetch-content", {}),
        ("feeds", {}),
        ("entries", {"limit": 6}),
        ("entries", {"limit": 1, "offset": 100}),
        ("entries", {"limit": 5, "url": "https://other.invalid"}),
        ("https://other.invalid", {}),
        ("../version", {}),
        ("categories", {"counts": "no"}),
    ],
)
def test_restricted_requests(path, params):
    client = cli.offline_verifier()
    with pytest.raises(wire.StopVerification):
        asyncio.run(client.get(path, **params))
    assert client.requests == 0


def test_hard_request_limit_and_serial_execution():
    active = peak = 0

    async def handler(req):
        nonlocal active, peak
        active += 1
        peak = max(active, peak)
        await asyncio.sleep(0.001)
        active -= 1
        return mock.verification_fixture(req)

    client = cli.offline_verifier(handler)

    async def check():
        await asyncio.gather(*(client.get("version") for _ in range(20)))
        with pytest.raises(wire.StopVerification, match="request_budget"):
            await client.get("me")

    asyncio.run(check())
    assert client.requests == 20 and peak == 1


@pytest.mark.parametrize("limit", ["STEP_SECONDS", "TOTAL_SECONDS"])
def test_deadlines(limit, monkeypatch):
    async def stall(req):
        await asyncio.sleep(1)

    monkeypatch.setattr(wire, limit, 0.02)
    report = run(stall)
    assert report["stop"] == "timeout" and report["requests"] == 1


def test_transport_errors_sanitized(monkeypatch):
    def tls_error(req):
        raise httpx.ConnectError("CANARY invalid certificate")

    report = run(tls_error)
    assert report["stop"] == "transport_error" and "CANARY" not in str(report)
    monkeypatch.setattr(wire, "MAX_BYTES", 10)
    assert run()["stop"] == "response_size"


def test_process_guards_and_default_mock(monkeypatch, capsys):
    def blocked(**kwargs):
        pytest.fail("No network transport allowed")

    monkeypatch.setattr(httpx, "AsyncHTTPTransport", blocked)
    monkeypatch.setenv("MINIFLUX_URL", wire.ORIGIN)
    monkeypatch.setenv("MINIFLUX_API_TOKEN", "IGNORED_CANARY")
    monkeypatch.setenv("READER_VERIFY_LIVE", "true")
    monkeypatch.delenv("READER_VERIFY_API_TOKEN", raising=False)
    with pytest.raises(ValueError):
        wire.live_endpoint()
    monkeypatch.setenv("READER_VERIFY_API_TOKEN", "SYNTHETIC_CANARY")
    assert wire.live_endpoint().origin == wire.ORIGIN
    assert cli.main([]) == 0
    output = capsys.readouterr().out
    assert "CANARY" not in output and json.loads(output)["transport"] == "mock"
    for name, value in [
        ("READER_VERIFY_LIVE", "false"),
        ("MINIFLUX_URL", "https://other.invalid"),
        ("READER_READ_ONLY", "false"),
        ("READER_ALLOW_LIVE_WRITES", "true"),
    ]:
        with monkeypatch.context() as patch:
            patch.setenv(name, value)
            with pytest.raises(ValueError):
                wire.live_endpoint()


def test_hidden_feeds_and_categories():
    async def read():
        source = ReadOnlyMiniflux(
            Endpoint("https://fixture.invalid", "synthetic"),
            httpx.MockTransport(mock.verification_fixture),
        )
        data = await source.counts(7)
        assert data["strategy"] == "native category totals"
        assert data["unread"] < sum(data["categories"].values()) == 40
        for view in ("all", "starred", "read", "unread"):
            page = await source.entries(view, None, 100, 0)
            assert page.items and not {6, 7}.intersection(
                row.categoryId for row in page.items
            )
        for category in (6, 7):
            page = await source.entries("unread", category, 100, 0)
            assert page.total == data["categories"][str(category)] > 0

    asyncio.run(read())


def test_native_missing_and_zero():
    def missing(req):
        if req.url.params.get("counts"):
            return httpx.Response(200, json=mock.categories)
        return mock.preview_fixture(req)

    def source(fn):
        return ReadOnlyMiniflux(
            Endpoint("https://fixture.invalid", "synthetic"), httpx.MockTransport(fn)
        )

    assert asyncio.run(source(missing).counts())["strategy"] == "feed counters"
    empty = asyncio.run(source(lambda req: mock.preview_fixture(req, [])).counts())
    assert empty["strategy"] == "native category totals"
    assert set(empty["categories"].values()) == {0}


def test_network_client_options_with_injected_mock_only(monkeypatch):
    # Replace the entire transport factory before selecting the verifier path.
    monkeypatch.setattr(wire, "ORIGIN", "https://fixture.invalid")
    monkeypatch.setenv("MINIFLUX_URL", wire.ORIGIN)
    monkeypatch.setenv("READER_VERIFY_API_TOKEN", "TEST_ONLY")
    monkeypatch.setenv("READER_VERIFY_LIVE", "true")

    def handle(req):
        assert req.url.host == "fixture.invalid"
        assert req.headers["X-Auth-Token"] == "TEST_ONLY"
        assert req.extensions["timeout"]["connect"] == 5
        return mock.verification_fixture(req)

    def factory(**options):
        assert options == {"verify": True, "trust_env": False, "retries": 0}
        return httpx.MockTransport(handle)

    monkeypatch.setattr(httpx, "AsyncHTTPTransport", factory)
    # Exercise only the transport method, never issue a verification report marked live.
    client = wire.live_verifier()
    assert asyncio.run(client.get("version"))["version"] == "2.3.5"


def test_malformed_filter_is_rejected():
    def bad(req):
        response = mock.verification_fixture(req)
        if req.url.params.get("status") == "read":
            data = response.json()
            data["entries"][0]["status"] = "unread"
            return httpx.Response(200, json=data)
        return response

    report = run(bad)
    assert report["checks"]["read"] == "fail"
    assert report["checks"]["detail"] == "skipped"


def test_unknown_visibility_is_not_reported_as_verified():
    report = run(mock.preview_fixture)
    assert report["checks"]["visibility"] == "inconclusive"
    assert report["result"] == "partial"


def test_native_counter_drift():
    def drift(req):
        response = mock.verification_fixture(req)
        if req.url.params.get("counts"):
            data = response.json()
            for category in data:
                category["total_unread"] += 1
            return httpx.Response(200, json=data)
        return response

    result = run(drift)
    assert result["checks"]["native_counts"] == "inconclusive"
    assert result["checks"]["category_count"] == "inconclusive"
