"""Wall-clock soak of the registration engine. No real SMTP or HTTP transports."""

import argparse
import re
import socket
import time
from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi import HTTPException

from app.management import ReviewAccounts
from app.registration import Registration
from app.starter import capture
from app.subscriptions import export_opml
from registration_fixture import Mailbox, SignupFixture


def offline(*args, **kwargs):
    raise AssertionError("Network prohibited")


def setup(root):
    fixture = SignupFixture(root)
    registry = ReviewAccounts(root, fixture, time.time, False)
    cats, feeds = fixture.catalog(1)
    xml = export_opml(capture(cats.values(), feeds.values()))["xml"]
    return fixture, Registration(
        registry,
        root / "secrets" / "registration.v1",
        Mailbox(),
        fixture.token,
        lambda: xml,
        enabled=True,
    )


def stop(f, r):
    r.reg.close()
    f.db.close()


def run(seconds, interval):
    socket.socket.connect = offline
    socket.getaddrinfo = offline
    start = time.monotonic()
    n = 0
    with TemporaryDirectory() as folder:
        root = Path(folder)
        f, r = setup(root)
        while time.monotonic() - start < seconds:
            email = f"sample{n}@lawipac.com"
            ip = f"192.0.2.{n % 220 + 1}"
            if n % 5 == 0:
                r.mail.down = True
                try:
                    r.send("fail" + email, ip)
                    raise AssertionError()
                except HTTPException as e:
                    assert e.status_code == 503
                r.mail.down = False
            handle = r.send(email, ip)
            code = re.search(
                r"\b\d{6}\b",
                r.mail.messages.pop(handle).get_body("plain").get_content(),
            )[0]
            if n % 4 == 0:
                stop(f, r)
                f, r = setup(root)
            grant = r.verify(email, handle, code)
            starter = n % 4 != 3
            if n % 4 in (0, 1):
                f.interrupt = "create" if n % 4 == 0 else "import"
                try:
                    r.finish(email, grant, "synthetic only passphrase", starter)
                    raise AssertionError()
                except HTTPException as exc:
                    assert exc.status_code == 503
                stop(f, r)
                f, r = setup(root)
            raw = r.finish(email, grant, "synthetic only passphrase", starter)
            row = r.reg.session(raw)
            assert not row["admin"] and row["username"] == email
            assert len(f.catalog(row["uid"])[1]) == (14 if starter else 0)
            assert not f.rows(row["uid"])
            n += 1
            assert (
                r.sql(
                    "select count(*) from registration_accounts where state='READY'"
                ).fetchone()[0]
                == n
            )
            if n % 10 == 0 or n == 1:
                print(
                    "Completed",
                    n,
                    "elapsed",
                    round(time.monotonic() - start, 2),
                    flush=True,
                )
            time.sleep(max(0, min(interval, seconds - (time.monotonic() - start))))
        r.clean()
        assert r.sql("pragma integrity_check").fetchone()[0] == "ok"
        assert f.db.execute("pragma integrity_check").fetchone()[0] == "ok"
        stop(f, r)
    print("PASS", n, "elapsed", time.monotonic() - start, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--seconds", type=int, default=7200)
    parser.add_argument("--interval", type=float, default=20)
    args = parser.parse_args()
    run(args.seconds, args.interval)
