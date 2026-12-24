"""Launch only the synthetic Reader with local Kokoro and existing owner login."""

import os
from pathlib import Path

import uvicorn
from dotenv import dotenv_values


def configure():
    root = Path(__file__).resolve().parents[1]
    password = os.environ.get("READER_PASSWORD_HASH") or dotenv_values(
        root / ".env", interpolate=False
    ).get("READER_PASSWORD_HASH")
    if not password:
        raise SystemExit("Set the Reader owner password first.")
    os.environ.update(
        READER_PASSWORD_HASH=password,
        READER_SKIP_DOTENV="1",
        READER_MOCK_MODE="true",
        READER_ENABLE_LIVE_READS="false",
        READER_ALLOW_LIVE_WRITES="false",
        READER_WRITE_MODE="disabled",
        READER_WRITE_TEST_ENTRY_ID="",
        READER_READ_ONLY_PREVIEW="false",
        READER_READ_ONLY="true",
        READER_TTS_ENABLED="true",
        READER_TTS_PROVIDER="kokoro",
        READER_KOKORO_BASE_URL="http://127.0.0.1:8880",
        READER_DATA_DIR=str(root / "data" / "sample-review"),
    )


if __name__ == "__main__":
    configure()
    uvicorn.run("app.main:app", host="127.0.0.1", port=8081, access_log=False)
