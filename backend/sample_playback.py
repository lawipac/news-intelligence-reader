"""Isolated synthetic 500-article playback review."""

import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import uvicorn

os.environ["READER_SKIP_DOTENV"] = "1"

from app.multi import create


def serve(path, stubs=False):
    app = create(path, management=True, scale=True, playback_review=True)
    if stubs:
        fixture = app.state.fixture
        rows = fixture.rows
        uid = next(
            i for i, user in fixture.people.items() if user["username"] == "iris"
        )
        unread = [r for r in rows(uid) if r["status"] == "unread"]
        ids = {
            r["id"]
            for r in sorted(unread, key=lambda r: r["published_at"], reverse=True)[:2]
        }

        def samples(user, *args, **kwargs):
            data = rows(user, *args, **kwargs)
            for item in data:
                if user == uid and item["id"] in ids:
                    item.update(
                        title=f"1234sampleletters{item['id'] % 1000}", content=""
                    )
            return data

        fixture.rows = samples
    uvicorn.run(
        app,
        host="127.0.0.1",
        port=8096,
        access_log=False,
    )


if __name__ == "__main__":
    if sys.argv[1:] in (["--test"], ["--meaningless"]):
        with TemporaryDirectory() as directory:
            serve(Path(directory), "--meaningless" in sys.argv)
    elif not sys.argv[1:]:
        serve(Path(__file__).resolve().parents[1] / ".tools" / "review322")
    else:
        raise SystemExit("Use --test or --meaningless")
