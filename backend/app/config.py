"""Fail closed on conflicting reader modes."""

import os
from dataclasses import dataclass, field
from urllib.parse import urlsplit


def flag(name, default):
    value = os.getenv(name, default).lower()
    if value not in ("false", "true"):
        raise RuntimeError(f"Invalid boolean for {name}")
    return value == "true"


def preview():
    if (
        flag("READER_ENABLE_LIVE_READS", "false")
        or not flag("READER_MOCK_MODE", "true")
        or flag("READER_ALLOW_LIVE_WRITES", "false")
    ):
        raise RuntimeError("Live connections and live writes are disabled")
    enabled = flag("READER_READ_ONLY_PREVIEW", "false")
    if enabled and not flag("READER_READ_ONLY", "true"):
        raise RuntimeError("The API preview requires read-only mode")
    return enabled


@dataclass(frozen=True)
class Endpoint:
    origin: str
    token: str = field(repr=False)

    def __post_init__(self):
        try:
            url = urlsplit(self.origin)
            valid = (
                (
                    url.scheme == "https"
                    or (
                        os.getenv("READER_PROFILE") == "container"
                        and self.origin == "http://miniflux:8080"
                    )
                )
                and url.hostname
                and url.username is None
                and url.port != 0
                and url.path in ("", "/")
                and not url.query
                and not url.fragment
                and not any(
                    c.isspace() or c in "\\?#" or ord(c) < 32 for c in self.origin
                )
            )
        except ValueError:
            valid = False
        if (
            not valid
            or not self.token
            or not self.token.isascii()
            or not all(32 < ord(c) < 127 for c in self.token)
        ):
            raise ValueError("Invalid HTTPS origin or missing API credential")


def live_endpoint(writing=False):
    if not flag("READER_ENABLE_LIVE_READS", "false"):
        return None
    if (
        flag("READER_MOCK_MODE", "true")
        or flag("READER_READ_ONLY_PREVIEW", "false")
        or flag("READER_READ_ONLY", "true") == writing
        or flag("READER_ALLOW_LIVE_WRITES", "false") != writing
        or os.getenv("MINIFLUX_EXPECTED_USERNAME") != "dev"
        or os.getenv("MINIFLUX_URL") != "https://news.lawipac.com"
    ):
        raise RuntimeError("Invalid development read-only configuration")
    return Endpoint(os.environ["MINIFLUX_URL"], os.getenv("MINIFLUX_API_TOKEN", ""))
