"""Loopback probe with production Host. Never follow redirects."""

import http.client
import json
import os
import sys
from urllib.parse import urlsplit

host = urlsplit(os.environ["READER_PUBLIC_URL"]).netloc
for path in ["health", "ready"] if "--ready" in sys.argv else ["health"]:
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
    print(path, info)
    client.close()
