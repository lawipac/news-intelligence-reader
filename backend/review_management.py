"""Explicit temporary review only. No changes to the active deployment."""

import os
import sys
from pathlib import Path

import uvicorn
from dotenv import dotenv_values


def build(folder):
    os.environ["READER_SKIP_DOTENV"] = "1"
    os.environ["READER_DATA_DIR"] = str(folder)
    from app.live_accounts import ORIGIN
    from app.multi import create
    from app.staged_management import Stage, import_credentials

    repo = Path(__file__).resolve().parents[1]
    env = dotenv_values(repo / ".env", interpolate=False)
    if (
        env.get("MINIFLUX_URL") != ORIGIN
        or env.get("READER_MULTI_ACCOUNTS") != "3:dev,4:dev2"
    ):
        raise RuntimeError("Review accounts not configured")
    for name in (
        "READER_TRANSLATION_KEY_FILE",
        "READER_MANDARIN_KEY_FILE",
        "READER_KOKORO_BASE_URL",
        "READER_KOKORO_TIMEOUT_SECONDS",
        "READER_TTS_PROVIDER",
    ):
        if env.get(name):
            os.environ[name] = env[name]
    root = folder / "multi"
    registry = Stage(root)
    try:
        import_credentials(
            registry,
            repo / "data/multi/accounts.sqlite",
            Path(env["READER_ACCOUNT_SECRET_DIR"]) / "secrets/master.v1",
        )
        return create(root, registry=registry)
    except BaseException:
        registry.close()
        raise


if __name__ == "__main__":
    if sys.argv[1:] != ["--temporary-live-review"]:
        raise SystemExit("Use --temporary-live-review only during an approved review")
    folder = Path(__file__).resolve().parents[1] / ".tools" / "review3h18"
    uvicorn.run(build(folder), host="127.0.0.1", port=8095, access_log=False)
