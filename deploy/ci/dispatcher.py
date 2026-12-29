"""Trusted operator copy. One rootless runner and one build at a time."""

import io
import json
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.request
from pathlib import Path, PurePosixPath

BASE = Path(__file__).resolve().parent
API = "https://git.lawipac.com/api/v1/repos/lawipac/news-intelligence-reader"
LIMIT = 32 * 1024**2
IMAGE = "docker.gitea.com/runner-images@sha256:ad8c3a6b640493fd725c3f6b86818be8c9770939a2592011702cd0bc00cac61a"
FILES = re.compile(
    r"tests/fixtures/categories\.json|"
    r"backend/(?:[\w-]+\.py|app/[^/]+\.py|tests/.+|pyproject\.toml|uv\.lock)|"
    r"frontend/(?:src/.+|index\.html|vite\.config\.ts|tsconfig\.json|eslint\.config\.js|package(?:-lock)?\.json)|"
    r"deploy/(?:scripts/probe\.py|migration/[^/]+\.py|tests/test_[^/]+\.py|VERSION)"
)


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        raise ValueError("Unexpected redirect")


def fetch(path, token):
    client = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
    req = urllib.request.Request(API + path)
    req.add_unredirected_header("Authorization", "token " + token)
    with client.open(req, timeout=45) as response:
        data = response.read(LIMIT + 1)
    if len(data) > LIMIT:
        raise ValueError("Download limit")
    return data


def extract(data, root):
    size = 0
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as tar:
        for i, item in enumerate(tar):
            size += item.size
            name = PurePosixPath(item.name)
            if i > 5000 or size > LIMIT or name.is_absolute() or ".." in name.parts:
                raise ValueError("Unsafe archive")
            rel = "/".join(name.parts[1:])
            if not FILES.fullmatch(rel):
                continue
            if item.isdir():
                continue
            if not item.isfile() or item.issparse():
                raise ValueError("Unexpected archive member")
            dest = root / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            with dest.open("xb") as out:
                shutil.copyfileobj(tar.extractfile(item), out)


def docker(*args, timeout=20, data=None):
    return subprocess.run(
        ["docker", *args], input=data, capture_output=True, timeout=timeout, check=True
    ).stdout.decode()


def validate(request, branch):
    ref, sha, token = request.splitlines()
    if branch not in ("main", "verify/reader-ci") or ref != "refs/heads/" + branch:
        raise ValueError("Ref denied")
    if not re.fullmatch("[a-f0-9]{40}", sha) or not re.fullmatch(
        r"[a-zA-Z0-9._=-]{16,4096}", token
    ):
        raise ValueError("Invalid request")
    return sha, token


def source(request, branch, root):
    sha, token = validate(request, branch)
    head = json.loads(fetch("/branches/" + branch, token))
    if head["commit"]["id"] != sha:
        raise ValueError("Revision is no longer the branch head")
    extract(fetch("/archive/" + sha + ".tar.gz", token), root)
    return sha


def prepare(root, kit=BASE):
    for rel in (
        "frontend/package-lock.json",
        "backend/uv.lock",
        "backend/pyproject.toml",
    ):
        if (root / rel).read_bytes().replace(b"\r\n", b"\n") != (
            kit / rel
        ).read_bytes().replace(b"\r\n", b"\n"):
            raise ValueError("Dependency change requires operator staging")
    for directory in ("npm", "wheels"):
        shutil.copytree(kit / directory, root / directory)
    shutil.copyfile(kit / "Dockerfile", root / "Dockerfile")
    # Keep the outer workspace private. Docker preserves these inner modes.
    for entry in root.rglob("*"):
        entry.chmod(0o755 if entry.is_dir() else 0o644)


def build(root, sha):
    version = (root / "deploy/VERSION").read_text().strip()
    if not re.fullmatch(r"[\w.-]{1,64}", version):
        raise ValueError("Invalid version")
    tag = "news-intelligence-reader:ci-" + sha
    candidate = "reader-ci-candidate:" + sha
    docker(
        "buildx",
        "build",
        "--network=none",
        "--platform=linux/amd64",
        "--load",
        "--pull=false",
        "--progress=plain",
        "--build-arg",
        "REVISION=" + sha,
        "--build-arg",
        "VERSION=" + version,
        "-t",
        candidate,
        str(root),
        timeout=1100,
    )
    image = json.loads(docker("image", "inspect", candidate))[0]
    cfg = image["Config"]
    if (
        image["Os"],
        image["Architecture"],
        cfg["User"],
        cfg["Labels"]["org.opencontainers.image.revision"],
    ) != ("linux", "amd64", "10001:10001", sha):
        raise ValueError("Invalid runtime image")
    docker(
        "run",
        "--rm",
        "--network=none",
        "--read-only",
        "--cap-drop=ALL",
        "--security-opt=no-new-privileges",
        "--pids-limit=512",
        "--tmpfs=/tmp",
        image["Id"],
        "python",
        "-c",
        "from app.deployment import create; from pathlib import Path; assert Path('../frontend/dist/index.html').is_file()",
        timeout=60,
    )
    docker("tag", image["Id"], tag)
    docker("image", "rm", candidate)
    return f"Backend and frontend checks passed\nRuntime smoke passed\n{tag}\n{image['Id']}\nPASS {sha}\n"


def process(cid, branch, publish=False):
    if docker("inspect", "-f", "{{.Config.Image}}", cid).strip() != IMAGE:
        return
    try:
        request = docker(
            "exec",
            cid,
            "sh",
            "-c",
            "test -f /dev/shm/reader-request && head -c 8192 /dev/shm/reader-request && rm /dev/shm/reader-request",
        )
    except subprocess.CalledProcessError:
        return
    step = "source verification"
    try:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            sha = source(request, branch, root)
            del request
            step = "dependency verification"
            prepare(root)
            step = "offline checks and image build"
            result = build(root, sha)
        if publish:
            if branch != "main":
                raise ValueError("Publication requires main")
            step = "registry publication and digest verification"
            receipt = subprocess.run(
                [sys.executable, "-IB", str(BASE / "publisher.py"), "publish", sha],
                timeout=540,
                capture_output=True,
                check=True,
            ).stdout.decode()
            result = receipt + result
    except (
        ValueError,
        KeyError,
        OSError,
        subprocess.SubprocessError,
        tarfile.TarError,
    ) as error:
        if isinstance(error, subprocess.CalledProcessError):
            # Keep arbitrary test output and credentials out of the journal.
            for failure in re.findall(rb"FAILED ([\w./:-]+)", error.stderr or b"")[:10]:
                print("Failed test", failure[:160].decode(), flush=True)
            for marker in (
                b"pytest",
                b"ruff check",
                b"npm ci",
                b"npm run",
                b"ERROR",
                b"failed to resolve",
            ):
                if marker in (error.stderr or b""):
                    print("Build marker", marker.decode(), flush=True)
        result = f"FAIL {step} ({type(error).__name__})\n"
        print(result, flush=True)
    docker(
        "exec",
        "-i",
        cid,
        "sh",
        "-ec",
        "cat > /dev/shm/reader-output && mv /dev/shm/reader-output /dev/shm/reader-result",
        data=result.encode(),
    )


if __name__ == "__main__":
    while True:
        try:
            for container in docker(
                "ps", "--no-trunc", "-q", "--filter", "name=GITEA-ACTIONS-TASK-"
            ).splitlines():
                process(container, sys.argv[1], sys.argv[2:] == ["--publish"])
        except (OSError, subprocess.SubprocessError) as exc:
            print(type(exc).__name__, flush=True)
        time.sleep(4)
