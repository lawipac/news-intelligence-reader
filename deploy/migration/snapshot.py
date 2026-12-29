"""Offline Reader directory export and verified restore. Never read Miniflux."""

import argparse
import hashlib
import json
import os
import shutil
import sqlite3
from contextlib import closing
from pathlib import Path


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def inventory(root):
    files = {}
    for p in sorted(root.rglob("*")):
        if p.is_symlink() or p.is_junction():
            raise ValueError("Links are forbidden")
        if p.is_dir():
            continue
        if not p.is_file():
            raise ValueError("Unsupported file type")
        if p.name.endswith(("-shm", "-wal", "-journal")):
            continue
        name = p.relative_to(root).as_posix()
        if "\\" in name or ":" in name:
            raise ValueError("Non-portable filename")
        files[name] = p
    return files


def inspect(root):
    result = {}
    for name, path in inventory(root).items():
        details = {}
        if path.suffix in (".sqlite", ".sqlite3"):
            with closing(
                sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)
            ) as db:
                if db.execute("PRAGMA quick_check").fetchall() != [("ok",)]:
                    raise ValueError("SQLite integrity check failed")
                for (table,) in db.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                ):
                    quoted = table.replace('"', '""')
                    details[table] = db.execute(
                        f'SELECT count(*) FROM "{quoted}"'
                    ).fetchone()[0]
                if "clips" in details:
                    for clip, checksum in db.execute("SELECT id,checksum FROM clips"):
                        audio = path.parent / (clip + ".wav")
                        if (
                            audio.parent != path.parent
                            or audio.is_symlink()
                            or digest(audio) != checksum
                        ):
                            raise ValueError("Recording mismatch")
        result[name] = {"sha256": digest(path), "rows": details}
    return result


def verify(bundle):
    expected = json.loads((bundle / "manifest.json").read_text(encoding="utf8"))
    if expected.get("format") != 1 or expected["files"] != inspect(bundle / "data"):
        raise ValueError("Snapshot mismatch")
    if any(
        p.name.endswith(("-wal", "-journal")) and p.stat().st_size
        for p in (bundle / "data").rglob("*")
    ):
        raise ValueError("Snapshot contains uncheckpointed changes")
    return expected


def export(data, bundle):
    if not (data / "multi/accounts.sqlite").is_file() or data in bundle.parents:
        raise ValueError("Expected an initialized, stopped Reader data directory")
    bundle.mkdir(mode=0o700)
    target = bundle / "data"
    for name, src in inventory(data).items():
        dest = target / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        if src.suffix in (".sqlite", ".sqlite3"):
            with (
                closing(
                    sqlite3.connect(src.resolve().as_uri() + "?mode=ro", uri=True)
                ) as db,
                closing(sqlite3.connect(dest)) as copy,
            ):
                db.backup(copy)
        else:
            shutil.copyfile(src, dest)
    report = {"format": 1, "files": inspect(target)}
    (bundle / "manifest.json").write_text(
        json.dumps(report, sort_keys=True), encoding="utf8"
    )
    verify(bundle)


def restore(bundle, data):
    report = verify(bundle)
    if data.exists() and any(data.iterdir()):
        raise ValueError("Restore requires an empty destination")
    if bundle in data.parents:
        raise ValueError("Choose a separate destination")
    data.mkdir(exist_ok=True, mode=0o700)
    for name, src in inventory(bundle / "data").items():
        dest = data / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dest)
    if inspect(data) != report["files"]:
        raise ValueError("Restore mismatch")


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser()
    parser.add_argument("operation", choices=["export", "restore", "verify"])
    parser.add_argument("bundle", type=Path)
    parser.add_argument("--data", type=Path, default=Path("/data"))
    args = parser.parse_args()
    if args.operation == "export":
        export(args.data.resolve(), args.bundle.resolve())
    elif args.operation == "restore":
        restore(args.bundle.resolve(), args.data.resolve())
    else:
        verify(args.bundle.resolve())
    print(args.operation, "verified")
