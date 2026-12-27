"""Single-use 3G.14 check. No web routes, durable stores or legacy API tokens."""

import getpass
import json
import logging
import secrets
import sys
import time
from pathlib import Path

import httpx
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from dotenv import dotenv_values

from app.accounts import APP, Accounts, Login, identity

ORIGIN = "https://news.lawipac.com"


class Stop(Exception):
    pass


def require(condition):
    if not condition:
        raise Stop


class Verification(Accounts):
    instance = ORIGIN

    def __init__(self, transport=None):
        self.allow = {3}
        self.clock = time.time
        self.vault = AESGCM(AESGCM.generate_key(bit_length=256))
        self._open_store(":memory:")
        self.client = httpx.Client(
            transport=transport,
            trust_env=False,
            follow_redirects=False,
            timeout=httpx.Timeout(12, connect=5),
        )
        self.started = time.monotonic()
        self.gets = self.posts = 0
        self.step = "identity"
        self.authorized = False
        self.missing = False
        self.admin = None
        self.others = None
        self.status = None

    def call(self, path, auth=None, token=None, body=None):
        require(time.monotonic() - self.started < 90 and self.gets + self.posts < 16)
        require(path in ("me", "version", "api-keys"))
        require(
            (auth is not None and auth[0] == "dev" and token is None)
            or (auth is None and token and path == "me")
        )
        require(self.authorized or path == "me" and auth)
        if body is not None:
            require(
                self.step == "initial login"
                and self.missing
                and not self.posts
                and auth
                and path == "api-keys"
                and body == {"description": "reader-app"}
            )
            self.posts += 1
        else:
            self.gets += 1
        self.status = None
        with self.client.stream(
            "GET" if body is None else "POST",
            ORIGIN + "/v1/" + path,
            auth=auth,
            headers={"X-Auth-Token": token} if token else {},
            json=body,
        ) as response:
            self.status = response.status_code
            require(self.status == (200 if body is None else 201))
            buf = bytearray()
            for chunk in response.iter_bytes():
                require(len(buf) + len(chunk) <= 1000000)
                buf.extend(chunk)
            result = json.loads(buf)
        if path == "me":
            u = identity(result)
            require(u["id"] == 3 and u["username"] == "dev")
            if self.admin is None:
                self.admin = u["is_admin"]
            require(self.admin == u["is_admin"])
            self.authorized = True
            return u
        if path == "api-keys" and body is None:
            require(isinstance(result, list))
            others = {}
            for k in result:
                require(
                    k["user_id"] == 3
                    and type(k["id"]) is int
                    and k["id"] not in others
                    and isinstance(k["token"], str)
                    and k["token"]
                )
                if k["description"].casefold() != APP:
                    others[k["id"]] = (k["description"], k["token"])
            if self.others is None:
                self.others = others
            require(self.others == others)
            return [k for k in result if k["description"].casefold() == APP]
        return result

    def run(self, password):
        data = Login(username="dev", password=password)
        auth = ("dev", password)
        self.call("me", auth=auth)
        self.step = "version"
        build = self.call("version", auth=auth)
        commit = build.get("commit", "")
        require(
            build["version"] == "2.3.5"
            and 8 <= len(commit) <= 40
            and "faecfa2fac61a91f4f69550bb1afd506c4b51749".startswith(commit)
        )
        self.step = "initial login"
        self.missing = True
        raw, _ = self.login(data)
        self.missing = False
        require(self.session(raw)["uid"] == 3)
        row = self.row(3)
        kid = row["kid"]
        secret = self.secret(row)
        require(secret.encode() not in row["ciphertext"])
        self.step = "repeat login"
        self.login(data)
        require(
            self.row(3)["kid"] == kid
            and secrets.compare_digest(self.secret(self.row(3)), secret)
        )
        self.step = "local credential recovery"
        self.revoke(3)
        require(self.row(3)["ciphertext"] is None)
        raw, _ = self.login(data)
        require(
            self.session(raw)["uid"] == 3
            and self.row(3)["kid"] == kid
            and secrets.compare_digest(self.secret(self.row(3)), secret)
        )
        self.step = "final inventory"
        key = self.find(3, auth)
        require(
            key and key["id"] == kid and secrets.compare_digest(key["token"], secret)
        )
        print(
            "PASS dev ID 3, 2.3.5, admin",
            self.admin,
            "reader-app",
            "created" if self.posts else "reused",
            "repeat and recovery identical, unrelated credentials unchanged",
            self.gets,
            "GET",
            self.posts,
            "POST",
        )


def main():
    logging.disable(logging.CRITICAL)
    cfg = dotenv_values(Path(__file__).resolve().parents[1] / ".env", interpolate=False)
    require(
        sys.argv[1:] == ["--dev-3"]
        and cfg.get("MINIFLUX_URL") == ORIGIN
        and cfg.get("MINIFLUX_EXPECTED_USERNAME") == "dev"
        and cfg.get("MINIFLUX_EXPECTED_USER_ID") == "3"
    )
    require(sys.stdin.isatty())
    password = getpass.getpass("Development password: ")
    check = Verification()
    try:
        check.run(password)
    except Exception as exc:  # noqa: BLE001 - never expose upstream bodies
        print(
            "STOP",
            check.step,
            type(exc).__name__,
            "HTTP",
            check.status,
            "GET",
            check.gets,
            "POST attempted",
            check.posts,
        )
        return 1
    finally:
        check.close()
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:  # noqa: BLE001 - suppress credential-bearing tracebacks
        sys.exit("Verification prerequisites unavailable")
