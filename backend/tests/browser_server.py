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
development = "--development" in sys.argv
preview = "--preview" in sys.argv
os.environ.update(
    READER_ENABLE_LIVE_READS="false",
    READER_SKIP_DOTENV="1",
    READER_MOCK_MODE="true",
    READER_ALLOW_LIVE_WRITES="false",
    READER_READ_ONLY_PREVIEW=str(preview),
    READER_READ_ONLY=str(preview or development),
)
if development:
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
    port=8083 if development else 8082 if preview else 8081,
    access_log=False,
)
