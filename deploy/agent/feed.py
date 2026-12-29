"""Offline finalization and unprivileged handoff. No network or Docker dependency."""

import argparse
import os
from pathlib import Path

from agent import atomic, exclusive
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)
from release import read, sign, verify


def accept(envelope, public_key, inbox):
    new = verify(envelope, public_key)
    with exclusive(inbox.parent / ".feed.lock"):
        if inbox.exists():
            old = verify(read(inbox), public_key)
            if new == old:
                return False
            if new["sequence"] <= old["sequence"] or new["run"] <= old["run"]:
                raise ValueError("Out-of-order stable update")
        atomic(inbox, envelope)
        return True


def finalize(record, receipt, run, key, output):
    envelope = sign(record, key, receipt, run)
    with exclusive(output.parent / ".release.lock"):
        if output.exists():
            old = verify(read(output), key.public_key())
            if record == old:
                return
            if record["sequence"] <= old["sequence"] or record["run"] <= old["run"]:
                raise ValueError("Refuse replacement or downgrade")
        atomic(output, envelope)


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="action", required=True)
    final = sub.add_parser("finalize")
    for field in ("policy", "receipt", "run", "private_key", "output"):
        final.add_argument(field, type=Path)
    receive = sub.add_parser("receive")
    for field in ("envelope", "public_key", "inbox"):
        receive.add_argument(field, type=Path)
    args = parser.parse_args()
    os.umask(0o077)
    if args.action == "receive":
        accept(
            read(args.envelope),
            Ed25519PublicKey.from_public_bytes(args.public_key.read_bytes()),
            args.inbox,
        )
    else:
        if os.name == "posix" and args.private_key.stat().st_mode & 0o077:
            raise PermissionError("Private key must be owner-only")
        finalize(
            read(args.policy),
            read(args.receipt),
            read(args.run),
            Ed25519PrivateKey.from_private_bytes(args.private_key.read_bytes()),
            args.output,
        )


if __name__ == "__main__":
    main()
