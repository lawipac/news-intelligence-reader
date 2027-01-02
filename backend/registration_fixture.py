"""Loopback-only doubles for the 3K review."""

import secrets

import httpx

from app.accounts import digest
from app.management_fixture import ManagementFixture
from app.starter import snapshot


class SignupFixture(ManagementFixture):
    def __init__(self, root):
        super().__init__(root)
        self.token = secrets.token_hex(32)
        self.db.execute(
            "insert or ignore into people(username,is_admin,hash) values('reader-provisioner',1,'blocked')"
        )
        self.reload()
        self.service = next(
            i for i, p in self.people.items() if p["username"] == "reader-provisioner"
        )
        self.db.execute(
            "insert or replace into keys(user_id,description,token) values(?,?,?)",
            (self.service, "provisioning", self.token),
        )
        self.interrupt = None

    def credentials(self, pair):
        if pair.partition(":")[0].lower() == "reader-provisioner":
            return None
        return super().credentials(pair)

    def handle_owned(self, r, uid):
        if r.url.path == "/v1/import" and r.method == "POST":
            library = snapshot(r.content.decode())
            cats = {c["title"]: i for i, c in self.catalog(uid)[0].items()}
            for f in library["feeds"]:
                name = library["categories"][f["category"] - 1]["title"]
                self.db.execute(
                    "insert or ignore into feeds(user_id,category_id,title,feed_url) values(?,?,?,?)",
                    (uid, cats[name], f["title"], f["url"]),
                )
                if self.interrupt == "import":
                    self.interrupt = None
                    raise httpx.ReadTimeout("Synthetic partial import")
            return httpx.Response(201, json={"message": "Feeds imported successfully"})
        result = super().handle_owned(r, uid)
        if (
            r.url.path == "/v1/users"
            and r.method == "POST"
            and result.status_code == 201
        ):
            self.db.execute(
                "update categories set title='All' where user_id=?",
                (result.json()["id"],),
            )
            if self.interrupt == "create":
                self.interrupt = None
                raise httpx.ReadTimeout("Synthetic lost reply")
        return result

    def handle(self, r):
        result = super().handle(r)
        if (
            r.method == "GET"
            and r.url.path == "/v1/users"
            and result.status_code == 200
        ):
            return httpx.Response(
                200, json=[p for p in result.json() if p["id"] != self.service]
            )
        return result


class Mailbox:
    def discard_expired(self, active):
        self.messages = {
            tag: mail for tag, mail in self.messages.items() if digest(tag) in active
        }

    def __init__(self):
        self.down = False
        self.messages = {}

    def send(self, handle, message):
        if self.down:
            raise OSError("Synthetic delivery unavailable")
        if len(self.messages) >= 100:
            self.messages.pop(next(iter(self.messages)))
        self.messages[handle] = message
