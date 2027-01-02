"""Explicit container profile. No dotenv loading or network access on startup."""

import asyncio
import ipaddress
import os
import re
from pathlib import Path
from urllib.parse import urlsplit

from . import studio_status

INTERNAL = "http://miniflux:8080"
IDENTITY = "https://news.lawipac.com"
PROVIDERS = {"KOKORO": 8880, "TRANSLATION": 8881, "MANDARIN": 8882}


def enabled():
    return os.getenv("READER_PROFILE") == "container"


def origin(value):
    url = urlsplit(value)
    if (
        not url.hostname
        or url.scheme != "https"
        or value != "https://" + url.netloc
        or not re.fullmatch(r"[a-z0-9.-]+(:[0-9]{1,5})?", url.netloc)
        or url.port == 0
    ):
        raise ValueError(
            "Expected a lowercase HTTPS origin without path or credentials"
        )
    return value


def upstream():
    if not enabled():
        return IDENTITY
    value = os.environ["MINIFLUX_URL"]
    if value == INTERNAL:
        return value
    if value == os.environ["READER_PUBLIC_URL"]:
        raise ValueError("Reader cannot be its own upstream")
    return origin(value)


def studio(name):
    port = PROVIDERS[name]
    if not enabled():
        return f"http://127.0.0.1:{port}"
    value = os.environ[f"READER_{name}_BASE_URL"]
    if value.startswith("https://"):
        return origin(value)
    addr = ipaddress.IPv4Address(urlsplit(value).hostname or "")
    if value != f"http://{addr}:{port}" or not any(
        addr in ipaddress.ip_network(net)
        for net in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "100.64.0.0/10")
    ):
        raise ValueError("Expected a private Studio endpoint")
    return value


async def wait_available(asset, audio, translations, allowed, notify):
    """Retry only a health probe, never an ambiguous forced replacement."""
    if not enabled():
        return False
    name = {"en": "English", "zh": "Mandarin", "text": "Translation"}[asset]
    waited = False
    while allowed():
        probe = await studio_status.probe(name, audio, translations)
        if probe["state"] not in ("Unavailable", "Timed out", "Busy", "Loading"):
            return waited
        notify(f"Waiting for {name} Studio")
        waited = True
        for _ in range(12):
            if not allowed():
                return False
            await asyncio.sleep(5)
    return False


def create():
    from . import multi
    from .site_accounts import SiteAccounts

    if not enabled() or os.getenv("READER_MULTI_ACCOUNTS") != "all":
        raise RuntimeError("Explicit container profile required")
    public = origin(os.environ["READER_PUBLIC_URL"])
    identity = origin(os.environ["MINIFLUX_INSTANCE_ID"])
    upstream()
    for name in PROVIDERS:
        studio(name)
    data = Path(os.environ["READER_DATA_DIR"])
    keys = Path(os.environ["READER_SECRET_DIR"])
    dist = Path(__file__).resolve().parents[2] / "frontend/dist"
    if (
        not (
            data.is_absolute()
            and keys.is_absolute()
            and data.is_dir()
            and keys.is_dir()
            and (dist / "index.html").is_file()
        )
        or (data / "miniflux/pending-verification.json").exists()
    ):
        raise RuntimeError("Check mounted storage, write journal and accounts frontend")
    for name in ("TRANSLATION", "MANDARIN"):
        os.environ[f"READER_{name}_KEY_FILE"] = str(keys / (name.lower() + ".key"))
    registry = SiteAccounts(data / "multi", keys)
    registry.instance = identity
    try:
        for row in registry.db.execute(
            "SELECT * FROM accounts WHERE ciphertext IS NOT NULL"
        ):
            registry.secret(row)
        registration = None
        if os.getenv("READER_REGISTRATION_ENABLED") == "true":
            import logging
            import sqlite3

            from fastapi import HTTPException

            from .site_registration import configured

            try:
                registration = configured(registry, data / "multi", keys)
            except (
                KeyError,
                ValueError,
                OSError,
                RuntimeError,
                sqlite3.Error,
                HTTPException,
            ):
                logging.getLogger(__name__).error(
                    "Registration configuration unavailable. Registration remains closed."
                )
        return multi.create(
            data / "multi",
            registry=registry,
            public=public,
            assets=dist,
            registration_worker=registration,
        )
    except Exception:
        registry.close()
        raise
