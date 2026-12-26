"""Isolated synthetic bilingual preparation review on loopback."""

import os
from pathlib import Path

import uvicorn

from sample_translation import setup


def configure(folder):
    setup()
    root = Path(__file__).resolve().parents[2]
    os.environ.update(
        READER_DATA_DIR=str(folder),
        READER_SAMPLE_3E="true",
        READER_MANDARIN_ENABLED="true",
        READER_MANDARIN_KEY_FILE=str(
            root / "mandarin-tts-service" / "data" / "reader.key"
        ),
    )
    from app import main, mock_miniflux

    if type(main.source) is not main.mf.SampleReader or main.writer is not None:
        raise RuntimeError("Synthetic mode required")
    for index, item in enumerate(mock_miniflux.initial):
        _, title, excerpt = mock_miniflux.stories[index % 6]
        item.update(title=f"{title}. Edition {index + 1}", content=excerpt, url=None)
    return main, mock_miniflux


if __name__ == "__main__":
    configure(Path(__file__).resolve().parents[1] / "data" / "preparation-review")
    uvicorn.run("app.main:app", host="127.0.0.1", port=8087, access_log=False)
