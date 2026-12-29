"""Operator-installed Gitea publisher. No registry credentials enter job containers."""

import argparse
import base64
import hashlib
import io
import json
import os
import re
import subprocess
import tarfile
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

HOST = "git.lawipac.com"
NAME = "lawipac/news-intelligence-reader"
REPO = HOST + "/" + NAME
STATE = Path("/var/lib/gitea-runner/reader-publication")
DIGEST = r"sha256:[a-f0-9]{64}"
SHA = r"[a-f0-9]{40}"


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        raise ValueError("Unexpected registry redirect")


def tag_for(version, sha):
    if not re.fullmatch(r"[a-z0-9][a-z0-9._-]{0,63}", version) or not re.fullmatch(
        SHA, sha
    ):
        raise ValueError("Invalid release identity")
    return f"v{version}-{sha}"


def retention(records, pins, now):
    """Only recommend retiring old CI records. Never delete packages on push."""
    ordered = sorted(records, key=lambda r: r["published"], reverse=True)
    protected = set(pins) | {r["digest"] for r in ordered[:10]}
    return [
        r["tag"]
        for r in ordered[10:]
        if r["digest"] not in protected and now - r["published"] >= 30 * 86400
    ]


PREFIX = "/v2/" + NAME
MEDIA = "application/vnd.oci.image.manifest.v1+json"


def request(
    path,
    auth,
    method="GET",
    data=None,
    media="application/octet-stream",
    limit=2**20,
    offset=None,
):
    client = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
    req = urllib.request.Request(
        "https://" + HOST + path,
        data=data,
        method=method,
        headers={
            "Accept": MEDIA + ", application/json, application/octet-stream",
            "Content-Type": media,
        },
    )
    req.add_unredirected_header("Authorization", auth)
    if offset is not None:
        req.add_header("Content-Range", f"{offset}-{offset + len(data) - 1}")
    with client.open(req, timeout=90) as response:
        if method in ("POST", "PATCH"):
            location = urllib.parse.urlsplit(response.headers["Location"])
            if (
                location.netloc not in ("", HOST)
                or location.scheme not in ("", "https")
                or not location.path.startswith(PREFIX + "/blobs/uploads/")
            ):
                raise ValueError("Invalid upload location")
            return location.path + ("?" + location.query if location.query else "")
        raw = response.read(limit + 1)
        if len(raw) > limit:
            raise ValueError("Oversized response")
        return raw


def ticket(basic, scope):
    data = json.loads(
        request(
            "/v2/token?service=container_registry&scope=repository:"
            + NAME
            + ":"
            + scope,
            basic,
        )
    )
    return "Bearer " + data["token"]


def checksum(data):
    return "sha256:" + hashlib.sha256(data).hexdigest()


def manifest(basic, tag):
    auth = ticket(basic, "pull")
    try:
        data = request(PREFIX + "/manifests/" + tag, auth)
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return None
        raise
    return checksum(data), json.loads(data)["config"]["digest"]


def blob_path(digest):
    if not re.fullmatch(DIGEST, digest):
        raise ValueError("Bad digest")
    return "blobs/sha256/" + digest[7:]


def checked(data, descriptor):
    if checksum(data) != descriptor["digest"] or len(data) != descriptor["size"]:
        raise ValueError("Invalid content")
    return data


def upload(basic, tag, local, expected):
    auth = ticket(basic, "pull,push")
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "image.tar"
        docker("save", "--platform", "linux/amd64", "-o", str(path), local)
        with tarfile.open(path) as archive:

            def read(d):
                return checked(archive.extractfile(blob_path(d["digest"])).read(), d)

            [desc] = json.load(archive.extractfile("index.json"))["manifests"]
            if desc["digest"] != expected or desc["mediaType"] != MEDIA:
                raise ValueError("Export mismatch")
            raw = read(desc)
            obj = json.loads(raw)
            for item in [obj["config"], *obj["layers"]]:
                digest = item["digest"]
                try:
                    request(PREFIX + "/blobs/" + digest, auth, "HEAD")
                    continue
                except urllib.error.HTTPError as exc:
                    if exc.code != 404:
                        raise
                url = request(PREFIX + "/blobs/uploads/", auth, "POST", b"")
                payload = read(item)
                chunk = 512 * 1024
                for offset in range(0, len(payload), chunk):
                    url = request(
                        url,
                        auth,
                        "PATCH",
                        payload[offset : offset + chunk],
                        offset=offset,
                    )
                request(
                    url + ("&" if "?" in url else "?") + "digest=" + digest,
                    auth,
                    "PUT",
                    b"",
                )
            request(PREFIX + "/manifests/" + tag, auth, "PUT", raw, MEDIA)


def pull(basic, digest, tag):
    auth = ticket(basic, "pull")
    raw = request(PREFIX + "/manifests/" + digest, auth)
    if checksum(raw) != digest:
        raise ValueError("Manifest mismatch")
    obj = json.loads(raw)
    local = "reader-verified:" + tag
    descriptor = {
        "mediaType": MEDIA,
        "digest": digest,
        "size": len(raw),
        "annotations": {"io.containerd.image.name": "docker.io/library/" + local},
    }
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "pull.tar"
        with tarfile.open(path, "w") as tar:

            def add(name, content):
                entry = tarfile.TarInfo(name)
                entry.size = len(content)
                tar.addfile(entry, io.BytesIO(content))

            add("oci-layout", b'{"imageLayoutVersion":"1.0.0"}')
            add(
                "index.json",
                json.dumps({"schemaVersion": 2, "manifests": [descriptor]}).encode(),
            )
            add(blob_path(digest), raw)
            seen = set()
            for item in [obj["config"], *obj["layers"]]:
                key = item["digest"]
                if key in seen:
                    continue
                seen.add(key)
                add(
                    blob_path(key),
                    checked(
                        request(PREFIX + "/blobs/" + key, auth, limit=256 * 1024**2),
                        item,
                    ),
                )
        docker("load", "-i", str(path))
    return local


def docker(*args):
    return subprocess.run(
        ["docker", *args], check=True, capture_output=True, timeout=240
    ).stdout.decode()


def save(path, data):
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as f:
        json.dump(data, f, indent=2)
        f.write("\n")
    os.replace(f.name, path)


def verify_image(image, sha):
    info = json.loads(docker("image", "inspect", image))[0]
    cfg = info["Config"]
    labels = cfg["Labels"]
    if (
        info["Os"],
        info["Architecture"],
        cfg["User"],
        labels["org.opencontainers.image.revision"],
    ) != ("linux", "amd64", "10001:10001", sha):
        raise ValueError("Unexpected image configuration")
    if not re.fullmatch(DIGEST, info["Id"]):
        raise ValueError("Invalid config digest")
    identity = info["Id"]
    if info["Descriptor"]["mediaType"] == "application/vnd.oci.image.index.v1+json":
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "local.tar"
            docker("save", "--platform", "linux/amd64", "-o", str(path), image)
            with tarfile.open(path) as archive:
                [desc] = json.load(archive.extractfile("index.json"))["manifests"]
                identity = desc["digest"]
    return identity, tag_for(labels["org.opencontainers.image.version"], sha)


def publish(sha, check_only=False):
    if not re.fullmatch(SHA, sha):
        raise ValueError("Expected full commit")
    ledger = STATE / "releases.json"
    records = json.loads(ledger.read_text()) if ledger.exists() else []
    old = next((r for r in records if r["sha"] == sha), None)
    if check_only and not old:
        raise ValueError("No verified rollback record")
    if old:
        image, tag = old["image"], old["tag"]
        if not re.fullmatch(DIGEST, image) or not re.fullmatch(
            r"v[a-z0-9._-]{1,64}-" + sha, tag
        ):
            raise ValueError("Corrupt record")
    else:
        image, tag = verify_image("news-intelligence-reader:ci-" + sha, sha)
    auth = base64.b64encode((STATE / "auth").read_bytes().strip()).decode()
    basic = "Basic " + auth
    remote = manifest(basic, tag)
    if remote is None and not old:
        upload(basic, tag, "news-intelligence-reader:ci-" + sha, image)
        remote = manifest(basic, tag)
    if not remote or remote[0] != image or (old and old["digest"] != remote[0]):
        raise ValueError("Missing or conflicting registry manifest")
    digest = remote[0]
    ref = REPO + "@" + digest
    local = pull(basic, digest, tag)
    if verify_image(local, sha) != (image, tag):
        raise ValueError("Pulled image differs from recorded image")
    docker(
        "run",
        "--rm",
        "--read-only",
        "--network=none",
        "--cap-drop=ALL",
        "--security-opt=no-new-privileges",
        "--pids-limit=512",
        "--tmpfs=/tmp",
        local,
        "python",
        "-c",
        "from app.deployment import create; from pathlib import Path; assert Path('../frontend/dist/index.html').is_file()",
    )
    if not old:
        records.append(
            {
                "sha": sha,
                "image": image,
                "tag": tag,
                "digest": digest,
                "published": int(time.time()),
            }
        )
        save(ledger, records)
    pins = STATE / "pins"
    save(
        STATE / "retention-review.json",
        retention(
            records, pins.read_text().split() if pins.exists() else [], time.time()
        ),
    )
    print(REPO + ":" + tag)
    print(ref)


if __name__ == "__main__":
    import fcntl

    os.umask(0o077)
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["publish", "verify"])
    parser.add_argument("sha")
    args = parser.parse_args()
    with (STATE / "lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            publish(args.sha, args.action == "verify")
        except subprocess.CalledProcessError as e:
            detail = e.stderr.decode(errors="replace").lower()
            print(
                "Docker failure",
                [
                    x
                    for x in (
                        "unauthorized",
                        "denied",
                        "timeout",
                        "413",
                        "not found",
                        "refused",
                        "invalid",
                        "forbidden",
                        "unsupported",
                        "unknown flag",
                    )
                    if x in detail
                ],
            )
            raise SystemExit(1) from None
        except urllib.error.HTTPError as e:
            raise SystemExit(f"Registry HTTP {e.code}") from None
