"""Stream pinned Docker Hub AMD64 manifests to docker load, no credentials on disk."""

import hashlib
import json
import shutil
import sys
import tarfile
import tempfile
import urllib.request
from pathlib import Path

IMAGES = {
    "node": "1e2a191da7ef812346099744c3eabe9206ad21fdde53e9c2f5d2eaa76aeb60e0",
    "python": "139b4d7d7a59d354cc889099e972f4b3e1652b71ee03209024e74c76660d8ac7",
}


def stage(name, dest):
    digest = "sha256:" + IMAGES[name]
    url = (
        "https://auth.docker.io/token?service=registry.docker.io&scope=repository:library/"
        + name
        + ":pull"
    )
    with urllib.request.urlopen(url, timeout=30) as response:
        token = json.load(response)["token"]

    def fetch(kind, ref):
        path = dest / "blobs" / "sha256" / ref.removeprefix("sha256:")
        path.parent.mkdir(parents=True, exist_ok=True)
        req = urllib.request.Request(
            "https://registry-1.docker.io/v2/library/" + name + "/" + kind + "/" + ref
        )
        req.add_unredirected_header("Authorization", "Bearer " + token)
        req.add_header(
            "Accept",
            "application/vnd.oci.image.manifest.v1+json"
            if kind == "manifests"
            else "*/*",
        )
        with (
            urllib.request.urlopen(req, timeout=180) as response,
            path.open("wb") as out,
        ):
            shutil.copyfileobj(response, out)
        with path.open("rb") as f:
            if "sha256:" + hashlib.file_digest(f, "sha256").hexdigest() != ref:
                raise ValueError("Image digest mismatch")
        return path

    manifest = fetch("manifests", digest)
    data = json.loads(manifest.read_bytes())
    for item in [data["config"], *data["layers"]]:
        fetch("blobs", item["digest"])
    (dest / "oci-layout").write_text('{"imageLayoutVersion":"1.0.0"}')
    tag = "reader-ci-" + name + ":" + IMAGES[name][:12]
    descriptor = {
        "mediaType": data["mediaType"],
        "digest": digest,
        "size": manifest.stat().st_size,
        "annotations": {"io.containerd.image.name": "docker.io/library/" + tag},
    }
    (dest / "index.json").write_text(
        json.dumps({"schemaVersion": 2, "manifests": [descriptor]})
    )
    with tarfile.open(fileobj=sys.stdout.buffer, mode="w|") as tar:
        for f in dest.iterdir():
            tar.add(f, arcname=f.name)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as directory:
        stage(sys.argv[1], Path(directory))
