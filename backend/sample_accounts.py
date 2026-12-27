"""Standalone loopback preview with synthetic users and in-memory providers only."""

import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import uvicorn

from app import multi

if __name__ == "__main__":
    if sys.argv[1:] == ["--test"]:
        multi.HOST = "127.0.0.1:8197"
        multi.DIST = multi.DIST.parent / "dist317-test"
        with TemporaryDirectory() as directory:
            uvicorn.run(
                multi.create(Path(directory)),
                host="127.0.0.1",
                port=8197,
                access_log=False,
            )
    elif not sys.argv[1:]:
        root = Path(__file__).resolve().parents[1] / ".tools" / "review-3g"
        uvicorn.run(multi.create(root), host="127.0.0.1", port=8093, access_log=False)
    else:
        raise SystemExit("Only --test is supported")
