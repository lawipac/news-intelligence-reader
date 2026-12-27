"""Only run this launcher after passing offline tests."""

import asyncio
import os
import re
import sys
import time
from pathlib import Path
from statistics import median

import uvicorn

from app.audio_cache import validate
from app.mandarin import Provider
from app.voice_review import SAMPLES, Draft
from preparation_endurance import local_only, report
from sample_preparation import configure

ROOT = Path(__file__).resolve().parents[1]


def isolated_cookie(app):
    """Loopback ports share a cookie jar. Keep review login separate from dev."""

    async def review(scope, receive, send):
        if scope["type"] != "http":
            return await app(scope, receive, send)
        headers = []
        for k, v in scope["headers"]:
            if k != b"cookie":
                headers.append((k, v))
            elif match := re.search(rb"(?:^|;\s*)reader_3f=([A-Za-z0-9_-]+)(?:;|$)", v):
                headers.append((b"cookie", b"reader=" + match[1]))

        async def reply(message):
            if message["type"] == "http.response.start":
                message["headers"] = [
                    (
                        k,
                        b"reader_3f=" + v[7:]
                        if k == b"set-cookie" and v.startswith(b"reader=")
                        else v,
                    )
                    for k, v in message["headers"]
                ]
            await send(message)

        await app(dict(scope, headers=headers), receive, reply)

    return review


async def corpus(folder):
    folder.mkdir(parents=True, exist_ok=True)
    zh = Provider()
    durations = []
    try:
        for i, row in enumerate(SAMPLES):
            path = folder / f"{i}.wav"
            if path.exists():
                validate(path.read_bytes())
                continue
            start = time.perf_counter()
            _, _, wav = await zh.render(
                {
                    "voice": "zm_yunyang",
                    "provider": "ko",
                    "input": Draft().apply(row["text"]),
                }
            )
            seconds = validate(wav)
            temp = path.with_suffix(".part")
            temp.write_bytes(wav)
            temp.replace(path)
            ms = 1000 * (time.perf_counter() - start)
            durations.append(ms)
            report(index=i, seconds=seconds, ms=ms)
        if durations:
            report(
                generated=len(durations),
                first_ms=durations[0],
                median_ms=median(durations),
                p95=sorted(durations)[int(0.95 * (len(durations) - 1))],
            )
    finally:
        await zh.http.aclose()


if __name__ == "__main__":
    sys.addaudithook(local_only)
    os.environ["READER_SAMPLE_3F"] = "true"
    main, _ = configure(ROOT / "data" / "acceptance-review")
    if sys.argv[1:] == ["--corpus"]:
        asyncio.run(corpus(ROOT / ".tools" / "voice3f"))
    elif not sys.argv[1:]:
        uvicorn.run(
            isolated_cookie(main.app), host="127.0.0.1", port=8088, access_log=False
        )
    else:
        raise SystemExit("Use --corpus or no arguments")
