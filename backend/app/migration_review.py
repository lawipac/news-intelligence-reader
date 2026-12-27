"""Copy-only rehearsal for stopped synthetic 3F stores. Never opens the dev data directory."""

import hashlib
import re
import shutil
import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

AUDIO = "audio/news-lawipac-dev-3-v1"
TRANS = "translation/dev-news-lawipac-3"
HISTORY = "miniflux/news.lawipac.com/3/interactive/activity.sqlite3"
LAYOUT = {
    AUDIO: "audio/sample-owner-v1",
    TRANS: "translation/sample",
    HISTORY: "activity.sqlite3",
}


def inventory(root: Path):
    result = {}
    for p in root.rglob("*"):
        if p.is_symlink() or p.is_junction():
            raise ValueError("Unexpected link")
        if not p.is_file():
            continue
        if p.suffix not in (".sqlite", ".sqlite3", ".wav"):
            raise ValueError("Store must be offline and checkpointed")
        with p.open("rb") as f:
            checksum = hashlib.file_digest(f, "sha256").hexdigest()
        counts = {}
        if p.suffix != ".wav":
            with closing(sqlite3.connect(p.as_uri() + "?mode=ro", uri=True)) as db:
                if db.execute("pragma quick_check").fetchone()[0] != "ok":
                    raise ValueError("Inconsistent database")
                for (name,) in db.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                ):
                    if not re.fullmatch("[a-zA-Z0-9_]+", name):
                        raise ValueError("Unexpected table")
                    counts[name] = db.execute(
                        f'SELECT count(*) FROM "{name}"'
                    ).fetchone()[0]
                if (
                    "batches" in counts
                    and db.execute(
                        "SELECT 1 FROM batches WHERE state='running'"
                    ).fetchone()
                ):
                    raise ValueError("Finish background work first")
        result[p.relative_to(root).as_posix()] = (checksum, counts)
    return result


def rehearse(root: Path, uid: int, workspace: str):
    if (
        uid != 3
        or not re.fullmatch("[a-f0-9]{32}", workspace)
        or not (root / ".synthetic-3g").is_file()
    ):
        raise ValueError("Only a synthetic dev rehearsal is allowed")
    source = root / "legacy"
    before = inventory(source)
    if not before:
        raise ValueError("Empty legacy fixture")
    expected = {}
    for name, val in before.items():
        prefix = next(
            (k for k in LAYOUT if name == k or name.startswith(k + "/")), None
        )
        if not prefix:
            raise ValueError("Unknown source")
        expected[LAYOUT[prefix] + name[len(prefix) :]] = val
    backup = root / "legacy-backup"

    def verify(path, manifest):
        if inventory(path) != manifest:
            raise ValueError("Migration mismatch")

    if not backup.exists():
        shutil.copytree(source, backup)
    verify(backup, before)
    parent = root / "accounts"
    parent.mkdir(exist_ok=True)
    destination = parent / workspace
    if not destination.exists():
        with TemporaryDirectory(dir=parent) as tmp:
            staged = Path(tmp) / "staged"
            for name in expected:
                prefix = next(
                    k
                    for k in LAYOUT
                    if name == LAYOUT[k] or name.startswith(LAYOUT[k] + "/")
                )
                out = staged / name
                out.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(backup / (prefix + name[len(LAYOUT[prefix]) :]), out)
            verify(staged, expected)
            staged.rename(destination)
    verify(destination, expected)
    verify(source, before)
    # Rehearse restoring the backup into a separate empty tree, never over the source.
    with TemporaryDirectory(dir=root) as tmp:
        restored = Path(tmp) / "restored"
        shutil.copytree(backup, restored)
        verify(restored, before)
    return expected
