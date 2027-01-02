"""Registration state machine shared by the local review and isolated site worker."""

import hashlib
import hmac
import ipaddress
import json
import os
import re
import secrets
from email.message import EmailMessage

import httpx
from fastapi import HTTPException

from .accounts import Login, digest, identity
from .starter import initialize, snapshot
from .subscriptions import export_opml, require

DOMAIN = r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}"


def domains(values):
    normalized = sorted({d.strip().lower() for d in values})
    require(
        1 <= len(normalized) <= 20
        and all(len(d) <= 120 and re.fullmatch(DOMAIN, d) for d in normalized),
        "Enter exact domains without @ or wildcards.",
    )
    return normalized


def address(value, allowed):
    name, _, domain = value.strip().lower().partition("@")
    require(
        value.isascii()
        and len(name) <= 64
        and len(name) + len(domain) < 128
        and re.fullmatch(r"[\w-]+(?:\.[\w-]+)*", name)
        and re.fullmatch(DOMAIN, domain),
        "Use a valid email address without plus aliases.",
    )
    require(
        domain in allowed,
        "Email domain not allowed. Registration is restricted to "
        + ", ".join("@" + d for d in allowed)
        + ". Use an eligible address or contact the administrator.",
        403,
    )
    return name + "@" + domain


def source_ip(peer, forwarded="", trusted=()):
    ip = ipaddress.ip_address(peer)
    if str(ip) in trusted:
        require(forwarded and "," not in forwarded, "Unverified client address", 403)
        try:
            ip = ipaddress.ip_address(forwarded.strip())
        except ValueError:
            raise HTTPException(403, "Unverified client address") from None
    if ip.version == 6:
        ip = (
            ip.ipv4_mapped
            or ipaddress.ip_network((ip, 64), strict=False).network_address
        )
    return str(ip)


def message(email, code=None):
    mail = EmailMessage()
    mail["From"] = "News Intelligence Reader <mailer@lawipac.com>"
    mail["To"] = email
    mail["Subject"] = "Verify your Reader email" if code else "Reader delivery test"
    line = (
        "Your verification code expires in 10 minutes. Never share it."
        if code
        else "Test message only."
    )
    mail.set_content(
        f"News Intelligence Reader\n{code or ''}\n{line}\nIf you did not request this, ignore this email."
    )
    mail.add_alternative(
        f"<h2>News Intelligence Reader</h2><h1>{code or ''}</h1><p>{line}</p><p>If you did not request this, ignore this email.</p>",
        subtype="html",
    )
    return mail


class Registration:
    def __init__(
        self, registry, key_path, mail, service_token, initial, *, enabled=False
    ):
        self.reg = registry
        self.sql = registry.db.execute
        self.clock = registry.clock
        self.mail = mail
        self.token = service_token
        self.master = enabled
        self.welcomes = {}
        if not key_path.exists():
            if self.sql(
                "SELECT 1 FROM sqlite_master WHERE name='registration_policy'"
            ).fetchone():
                raise RuntimeError("Missing registration key")
            with os.fdopen(
                os.open(key_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb"
            ) as f:
                f.write(secrets.token_bytes(32))
        self.key = key_path.read_bytes()
        if len(self.key) != 32:
            raise RuntimeError("Invalid registration key")
        registry.db.executescript("""
        CREATE TABLE IF NOT EXISTS registration_policy(id INTEGER PRIMARY KEY,enabled INTEGER,domains TEXT);
        CREATE TABLE IF NOT EXISTS registration_challenges(handle TEXT PRIMARY KEY, recipient TEXT UNIQUE, proof BLOB, attempts INTEGER, expires REAL, verified REAL, version INTEGER);
        CREATE TABLE IF NOT EXISTS registration_limits(recipient TEXT, source TEXT, at REAL);
        CREATE INDEX IF NOT EXISTS registration_time ON registration_limits(at);
        CREATE TABLE IF NOT EXISTS registration_templates(version INTEGER PRIMARY KEY, xml TEXT, published REAL);
        CREATE TABLE IF NOT EXISTS registration_activity(at REAL,event TEXT, actor INTEGER);
        CREATE TABLE IF NOT EXISTS registration_accounts(email TEXT PRIMARY KEY,uid INTEGER UNIQUE,verified REAL, created REAL,version INTEGER,state TEXT,origin TEXT);
        """)
        self.sql(
            "insert or ignore into registration_policy values(1,?,?)",
            (enabled, json.dumps(["lawipac.com"])),
        )
        if not self.version():
            self.publish(initial())
        self.clean()

    def version(self):
        return self.sql("select max(version) from registration_templates").fetchone()[0]

    def publish(self, xml):
        self.sql(
            "insert into registration_templates(xml,published) values(?,?)",
            (export_opml(snapshot(xml))["xml"], self.clock()),
        )

    def library(self, version):
        row = self.sql(
            "select xml from registration_templates where version=?", (version,)
        ).fetchone()
        require(row, "Unknown template")
        return snapshot(row[0])

    def audit(self, event, actor=None):
        self.sql(
            "insert into registration_activity values(?,?,?)",
            (self.clock(), event, actor),
        )

    def clean(self):
        now = self.clock()
        for key, (_, expiry) in list(self.welcomes.items()):
            if expiry <= now:
                self.welcomes.pop(key, None)
        self.sql("delete from registration_limits where at<=?", (now - 3600,))
        self.sql("delete from registration_activity where at<=?", (now - 90 * 86400,))
        self.sql("delete from registration_challenges where expires<=?", (now,))
        if hasattr(self.mail, "discard_expired"):
            self.mail.discard_expired(
                {
                    row[0]
                    for row in self.sql(
                        "select handle from registration_challenges where proof is not null"
                    )
                }
            )

    def policy(self):
        row = self.sql("select * from registration_policy").fetchone()
        return {
            "enabled": bool(self.master and row["enabled"]),
            "domains": json.loads(row["domains"]),
        }

    def configure(self, enabled, values):
        self.sql(
            "update registration_policy set enabled=?,domains=?",
            (enabled, json.dumps(domains(values))),
        )
        self.sql("delete from registration_challenges")
        self.clean()

    def check(self, email):
        policy = self.policy()
        require(policy["enabled"], "Registration is closed.", 403)
        return address(email, policy["domains"])

    def mac(self, text):
        return hmac.digest(self.key, text.encode(), hashlib.sha256)

    def send(self, email, ip):
        email = self.check(email)
        self.clean()
        now = self.clock()
        recipient = self.mac("email:" + email)
        source = self.mac("ip:" + ip)
        n, last = self.sql(
            "select count(*),max(at) from registration_limits where recipient=?",
            (recipient,),
        ).fetchone()
        require(
            n < 5
            and (last is None or now - last >= 60)
            and self.sql(
                "select count(*) from registration_limits where source=?", (source,)
            ).fetchone()[0]
            < 20,
            "Too many requests. Wait at least a minute before trying again.",
            429,
        )
        self.sql(
            "insert into registration_limits values(?,?,?)", (recipient, source, now)
        )
        handle = secrets.token_urlsafe(32)
        code = f"{secrets.randbelow(1000000):06d}"
        try:
            self.mail.send(handle, message(email, code))
        except OSError:
            self.audit("Delivery failed")
            raise HTTPException(
                503, "Email delivery unavailable. Try again later."
            ) from None
        self.sql(
            "insert or replace into registration_challenges values(?,?,?,0,?,NULL,?)",
            (
                digest(handle),
                recipient,
                self.mac(handle + code),
                now + 600,
                self.version(),
            ),
        )
        self.audit("Code sent")
        self.clean()
        return handle

    def challenge(self, email, handle, verified):
        email = self.check(email)
        self.clean()
        row = self.sql(
            "select * from registration_challenges where handle=? and recipient=?",
            (digest(handle), self.mac("email:" + email)),
        ).fetchone()
        require(
            row and (row["verified"] is not None) == verified,
            "Code expired or already used. Request a new code.",
            409,
        )
        return email, row

    def verify(self, email, handle, code):
        email, row = self.challenge(email, handle, False)
        if not hmac.compare_digest(row["proof"], self.mac(handle + code)):
            self.sql(
                "update registration_challenges set attempts=attempts+1 where handle=?",
                (row["handle"],),
            )
            self.sql("delete from registration_challenges where attempts>=5")
            self.clean()
            self.audit("Invalid code")
            raise HTTPException(
                422,
                "Incorrect code."
                if row["attempts"] < 4
                else "Attempt limit reached. Request another code.",
            )
        grant = secrets.token_urlsafe(32)
        now = self.clock()
        self.sql(
            "update registration_challenges set handle=?,verified=?,expires=?,proof=NULL where handle=?",
            (digest(grant), now, now + 900, row["handle"]),
        )
        self.audit("Email verified")
        self.clean()
        return grant

    def service(self, path, body=None):
        return self.reg.call(path, token=self.token, body=body)

    def lookup(self, email):
        return next(
            (
                identity(u)
                for u in self.service("users")
                if u["username"].lower() == email
            ),
            None,
        )

    def finish(self, email, grant, password, starter):
        email, challenge = self.challenge(email, grant, True)
        require(
            len(password) >= 15
            and len(password.encode()) <= 72
            and password.strip()
            and "\x00" not in password,
            "Use at least 15 characters and at most 72 UTF-8 bytes.",
        )
        try:
            return self.provision(email, challenge, password, starter)
        except (httpx.HTTPError, ValueError):
            self.audit("Setup interrupted")
            raise HTTPException(
                503,
                "Setup interrupted. Retry with the same password.",
            ) from None

    def provision(self, email, challenge, password, starter):
        job = self.sql(
            "select * from registration_accounts where email=?", (email,)
        ).fetchone()
        conflict = "An account already exists. Sign in or contact the administrator."
        require(not job or job["state"] != "READY", conflict, 409)
        found = self.lookup(email) if not job or job["uid"] is None else None
        if not job:
            require(found is None, conflict, 409)
            self.sql(
                "insert into registration_accounts values(?,NULL,?,NULL,?,'EMAIL_VERIFIED','self-service')",
                (email, challenge["verified"], challenge["version"] if starter else 0),
            )
            job = self.sql(
                "select * from registration_accounts where email=?", (email,)
            ).fetchone()
        uid = job["uid"]
        if uid is None:
            if found:
                # An ambiguous create must never attach to an unrelated identity.
                require(
                    job["state"] == "CREATING" and not found["is_admin"], conflict, 409
                )
                require(
                    identity(self.reg.call("me", auth=(email, password))) == found,
                    conflict,
                    409,
                )
            else:
                self.sql(
                    "update registration_accounts set state='CREATING' where email=?",
                    (email,),
                )
                found = identity(
                    self.service(
                        "users",
                        {"username": email, "password": password, "is_admin": False},
                    )
                )
            require(found["username"] == email and not found["is_admin"], conflict, 409)
            uid = found["id"]
            require(
                not self.reg.row(uid)
                and not self.sql(
                    "select 1 from reader_admission where uid=?", (uid,)
                ).fetchone(),
                conflict,
                409,
            )
            self.sql("BEGIN IMMEDIATE")
            try:
                self.reg.admission(uid, True)
                self.sql(
                    "update registration_accounts set uid=?,created=?,state='ACCOUNT_CREATED' where email=?",
                    (uid, self.clock(), email),
                )
                self.sql("COMMIT")
            except Exception:
                self.sql("ROLLBACK")
                if isinstance(self.reg.allow, set):
                    self.reg.allow.discard(uid)
                raise
        self.reg.admitted(uid)
        auth = (email, password)
        require(
            identity(self.reg.call("me", auth=auth))
            == {"username": email, "id": uid, "is_admin": False},
            conflict,
            409,
        )
        kid, token = self.reg.provision(uid, auth)
        expected = {"username": email, "id": uid, "is_admin": False}
        require(self.reg.verify(uid, token) == expected, conflict, 409)
        self.sql(
            "update registration_accounts set state='API_KEY_READY' where email=?",
            (email,),
        )
        if job["version"]:
            self.sql(
                "update registration_accounts set state='SUBSCRIPTIONS_PENDING' where email=?",
                (email,),
            )
            initialize(self.reg.client, token, self.library(job["version"]))
        require(self.reg.verify(uid, token) == expected, conflict, 409)
        self.sql("BEGIN IMMEDIATE")
        try:
            self.reg.admitted(uid)
            require(
                self.sql(
                    "delete from registration_challenges where handle=? and expires>?",
                    (challenge["handle"], self.clock()),
                ).rowcount
                == 1,
                "Verification expired. Verify your email again.",
                409,
            )
            nonce = secrets.token_bytes(12)
            encrypted = nonce + self.reg.vault.encrypt(
                nonce, token.encode(), self.reg.aad(uid, kid)
            )
            raw, _ttl = self.reg._save_session(
                Login(username=email, password=password), expected, kid, encrypted
            )
            self.sql(
                "update registration_accounts set state='READY' where email=?", (email,)
            )
            self.audit("Account ready", uid)
            self.sql("COMMIT")
        except Exception:
            self.sql("ROLLBACK")
            raise
        # The account and login are durable before this best-effort request.
        # Only the winning signup can reach this point, even after a retry.
        if job["version"]:
            try:
                response = self.reg.client.request(
                    "PUT",
                    "/v1/feeds/refresh",
                    headers={"X-Auth-Token": token},
                    timeout=4,
                )
                accepted = response.status_code == 204
            except (httpx.HTTPError, HTTPException, OSError):
                accepted = False
            self.welcomes[digest(raw)] = (
                "requested" if accepted else "unconfirmed",
                self.clock() + 300,
            )
        return raw

    def welcome(self, session_hash):
        state, expiry = self.welcomes.get(session_hash, (None, 0))
        return state if expiry > self.clock() else None
