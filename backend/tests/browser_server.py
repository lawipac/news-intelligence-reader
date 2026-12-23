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
preview = "--preview" in sys.argv
os.environ.update(
    READER_SKIP_DOTENV="1",
    READER_MOCK_MODE="true",
    READER_ALLOW_LIVE_WRITES="false",
    READER_READ_ONLY_PREVIEW=str(preview),
    READER_READ_ONLY=str(preview),
)
uvicorn.run(
    "app.main:app", host="127.0.0.1", port=8082 if preview else 8081, access_log=False
)
