"""Loopback only. Exercise the real ASGI server without Miniflux or provider traffic."""

import http.client
import json
import os
import time
from pathlib import Path
from urllib.parse import urlsplit

host = urlsplit(os.environ["READER_PUBLIC_URL"]).netloc
duration = int(os.environ.get("DURATION", "14400"))
start = time.monotonic()
cycles = 0
peak = 0
while True:
    for path, expected in (
        ("/api/ready", 200),
        ("/api/health", 200),
        ("/", 200),
        ("/api/services", 401),
        ("/api/auth/session", 401),
    ):
        conn = http.client.HTTPConnection("127.0.0.1", 8080, timeout=20)
        conn.request("GET", path, headers={"Host": host})
        response = conn.getresponse()
        body = response.read()
        if response.status != expected:
            raise RuntimeError((path, response.status))
        if path == "/" and b"/assets/" not in body:
            raise RuntimeError("No accounts build")
        conn.close()
    cycles += 1
    rss = int(Path("/proc/1/status").read_text().split("VmRSS:")[1].split()[0])
    peak = max(peak, rss)
    elapsed = int(time.monotonic() - start)
    if cycles == 1 or cycles % 30 == 0 or elapsed >= duration:
        print(
            json.dumps(
                {
                    "seconds": elapsed,
                    "cycles": cycles,
                    "rss_kib": rss,
                    "peak_kib": peak,
                    "state_bytes": sum(
                        f.stat().st_size
                        for f in Path("/data").rglob("*")
                        if f.is_file()
                    ),
                }
            ),
            flush=True,
        )
    if elapsed >= duration:
        break
    time.sleep(min(10, duration - elapsed))
