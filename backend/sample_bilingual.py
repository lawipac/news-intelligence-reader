"""3D synthetic launcher. Never load live Reader settings."""

import os
import sys
import tempfile
from pathlib import Path

import uvicorn
from argon2 import PasswordHasher

from sample_translation import setup

if __name__ == "__main__":
    if sys.argv[1:] not in ([], ["--endurance"]):
        raise SystemExit("Invalid arguments")
    testing = bool(sys.argv[1:])
    root = Path(__file__).resolve().parents[1]
    if testing:
        tmp = tempfile.TemporaryDirectory()
        os.environ["READER_PASSWORD_HASH"] = PasswordHasher().hash("browser-fixture")
    setup()
    os.environ.update(
        READER_MANDARIN_ENABLED="true",
        READER_SAMPLE_BILINGUAL_BUILD="true",
        READER_DATA_DIR=tmp.name
        if testing
        else str(root / "data" / "bilingual-review"),
        READER_MANDARIN_KEY_FILE=str(
            root.parent / "mandarin-tts-service" / "data" / "reader.key"
        ),
    )
    if testing:
        from app import mock_miniflux as sample

        # Keep title and excerpt pairs short, English and unique.
        sample.initial = [{**sample.initial[j % 6], "id": j + 1} for j in range(150)]
        for j, item in enumerate(sample.initial):
            _, title, excerpt = sample.stories[j % 6]
            item.update(
                title=f"{title}. Edition {j + 1}",
                content=excerpt,
                url=None,
                status="unread",
            )
    uvicorn.run(
        "app.main:app",
        host="127.0.0.1",
        port=8082,
        access_log=False,
    )
