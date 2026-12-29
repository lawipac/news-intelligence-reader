"""Fetch a single signed envelope as the unprivileged News feed user."""

import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from feed import accept


def receive():
    config = Path("/etc/reader-feed")
    key = Ed25519PublicKey.from_public_bytes(
        Path("/etc/reader-deploy/public.ed25519").read_bytes()
    )
    args = [
        "/usr/bin/ssh",
        "-F",
        "/dev/null",
        "-T",
        "-oBatchMode=yes",
        "-oIdentitiesOnly=yes",
        "-oClearAllForwardings=yes",
        "-oForwardAgent=no",
        "-oStrictHostKeyChecking=yes",
        "-oUpdateHostKeys=no",
        "-oUserKnownHostsFile=" + str(config / "known_hosts"),
        "-oGlobalKnownHostsFile=/dev/null",
        "-oConnectTimeout=8",
        "-i",
        str(config / "identity"),
        "reader-feed@192.168.1.41",
        "manifest",
    ]
    with subprocess.Popen(
        args, stdout=subprocess.PIPE, stdin=subprocess.DEVNULL
    ) as proc:
        data = proc.stdout.read(16385)
        if len(data) > 16384:
            proc.kill()
            raise ValueError("Oversized release")
        if proc.wait(timeout=10):
            raise RuntimeError("Manifest transport failed")
    if data and accept(
        json.loads(data), key, Path("/var/lib/reader-releases/stable.json")
    ):
        print("Accepted signed Reader release")


if __name__ == "__main__":
    receive()
