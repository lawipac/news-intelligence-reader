"""Offline release contract. Private keys stay with the trusted finalizer."""

import base64
import json
import os
import re
import stat
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)

IMAGE = "git.lawipac.com/lawipac/news-intelligence-reader"
FIXED = {
    "application": "news-intelligence-reader",
    "image": IMAGE,
    "platform": "linux/amd64",
    "channel": "stable",
    "branch": "main",
    "ci": "success",
}
FLAGS = {"automatic", "rollback_compatible", "rehearsed"}
FIELDS = (
    set(FIXED)
    | FLAGS
    | {
        "sequence",
        "version",
        "revision",
        "digest",
        "run",
        "migration",
        "from_schema",
        "schema",
    }
)


def validate(record):
    if (
        type(record) is not dict
        or set(record) != FIELDS
        or any(record[k] != v for k, v in FIXED.items())
    ):
        raise ValueError("Unexpected release identity")
    if any(type(record[k]) is not bool for k in FLAGS) or any(
        type(record[k]) is not int or not 0 < record[k] < 2**53
        for k in ("sequence", "run", "from_schema", "schema")
    ):
        raise ValueError("Invalid policy")
    for key, pattern in (
        ("revision", "[0-9a-f]{40}"),
        ("digest", "sha256:[0-9a-f]{64}"),
        ("version", r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}"),
    ):
        if not isinstance(record[key], str) or not re.fullmatch(pattern, record[key]):
            raise ValueError("Invalid release metadata")
    if record["migration"] not in ("none", "additive", "manual"):
        raise ValueError("Unknown migration")
    return record


def canonical(record):
    return json.dumps(
        validate(record), sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode()


def sign(record, key: Ed25519PrivateKey, receipt, run):
    # Both inputs must come from the trusted publisher and successful final CI run.
    if (receipt["sha"], receipt["digest"], receipt["tag"]) != (
        record["revision"],
        record["digest"],
        f"v{record['version']}-{record['revision']}",
    ) or (
        run["id"],
        run["status"],
        run["ref"],
        run["commit_sha"],
        run["repository"],
    ) != (
        record["run"],
        "success",
        "refs/heads/main",
        record["revision"],
        "lawipac/news-intelligence-reader",
    ):
        raise ValueError("Missing successful CI evidence")
    return {
        "release": dict(record),
        "signature": base64.b64encode(key.sign(canonical(record))).decode(),
    }


def verify(envelope, key: Ed25519PublicKey):
    if set(envelope) != {"release", "signature"}:
        raise ValueError("Invalid envelope")
    record = envelope["release"]
    key.verify(
        base64.b64decode(envelope["signature"], validate=True), canonical(record)
    )
    return record


def read(path):
    def regular(name, flags):
        return os.open(
            name, flags | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
        )

    with open(Path(path), "rb", opener=regular) as f:
        if not stat.S_ISREG(os.fstat(f.fileno()).st_mode):
            raise ValueError("Expected a regular file")
        data = f.read(16385)
    if len(data) > 16384:
        raise ValueError("Oversized manifest")
    return json.loads(data)


def eligible(old, new):
    return (
        new["automatic"]
        and new["rollback_compatible"]
        and new["from_schema"] == old["schema"]
        and (
            (new["migration"] == "none" and new["schema"] == old["schema"])
            or (
                new["migration"] == "additive"
                and new["rehearsed"]
                and new["schema"] > old["schema"]
            )
        )
    )
