"""Isolated loopback review with a synthetic SMTP inbox and mock Miniflux."""

import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import uvicorn

os.environ["READER_SKIP_DOTENV"] = "1"
from app.multi import create


def serve(path, test=False):
    uvicorn.run(
        create(path, management=True, registration_review=True, registration_test=test),
        host="127.0.0.1",
        port=18109 if test else 8109,
        access_log=False,
        proxy_headers=False,
    )


if __name__ == "__main__":
    if sys.argv[1:] == ["--test"]:
        with TemporaryDirectory() as directory:
            serve(Path(directory), test=True)
    elif not sys.argv[1:]:
        serve(Path(__file__).resolve().parents[1] / ".tools" / "review3k")
    else:
        raise SystemExit("Only --test is supported")
