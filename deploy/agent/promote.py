"""Trusted ubuntu-dev finalizer. Never execute checkout files."""

import hashlib
import http.client
import json
import os
import re
import stat
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from agent import atomic
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from feed import finalize
from release import FIXED, read, verify

ROOT = Path("/etc/reader-signing")
REPO = "lawipac/news-intelligence-reader"
WORKFLOW = "74f9b74f0b8e25aee7fc02fe480038716a606ae1132b576cd3ab1048e95fcf30"
POLICY = {
    "automatic": True,
    "rollback_compatible": True,
    "migration": "none",
    "schema": 1,
    "from_schema": 1,
}
LEDGER = Path("/var/lib/gitea-runner/reader-publication/releases.json")
OUT = Path("/var/lib/reader-signed/stable.json")


def api(path):
    conn = http.client.HTTPSConnection("git.lawipac.com", timeout=8)
    try:
        conn.request(
            "GET",
            "/api/v1/repos/" + REPO + "/" + path,
            headers={
                "Authorization": "token "
                + (ROOT / "evidence.token").read_text().strip()
            },
        )
        r = conn.getresponse()
        data = r.read(2097153)
        if r.status != 200 or len(data) > 2097152:
            raise RuntimeError(f"Evidence unavailable ({r.status})")
        return data if path.startswith("raw/") else json.loads(data)
    finally:
        conn.close()


def receipts():
    fd = os.open(LEDGER, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
    with os.fdopen(fd, "rb") as f:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise ValueError("Invalid ledger")
        data = f.read(8388609)
        if len(data) > 8388608:
            raise ValueError("Ledger too large")
        return json.loads(data)


def successful(r):
    return r["status"] == "completed" and r["conclusion"] == "success"


def candidate(get, ledger, floor):
    sha = get("branches/main")["commit"]["id"]
    if not re.fullmatch("[0-9a-f]{40}", sha):
        raise ValueError("Invalid head")
    runs = get("actions/runs?head_sha=" + sha + "&limit=20")["workflow_runs"]
    matching = [
        r
        for r in runs
        if r["head_sha"] == sha
        and r["head_branch"] == "main"
        and r["event"] == "push"
        and r["path"] == "reader.yml@refs/heads/main"
        and r["repository"]["full_name"] == REPO
    ]
    if not matching:
        return None
    run = max(matching, key=lambda r: r["id"])
    n = run["id"]
    if type(n) is not int or n <= floor or not successful(run):
        return None
    jobs = get(f"actions/runs/{n}/jobs")["jobs"]
    if len(jobs) != 1:
        raise ValueError("Unexpected jobs")
    j = jobs[0]
    if not successful(j) or (
        j["run_id"],
        j["head_sha"],
        j["name"],
        j["runner_id"],
        j["runner_name"],
    ) != (n, sha, "reader", 1, "ubuntu-dev-reader-01"):
        raise ValueError("Unexpected job")

    def raw(name):
        return get("raw/" + name + "?ref=" + sha)

    if hashlib.sha256(raw(".gitea/workflows/reader.yml")).hexdigest() != WORKFLOW:
        raise ValueError("Review workflow change")
    policy = json.loads(raw("deploy/agent/policy.json"))
    if policy != POLICY or any(
        type(policy[k]) is not type(v) for k, v in POLICY.items()
    ):
        raise ValueError("Manual deployment review required")
    version = raw("deploy/VERSION").decode("ascii").strip()
    (receipt,) = [r for r in ledger() if r["sha"] == sha]
    if get("branches/main")["commit"]["id"] != sha:
        return None
    record = dict(
        FIXED,
        **POLICY,
        sequence=n,
        run=n,
        version=version,
        revision=sha,
        digest=receipt["digest"],
        rehearsed=False,
    )
    return (
        record,
        receipt,
        {
            "id": n,
            "status": "success",
            "ref": "refs/heads/main",
            "commit_sha": sha,
            "repository": REPO,
        },
    )


def main():
    key = Ed25519PrivateKey.from_private_bytes((ROOT / "release.ed25519").read_bytes())
    state = ROOT / "automatic.json"
    old = verify(read(state), key.public_key()) if state.exists() else None
    result = candidate(api, receipts, max(11, old["run"] if old else 0))
    if result:
        finalize(*result, key, state)
    if state.exists():
        envelope = read(state)
        verified = verify(envelope, key.public_key())
        if not OUT.exists() or not OUT.stat().st_size or read(OUT) != envelope:
            atomic(OUT, envelope, True)
            os.chmod(OUT, 0o640)
            print("Published verified release", verified["run"], verified["revision"])


if __name__ == "__main__":
    main()
