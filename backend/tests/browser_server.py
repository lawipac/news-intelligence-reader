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
    READER_TTS_ENABLED=str(sys.argv[1:] == ["--kokoro"]),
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
if writes:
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
    port=8085
    if interactive
    else 8084
    if writes
    else 8083
    if development
    else 8082
    if preview
    else 8082
    if sys.argv[1:] == ["--kokoro"]
    else 8081,
    access_log=False,
)
