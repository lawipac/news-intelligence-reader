"""Create a portable release from docker save. Never archive an entire working tree."""

import gzip
import hashlib
import io
import json
import shutil
import subprocess
import tarfile
import tempfile
import tomllib
from pathlib import Path


def checksum(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def package(image, directory):
    root = Path(__file__).resolve().parents[1]
    version = (root / "VERSION").read_text().strip()
    tag = "news-intelligence-reader:" + version
    with tarfile.open(image) as src:
        [manifest] = json.load(src.extractfile("manifest.json"))
        if manifest["RepoTags"] != [tag]:
            raise ValueError("Image tag differs from VERSION")
        raw = src.extractfile(manifest["Config"]).read()
        info = json.loads(raw)
        if (info["os"], info["architecture"], info["config"]["User"]) != (
            "linux",
            "amd64",
            "10001:10001",
        ):
            raise ValueError("Unexpected image platform or user")
        revision = info["config"]["Labels"]["org.opencontainers.image.revision"]
        image_id = "sha256:" + hashlib.sha256(raw).hexdigest()
    directory.mkdir(parents=True, exist_ok=False)
    with (
        image.open("rb") as source,
        gzip.open(
            directory / "reader-linux-amd64.tar.gz", "wb", compresslevel=6
        ) as out,
    ):
        shutil.copyfileobj(source, out)
    (directory / "IMAGE").write_bytes((tag + "\n").encode())
    (directory / "IMAGE_ID").write_bytes((image_id + "\n").encode())
    for guide in (
        "INSTALL.md",
        "VERIFICATION.md",
        "README.md",
        "CONFIGURATION.md",
        "MIGRATION.md",
        "UPGRADE.md",
        "ROLLBACK.md",
        "SECURITY.md",
        "TROUBLESHOOTING.md",
    ):
        (directory / guide).write_bytes(
            (root / guide).read_bytes().replace(b"\r\n", b"\n")
        )
    inventory = {}
    with tarfile.open(directory / "deployment-kit.tar.gz", "w:gz") as kit:
        for pattern in (
            "*.md",
            "VERSION",
            "compose.yaml",
            ".env.example",
            "install.sh",
            "examples/*.yaml",
            "scripts/*.sh",
            "scripts/*.py",
            "migration/*.py",
            "tests/*.sh",
            "tests/*.py",
            "tests/synthetic.env",
        ):
            for f in sorted(root.glob(pattern)):
                if f.is_symlink():
                    raise ValueError("Unexpected link")
                path = f.relative_to(root).as_posix()
                b = f.read_bytes().replace(b"\r\n", b"\n")
                if path == ".env.example":
                    b = b.replace(b"news-intelligence-reader:3h.26", tag.encode())
                member = tarfile.TarInfo(path)
                member.size = len(b)
                member.mode = 0o755 if path.endswith(".sh") else 0o644
                kit.addfile(member, io.BytesIO(b))
                inventory[path] = hashlib.sha256(b).hexdigest()
    record = {
        "package": "1.0.1",
        "platform": "linux/amd64",
        "tag": tag,
        "image_id": image_id,
        "revision": revision,
        "kit": inventory,
    }
    (directory / "manifest.json").write_text(
        json.dumps(record, indent=2), encoding="utf8"
    )
    # Lockfile inventory includes builder and development dependencies.
    python_lock = root.parent / "backend/uv.lock"
    node_lock = root.parent / "frontend/package-lock.json"
    lock_inventory = {
        "scope": "Locked packages including development and platform alternatives",
        "locks": {f.name: checksum(f) for f in (python_lock, node_lock)},
        "python": sorted(
            {
                p["name"] + "==" + p["version"]
                for p in tomllib.loads(python_lock.read_text(encoding="utf8"))[
                    "package"
                ]
                if "version" in p
            }
        ),
        "node": {
            n: p["version"]
            for n, p in json.loads(node_lock.read_text(encoding="utf8"))[
                "packages"
            ].items()
            if n and "version" in p
        },
    }
    (directory / "dependencies.json").write_text(
        json.dumps(lock_inventory, indent=2), encoding="utf8"
    )
    lines = [checksum(f) + "  " + f.name + "\n" for f in sorted(directory.iterdir())]
    (directory / "SHA256SUMS").write_bytes("".join(lines).encode())
    print(directory, tag, image_id)


if __name__ == "__main__":
    base = Path(__file__).resolve().parents[1]
    v = (base / "VERSION").read_text().strip()
    with tempfile.TemporaryDirectory() as tmp:
        image = Path(tmp) / "reader.tar"
        subprocess.run(
            ["docker", "save", "-o", str(image), "news-intelligence-reader:" + v],
            check=True,
        )
        package(image, base / "releases" / v)
