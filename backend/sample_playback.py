"""Isolated synthetic 500-article playback review."""

import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import uvicorn

os.environ["READER_SKIP_DOTENV"] = "1"

from app.multi import create


def serve(path):
    uvicorn.run(
        create(path, management=True, scale=True, playback_review=True),
        host="127.0.0.1",
        port=8096,
        access_log=False,
    )


if __name__ == "__main__":
    if sys.argv[1:] == ["--test"]:
        with TemporaryDirectory() as directory:
            serve(Path(directory))
    elif not sys.argv[1:]:
        serve(Path(__file__).resolve().parents[1] / ".tools" / "review322")
    else:
        raise SystemExit("Only --test is supported")
