import os
import sys
import tempfile
from pathlib import Path

import uvicorn
from argon2 import PasswordHasher

sys.path.insert(0, str(Path.cwd()))
os.environ["READER_PASSWORD_HASH"] = PasswordHasher().hash("browser-fixture")
directory = tempfile.TemporaryDirectory()
os.environ["READER_DATA_DIR"] = directory.name
interactive = "--interactive" in sys.argv
writes = "--writes" in sys.argv or interactive
development = "--development" in sys.argv
preview = "--preview" in sys.argv
os.environ.update(
    READER_TTS_ENABLED=str(sys.argv[1:] in (["--kokoro"], ["--endurance"])),
    READER_KOKORO_BASE_URL="http://127.0.0.1:8880",
    READER_WRITE_MODE="disabled",
    READER_WRITE_TEST_ENTRY_ID="",
    READER_ENABLE_LIVE_READS="false",
    READER_SKIP_DOTENV="1",
    READER_MOCK_MODE="true",
    READER_ALLOW_LIVE_WRITES="false",
    READER_READ_ONLY_PREVIEW=str(preview),
    READER_READ_ONLY=str(preview or development),
)
if sys.argv[1:] == ["--endurance"]:
    from datetime import UTC, datetime, timedelta

    from app import mock_miniflux as sample

    now = datetime.now(UTC)
    # Use only the six original English briefs with unique spoken edition numbers.
    sample.initial = [
        dict(
            sample.initial[i % 6],
            id=i + 1,
            title=f"Report {i + 1}. {sample.stories[i % 6][1]}",
            content=sample.stories[i % 6][2]
            + " The next update will follow later this afternoon.",
            url=None,
            status="unread",
            published_at=(now - timedelta(minutes=i)).isoformat(),
        )
        for i in range(500)
    ]
elif sys.argv[1:] in (["--queue"], ["--bilingual"]):
    import io
    import wave

    import httpx

    key = Path(directory.name) / "mock.key"
    key.write_text("m" * 40)
    os.environ.update(
        READER_TTS_ENABLED="true",
        READER_TRANSLATION_ENABLED=str("--bilingual" in sys.argv),
        READER_TRANSLATION_KEY_FILE=str(key),
        READER_MANDARIN_ENABLED=str("--bilingual" in sys.argv),
        READER_MANDARIN_KEY_FILE=str(key),
    )
    from app import main

    def mock_voice(request):
        path = request.url.path
        if path.endswith("revision"):
            return httpx.Response(200, json={"revision": "1" * 64})
        if path == "/health":
            return httpx.Response(
                200,
                json={
                    "sample_rate": 24000,
                    "device": "mock",
                    "gpu": None,
                    "voices": 1,
                    "precision": "mock",
                },
            )
        if path == "/v1/voices":
            return httpx.Response(200, json={"voices": ["bf_emma"]})
        if path == "/v1/translate":
            return httpx.Response(
                200,
                json={
                    "title": "清晨",
                    "excerpt": "渡轮已到港。",
                    "model": "Qwen3-8B",
                    "policy": "test",
                    "glossary": "a" * 64,
                    "version": "b" * 64,
                    "ms": 1,
                    "validated": True,
                    "target": "zh-Hans",
                },
            )
        if request.url.port == 8881 and path == "/v1/health":
            return httpx.Response(200, json={"api": 1, "ready": True})
        if request.url.port == 8881 and path == "/v1/capabilities":
            return httpx.Response(
                200, json={"primary": "Qwen3-8B", "target": "zh-Hans"}
            )
        if path == "/v1/capabilities":
            return httpx.Response(
                200,
                json={
                    "voices": {
                        "ko": ["zm_yunyang"],
                        "17": ["Serena"],
                        "06": ["Serena"],
                    },
                    "rate": 24000,
                },
            )
        if path == "/v1/health":
            return httpx.Response(200, json={"device": "mock"})
        assert path in ("/v1/audio/speech", "/v1/synthesize")
        buf = io.BytesIO()
        with wave.open(buf, "wb") as f:
            f.setparams((1, 2, 24000, 0, "NONE", ""))
            f.writeframes(bytes([1]) + bytes(479999))
        return httpx.Response(
            200,
            content=buf.getvalue(),
            headers={"content-type": "audio/wav", "X-Narration-ID": "2" * 64},
        )

    cls = main.audio.Audio

    def mock_audio():
        audio = cls(httpx.MockTransport(mock_voice))
        audio.zh.http._transport = httpx.MockTransport(mock_voice)
        return audio

    main.audio.Audio = mock_audio
    original = main.translation.Translations
    main.translation.Translations = lambda *args: original(
        *args, transport=httpx.MockTransport(mock_voice)
    )
elif not sys.argv[1:]:
    import asyncio
    import json

    import httpx

    from app import main

    key = Path(directory.name) / "key"
    key.write_text("x" * 40)
    os.environ.update(
        READER_TRANSLATION_ENABLED="true", READER_TRANSLATION_KEY_FILE=str(key)
    )

    async def translator(req):
        await asyncio.sleep(0.15)
        return httpx.Response(
            200,
            json={
                "title": "测试标题",
                "excerpt": "测试正文",
                "model": json.loads(req.content)["model"],
                "policy": "test",
                "glossary": "a" * 64,
                "version": "b" * 64,
                "ms": 42,
                "validated": True,
                "target": "zh-Hans",
            },
        )

    original = main.translation.Translations
    main.translation.Translations = lambda *args: original(
        *args, transport=httpx.MockTransport(translator)
    )
elif writes:
    from write_fixture import Fixture

    from app import main
    from app.miniflux_writer import Writer
    from app.write_policy import Policy

    main.source = Fixture().reader
    main.writer = Writer(
        main.source,
        Policy("interactive", 1) if interactive else Policy("verification", 1, 1),
    )
elif development:
    import httpx

    from app import config, main, mock_miniflux
    from app.live_miniflux import DevelopmentReader

    main.source = DevelopmentReader(
        config.Endpoint("https://mock.invalid", "browser-fixture-canary"),
        httpx.MockTransport(mock_miniflux.preview_fixture),
    )

uvicorn.run(
    "app.main:app",
    host="127.0.0.1",
    port=8086
    if "--bilingual" in sys.argv
    else 5173
    if sys.argv[1:] == ["--queue"]
    else 8085
    if interactive
    else 8084
    if writes
    else 8083
    if development
    else 8082
    if preview
    else 8082
    if sys.argv[1:] in (["--kokoro"], ["--endurance"])
    else 8081,
    access_log=False,
)
