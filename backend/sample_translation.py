"""Local-only sample review. Load no live account settings."""

import os
from pathlib import Path

import uvicorn

from sample_audio import configure


def setup():
    configure()
    root = Path(__file__).resolve().parents[2]
    os.environ.update(
        READER_DEV_TRANSLATION="false",
        READER_TRANSLATION_ENABLED="true",
        READER_TRANSLATION_KEY_FILE=str(
            root / "news-translation-service" / "data" / "reader.key"
        ),
    )


if __name__ == "__main__":
    import sys
    import tempfile

    from argon2 import PasswordHasher

    if sys.argv[1:] not in ([], ["--endurance"]):
        raise SystemExit(
            "Use no flags for review or --endurance for temporary synthetic testing."
        )
    testing = bool(sys.argv[1:])
    if testing:
        os.environ["READER_PASSWORD_HASH"] = PasswordHasher().hash("browser-fixture")
    setup()
    if testing:
        directory = tempfile.TemporaryDirectory()
        os.environ["READER_DATA_DIR"] = directory.name
    else:
        os.environ["READER_DATA_DIR"] = str(
            Path(__file__).resolve().parents[1] / "data" / "translation-review"
        )
    os.environ["READER_SAMPLE_TRANSLATION_BUILD"] = "true"
    uvicorn.run(
        "app.main:app",
        host="127.0.0.1",
        port=8082 if testing else 8083,
        access_log=False,
    )
