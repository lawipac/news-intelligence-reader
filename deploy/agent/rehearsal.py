"""Disposable rootless Linux test. Run only inside a fresh staged rehearsal directory."""

import json
import os
import sqlite3
import subprocess
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

from agent import Agent
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from release import FIXED, sign, verify
from runtime import Compose, sha

BASE = "reader-verified:v3h.26-500c0768e45cd59b00b9b4a466edb03d4edc5ca7"
BASE_ID = "sha256:26c21799593e19cbc2c6483c42d189a82db19320144305d3628290ddc824df03"


class Lab(Compose):
    def __init__(self, root):
        super().__init__(root)
        self.project = "reader11g" + root.name
        self.refs = {}
        self.tags = []
        self.events = []

    def docker(self, *args, timeout=120):
        if args[0] == "pull":
            assert (
                self.identity(args[-1]) in self.refs
                and self.refs[self.identity(args[-1])] == args[-1]
            )
            return ""
        if args[0] == "run":
            args = ("run", "--pull=never", *args[1:])
        result = subprocess.run(
            ["docker", *args],
            cwd=self.root,
            capture_output=True,
            check=False,
            text=True,
            timeout=timeout,
        )
        if result.returncode:
            print(result.stderr[-700:], flush=True)
            result.check_returncode()
        return result.stdout.strip()

    def identity(self, ref):
        return self.docker("image", "inspect", "--format", "{{.Id}}", ref)

    def compose(self, *args, **kwargs):
        return self.docker("compose", "--project-name", self.project, *args, **kwargs)

    def build(self, n, key):
        revision = f"{n:040x}"
        tag = self.project + ":" + str(n)
        recipe = Path("context/Dockerfile")
        recipe.write_text(
            f"""FROM {BASE}
COPY --chmod=644 app/ /app/backend/app/
COPY --chmod=644 probe.py /app/probe.py
COPY dist/ /app/frontend/dist/
LABEL org.opencontainers.image.revision={revision}
HEALTHCHECK --interval=3s --timeout=5s --retries=3 CMD ["python","/app/probe.py","--ready"]
"""
            + (
                'CMD ["python","-c","import time;time.sleep(240)"]\n'
                if n == 3
                else 'CMD ["python","-m","uvicorn","app.deployment:create","--factory","--uds","/tmp/lab.sock","--no-access-log","--no-proxy-headers"]\n'
            )
        )
        self.docker(
            "buildx",
            "build",
            "--load",
            "--network=none",
            "--pull=false",
            "--provenance=false",
            "-t",
            tag,
            str(recipe.parent.resolve()),
        )
        self.tags.append(tag)
        digest = self.identity(tag)
        self.refs[digest] = tag
        record = dict(
            FIXED,
            sequence=n,
            run=n,
            version="3h.26",
            revision=revision,
            digest=digest,
            automatic=True,
            rollback_compatible=True,
            migration="none",
            rehearsed=False,
            schema=1,
            from_schema=1,
        )
        return sign(
            record,
            key,
            {"sha": revision, "digest": digest, "tag": "v3h.26-" + revision},
            {
                "id": n,
                "status": "success",
                "ref": "refs/heads/main",
                "commit_sha": revision,
                "repository": "lawipac/news-intelligence-reader",
            },
        )

    def start(self, record):
        t = time.monotonic()
        try:
            super().start(record)
        finally:
            cid = self.compose("ps", "-aq", "reader")
            if cid:
                state = json.loads(self.docker("inspect", cid))[0]
                if state["State"]["Health"]["Status"] != "healthy":
                    print(
                        state["State"]["Health"]["Log"][-1]["Output"][-450:], flush=True
                    )
                    print(
                        self.compose("logs", "--tail", "8", "reader")[-500:], flush=True
                    )
                assert (
                    state["Image"] == record["digest"]
                    and state["HostConfig"]["NetworkMode"] == "none"
                )
                event = (
                    record["sequence"],
                    cid[:12],
                    state["State"]["Health"]["Status"],
                    round(time.monotonic() - t, 2),
                )
                self.events.append(event)
                print(event, flush=True)

    def run_test(self):
        assert self.identity(BASE) == BASE_ID
        # Private test transport only. No runner firewall or deployed code changes.
        probe = Path("context/probe.py")
        probe.write_text(
            probe.read_text().replace(
                "    client.request(",
                """    import socket
    client.sock = socket.socket(socket.AF_UNIX)
    client.sock.settimeout(4)
    client.sock.connect('/tmp/lab.sock')
    client.request(""",
            )
        )
        multi_source = Path("context/app/multi.py")
        guard = (
            'or not request.client\n            or request.client.host != "127.0.0.1"'
        )
        assert multi_source.read_text().count(guard) == 1
        multi_source.write_text(
            multi_source.read_text().replace(guard, "or request.client is not None")
        )
        key = Ed25519PrivateKey.generate()
        a, b, c = [self.build(n, key) for n in range(1, 4)]
        self.view.mkdir(parents=True)
        multi = self.root / "data/multi"
        multi.mkdir(parents=True)
        multi.chmod(0o777)  # Synthetic bind inside a private 0700 parent
        db = multi / "accounts.sqlite"
        with sqlite3.connect(db) as con:
            con.execute("CREATE TABLE sentinel AS SELECT 42 AS value")
        con.close()
        db.chmod(0o666)
        secret = self.root / "secrets/secrets/master.v1"
        secret.parent.mkdir(parents=True)
        secret.write_bytes(os.urandom(32))
        wav = multi / "sample.wav"
        wav.write_bytes(os.urandom(1024))
        hashes = {p: sha(p) for p in (secret, wav)}
        env = dict(
            line.split("=", 1)
            for line in Path("synthetic.env").read_text().splitlines()
            if line
        )
        env["READER_OPERATIONS_DIR"] = "/run/reader-operations"
        service = {
            "image": "${READER_IMAGE:?}",
            "network_mode": "none",
            "read_only": True,
            "cap_drop": ["ALL"],
            "security_opt": ["no-new-privileges:true"],
            "tmpfs": ["/tmp"],
            "mem_limit": "512m",
            "pids_limit": 512,
            "environment": env,
            "volumes": [
                "./data:/data",
                "./secrets:/keys:ro",
                "./deployment/view:/run/reader-operations:ro",
            ],
        }
        (self.root / "compose.yaml").write_text(
            json.dumps({"services": {"reader": service}})
        )
        (self.root / ".env").write_text("READER_IMAGE=" + self.tags[0] + "\n")
        agent = Agent(self.root / "deployment", key.public_key(), self)
        self.start(verify(a, key.public_key()))
        agent.initialize(a)
        assert agent.run("poll", b) == "paused"
        agent.run("resume")
        assert agent.run("dry-run", b) == "eligible"
        t = time.monotonic()
        result = agent.run("poll", b)
        print("update", result, round(time.monotonic() - t, 2), flush=True)
        assert (
            result == "degraded"
            and len(agent.s["dependencies"]) == 4
            and not any(agent.s["dependencies"].values())
        )
        assert agent.run("poll", c) == "rolled-back"
        assert agent.run("poll", c) == "failed"
        self.health(agent.s["current"])
        assert [(n, status) for n, _, status, _ in self.events] == [
            (1, "healthy"),
            (2, "healthy"),
            (3, "unhealthy"),
            (2, "healthy"),
        ]
        assert len({e[1] for e in self.events}) == 4
        assert not (self.view / "drain").exists()
        self.compose("stop", "reader")
        manifests = list(self.root.glob("backups/agent-*/checksums.json"))
        assert len(manifests) == 2
        for manifest in manifests:
            for name, digest in json.loads(manifest.read_text()).items():
                assert sha(manifest.parent / name) == digest
        assert all(sha(p) == v for p, v in hashes.items())
        with sqlite3.connect(db) as con:
            assert con.execute("PRAGMA integrity_check").fetchone() == ("ok",)
            assert con.execute("SELECT value FROM sentinel").fetchone() == (42,)
        print(
            "PASS rollback, quarantine, two snapshots, SQLite, key and audio sentinel",
            flush=True,
        )


def main():
    if (
        not __debug__
        or os.getuid() == 0
        or os.environ.get("DOCKER_HOST")
        != f"unix:///run/user/{os.getuid()}/docker.sock"
        or not Path.cwd().name.startswith("rehearsal-")
    ):
        raise RuntimeError("Requires isolated staging and user Docker")
    lab = Lab(Path(tempfile.mkdtemp(prefix="lab", dir=".")).resolve())
    with patch("runtime.reference", lambda r: lab.refs[r["digest"]]):
        try:
            lab.run_test()
        finally:
            if (lab.root / "compose.yaml").exists():
                lab.compose("down", "--timeout", "8")
            for tag in lab.tags:
                lab.docker("image", "rm", tag)


if __name__ == "__main__":
    main()
