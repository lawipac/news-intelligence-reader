"""Loopback probe with production Host. Never follow redirects."""

import http.client
import json
import os
import sys
from urllib.parse import urlsplit

host = urlsplit(os.environ["READER_PUBLIC_URL"]).netloc
if "--dependencies" in sys.argv:
    # Informational only. This is never a container health or rollback signal.
    from pathlib import Path

    import httpx

    checks = {}
    for name, env, route in (
        ("Miniflux", "MINIFLUX_URL", "/healthcheck"),
        ("English", "READER_KOKORO_BASE_URL", "/health"),
        ("Translation", "READER_TRANSLATION_BASE_URL", "/v1/health"),
        ("Mandarin", "READER_MANDARIN_BASE_URL", "/v1/health"),
    ):
        try:
            headers = {}
            if name in ("Translation", "Mandarin"):
                key = Path(os.environ["READER_SECRET_DIR"]) / (name.lower() + ".key")
                headers["Authorization"] = "Bearer " + key.read_text("ascii").strip()
            r = httpx.get(
                os.environ[env] + route,
                timeout=3,
                follow_redirects=False,
                trust_env=False,
                headers=headers,
            )
            checks[name] = r.is_success
        except (KeyError, OSError, ValueError, httpx.HTTPError):
            checks[name] = False
    print(json.dumps(checks))
    sys.exit(0)
paths = ["health", "ready"] if "--ready" in sys.argv else ["health"]
if "--idle" in sys.argv:
    paths = ["deployment/idle"]
for path in paths:
    client = http.client.HTTPConnection("127.0.0.1", 8080, timeout=4)
    client.request("GET", "/api/" + path, headers={"Host": host})
    response = client.getresponse()
    if response.status != 200:
        raise SystemExit("Reader probe failed")
    info = json.loads(response.read(1024))
    if path == "ready" and info.get("ready") is not True:
        raise SystemExit("Reader storage unavailable")
    if path == "health" and (
        info.get("synthetic") is not False or not info.get("version")
    ):
        raise SystemExit("Unexpected Reader profile")
    if path == "deployment/idle":
        print("idle" if info.get("idle") is True else "busy")
    else:
        print(path, info)
    client.close()
