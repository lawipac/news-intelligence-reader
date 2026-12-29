import hashlib
import importlib.util
import sqlite3
from pathlib import Path

import pytest

spec = importlib.util.spec_from_file_location(
    "snapshot", Path(__file__).parents[1] / "migration/snapshot.py"
)
snapshot = importlib.util.module_from_spec(spec)
spec.loader.exec_module(snapshot)


def test_snapshot(tmp_path):
    data = tmp_path / "data"
    source = data / "multi"
    source.mkdir(parents=True)
    bundle = tmp_path / "bundle"
    db = sqlite3.connect(source / "accounts.sqlite")
    db.execute("pragma journal_mode=wal")
    db.execute("create table clips(id text,checksum text)")
    audio = b"synthetic audio"
    (source / "example.wav").write_bytes(audio)
    db.execute(
        "insert into clips values ('example',?)", (hashlib.sha256(audio).hexdigest(),)
    )
    db.commit()
    snapshot.export(data, bundle)
    db.close()
    assert snapshot.verify(bundle)["files"]["multi/accounts.sqlite"]["rows"] == {
        "clips": 1
    }
    snapshot.restore(bundle, tmp_path / "restored")
    with pytest.raises(ValueError):
        snapshot.restore(bundle, data)
    (bundle / "data/multi/example.wav").write_bytes(b"tampered")
    with pytest.raises(ValueError):
        snapshot.verify(bundle)
    assert (source / "example.wav").read_bytes() == audio
