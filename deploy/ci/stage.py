"""Operator-only dependency staging. Run against reviewed locks outside the runner."""

import base64
import concurrent.futures
import hashlib
import json
import re
import sys
import tomllib
import urllib.request
from pathlib import Path


def inputs(root):
    lock = json.loads((root / "frontend/package-lock.json").read_bytes())
    for key, pkg in lock["packages"].items():
        if (
            not key
            or "linux" not in pkg.get("os", ["linux"])
            or "x64" not in pkg.get("cpu", ["x64"])
        ):
            continue
        if pkg.get("inBundle"):
            continue
        url = pkg["resolved"]
        algo, digest = pkg["integrity"].split("-", 1)
        if algo != "sha512" or not url.startswith("https://registry.npmjs.org/"):
            raise ValueError(key)
        value = base64.b64decode(digest, validate=True).hex()
        yield url, algo, value, "npm/" + value + ".tgz"
    lock = tomllib.loads((root / "backend/uv.lock").read_text())
    for pkg in lock["package"]:
        if pkg["source"].get("virtual") == ".":
            continue
        for wheel in pkg["wheels"]:
            url = wheel["url"]
            name = url.rsplit("/", 1)[1]
            if not re.fullmatch(r"[\w.+-]+\.whl", name) or not url.startswith(
                "https://files.pythonhosted.org/"
            ):
                raise ValueError(name)
            if not re.search(
                r"-((?:py2[.])?py3[^-]*-none-any|cp312-cp312-manylinux[^/]+x86_64|cp3(?:[789]|1[012])-abi3-manylinux[^/]+x86_64|py3-none-manylinux[^/]+x86_64)\.whl$",
                name,
            ):
                continue
            algo, value = wheel["hash"].split(":")
            if algo != "sha256":
                raise ValueError(name)
            yield url, algo, value, "wheels/" + name
            break
        else:
            raise ValueError(pkg["name"])


def stage(root, dest):
    def download(item):
        url, algo, value, rel = item
        path = dest / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.exists() and hashlib.new(algo, path.read_bytes()).hexdigest() == value:
            return
        with urllib.request.urlopen(url, timeout=60) as response:
            data = response.read()
        if hashlib.new(algo, data).hexdigest() != value:
            raise ValueError(rel)
        path.write_bytes(data)

    items = list(inputs(root))
    with concurrent.futures.ThreadPoolExecutor(6) as pool:
        list(pool.map(download, items))
    print("Verified packages", len(items))


if __name__ == "__main__":
    stage(Path(sys.argv[1]), Path(sys.argv[2]))
