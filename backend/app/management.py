"""Account and subscription routes shared by the mock, review and live Reader."""

import asyncio
import json
import re
from collections import Counter
from contextlib import contextmanager

import httpx
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field, PositiveInt, StrictBool

from .accounts import Accounts, digest, identity
from .miniflux import Page, list_params, project
from .review_fixtures import Library
from .subscriptions import (
    Catalog,
    Change,
    Import,
    export_opml,
    parse_opml,
    require,
)


async def filtered(source, view, category, limit, offset, feed):
    data = await source.get(f"feeds/{feed}/entries", **list_params(view, limit, offset))
    items = [project(row) for row in data["entries"]]
    require(
        all(
            x.feedId == feed and (not category or x.categoryId == category)
            for x in items
        ),
        "Subscription changed",
        409,
    )
    return Page(total=data["total"], items=items, offset=offset, limit=limit)


class ManagedLibrary(Library):
    preview = True

    def save(self, item, field, value):
        super().save(item, field, value)
        self.accounts.cache.pop(self.uid, None)

    async def counts(self, category=None, refresh=False):
        cats = {str(c["id"]): 0 for c in await self.get("categories")}
        stars = cats.copy()
        by_feed = Counter()
        by_star = Counter()
        total = starred = 0
        for row in self.fixture.rows(self.uid):
            if row["status"] != "unread":
                continue
            f = row["feed"]
            cat = f["category"]
            by_feed[str(f["id"])] += 1
            by_star[str(f["id"])] += int(row["starred"])
            cats[str(cat["id"])] += 1
            stars[str(cat["id"])] += int(row["starred"])
            if not cat["hide_globally"] and not f["hide_globally"]:
                total += 1
                starred += int(row["starred"])
        return {
            "feeds": by_feed,
            "starredFeeds": by_star,
            "unread": total,
            "starredUnread": starred,
            "categories": cats,
            "starredCategories": stars,
        }


class ManagementStore:
    def setup_management(self, initial):
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS reader_admission(uid INTEGER PRIMARY KEY,enabled INTEGER,changed REAL);
        CREATE TABLE IF NOT EXISTS management_audit(id INTEGER PRIMARY KEY,at REAL,actor INTEGER,operation TEXT,target INTEGER,outcome TEXT);
        CREATE TABLE IF NOT EXISTS management_operations(uid INTEGER,kind TEXT,signature TEXT,processed INTEGER,PRIMARY KEY(uid,kind));
        """)
        if not self.db.execute("SELECT 1 FROM reader_admission").fetchone():
            self.db.executemany(
                "INSERT INTO reader_admission VALUES(?,?,?)",
                [(uid, enabled, self.clock()) for uid, enabled in initial.items()],
            )
        self.allow = {
            r[0]
            for r in self.db.execute("SELECT uid FROM reader_admission WHERE enabled=1")
        }
        self.cache = {}
        self.imports = set()
        self.confirmations = {}

    def check(self, uid, password, admin=False):
        row = self.refresh(uid, True)
        if admin:
            require(row["admin"], "Administrator required", 403)
        if password is not None:
            recent = [
                t for t in self.confirmations.get(uid, []) if self.clock() - t < 60
            ]
            require(len(recent) < 6, "Wait a minute before confirming again.", 429)
            self.confirmations[uid] = recent + [self.clock()]
            try:
                person = identity(self.call("me", auth=(row["username"], password)))
            except HTTPException as exc:
                if exc.status_code == 401:
                    raise HTTPException(403, "Check your current password.") from None
                raise
            require(
                person["id"] == uid and (not admin or person["is_admin"]),
                "Identity mismatch",
                403,
            )

            self.confirmations.pop(uid, None)

    def admission(self, target, enabled):
        self.db.execute(
            "INSERT OR REPLACE INTO reader_admission VALUES(?,?,?)",
            (target, enabled, self.clock()),
        )
        if enabled:
            self.allow.add(target)
        else:
            self.allow.discard(target)

    @contextmanager
    def audit(self, uid, action, target):
        record = {"target": target}
        outcome = "failed"
        try:
            yield record
            outcome = "confirmed"
        except HTTPException as e:
            if e.status_code >= 500 or e.status_code == 409:
                outcome = "check"
            raise
        finally:
            self.db.execute(
                "INSERT INTO management_audit(at,actor,operation,target,outcome) VALUES(?,?,?,?,?)",
                (self.clock(), uid, action, record["target"], outcome),
            )
            self.cache.pop(uid, None)


class ReviewAccounts(ManagementStore, Accounts):
    def __init__(self, root, fixture, clock, scale):
        super().__init__(root, fixture.transport, set(), clock)
        self.setup_management({uid: scale or uid <= 10 for uid in fixture.people})

    def upstream(self, uid, path, method="GET", body=None):
        row = self.refresh(uid)
        try:
            response = self.client.request(
                method,
                "/v1/" + path,
                json=body,
                headers={"X-Auth-Token": self.secret(row)},
            )
        except httpx.HTTPError:
            raise HTTPException(
                503, "Outcome uncertain. Refresh before retrying."
            ) from None
        if response.status_code == 204:
            return None
        if response.status_code not in (200, 201):
            msg = {
                400: "Invalid or duplicate value.",
                404: "No matching resource.",
                403: "Permission denied.",
            }
            raise HTTPException(
                response.status_code,
                msg.get(
                    response.status_code,
                    "Operation not confirmed. Refresh before retrying.",
                ),
            )
        return response.json()


class AccountInput(BaseModel, extra="forbid"):
    current: str = Field(default="", repr=False, max_length=512)
    password: str = Field(default="", repr=False, max_length=512)
    username: str = Field(default="", max_length=128)
    enabled: StrictBool = False
    admin: StrictBool = False
    timezone: str = Field(default="", max_length=80)
    language: str = Field(default="", max_length=12)
    target: PositiveInt | None = None


def manage_routes(reg, spaces, context):
    api = APIRouter(prefix="/manage")

    def uid():
        return context.get().uid

    def call(path, method="GET", body=None):
        return reg.upstream(uid(), path, method, body)

    catalog = Catalog(call)

    @api.get("/library")
    async def library(refresh: bool = False):
        i = uid()
        cached = reg.cache.get(i)
        if not cached or refresh or cached[0] <= reg.clock():
            reg.cache[i] = (reg.clock() + 30, catalog.list())
        return reg.cache[i][1]

    @api.post("/library/{action}/{resource}")
    async def change(action: str, resource: PositiveInt, data: Change):
        require(
            action
            in {
                "subscribe",
                "discover",
                "new-category",
                "edit-feed",
                "edit-category",
                "move",
                "delete-category",
                "unsubscribe",
                "refresh",
                "refresh-all",
            }
        )
        require(uid() not in reg.imports, "Wait for the import to finish.", 409)
        with reg.audit(uid(), action, resource):
            result = catalog.apply(action, resource, data)
            if getattr(reg, "staged", False) or getattr(reg, "site", False):
                context.get().source.category_cache = None
                context.get().source.counters.invalidate()
            if action == "unsubscribe":
                owner = context.get()
                for i, item in list(owner.audio.items.items()):
                    if item.feedId == resource:
                        owner.audio.items.pop(i, None)
                        owner.translation.items.pop(i, None)
            return result

    @api.get("/export")
    async def export():
        with reg.audit(uid(), "export", uid()):
            return export_opml(catalog.list())

    @contextmanager
    def importing():
        require(uid() not in reg.imports, "Import already running.", 409)
        reg.imports.add(uid())
        try:
            yield
        finally:
            reg.imports.discard(uid())

    @api.post("/import")
    async def load(data: Import, request: Request):
        rows = parse_opml(data.xml)
        snapshot = catalog.list()
        cats = {c["title"].casefold(): c["id"] for c in snapshot["categories"]}
        seen = {f["url"] for f in snapshot["feeds"]}
        plan = []
        invalid = dupes = 0
        for cat, label, url in rows:
            if not url or len(label) > 180:
                invalid += 1
            elif url in seen:
                dupes += 1
            else:
                seen.add(url)
                plan.append((cat, label, url))
        sig = digest(json.dumps([uid(), data.xml, plan, sorted(cats)]))
        prior = reg.db.execute(
            "SELECT signature,processed FROM management_operations WHERE uid=? AND kind='import'",
            (uid(),),
        ).fetchone()
        if data.confirm is None:
            return {
                "confirm": sig,
                "new": len(plan),
                "invalid": invalid,
                "duplicates": dupes,
                "categories": len(
                    {x.casefold() for x, _, _ in plan if x and x.casefold() not in cats}
                ),
                "resuming": bool(prior and prior["signature"] == digest(data.xml)),
                "preview": [
                    {"title": label, "category": cat, "url": url}
                    for cat, label, url in plan
                ],
            }
        require(sig == data.confirm, "Preview is stale. Review the file again.", 409)
        with importing(), reg.audit(uid(), "import", uid()):
            reg.db.execute(
                "INSERT OR REPLACE INTO management_operations VALUES(?,'import',?,0)",
                (uid(), digest(data.xml)),
            )
            for n, (cat, label, url) in enumerate(plan):
                try:
                    await asyncio.sleep(0)
                    require(
                        context.get().authorized(request.state.session_hash),
                        "Session ended",
                        403,
                    )
                    key = cat.casefold()
                    if cat and key not in cats:
                        cats[key] = catalog.apply("new-category", 1, Change(title=cat))[
                            "created"
                        ]
                    catalog.add(
                        url,
                        cats[key] if cat else next(iter(cats.values())),
                        label.strip() or None,
                    )
                except HTTPException:
                    raise HTTPException(
                        409, f"{n} subscriptions confirmed. Preview again to resume."
                    ) from None
                reg.db.execute(
                    "UPDATE management_operations SET processed=? WHERE uid=? AND kind='import'",
                    (n + 1, uid()),
                )
            reg.db.execute(
                "DELETE FROM management_operations WHERE uid=? AND kind='import'",
                (uid(),),
            )
            return {"message": f"Imported {len(plan)} subscriptions."}

    @api.get("/profile")
    async def profile():
        user = call("me")
        return identity(user) | {
            "language": user["language"],
            "timezone": user["timezone"],
            "bytes": context.get().audio.cache.stats()["bytes"],
        }

    def directory():
        reg.check(uid(), None, True)
        return [identity(user) for user in call("users")]

    @api.get("/users")
    async def users():
        people = directory()
        devices = Counter(
            r[0]
            for r in reg.db.execute(
                "SELECT uid FROM sessions WHERE expires>?", (reg.clock(),)
            )
        )
        return [
            u
            | {
                "enabled": u["id"] in reg.allow,
                "devices": devices[u["id"]],
                "bytes": spaces[u["id"]].audio.cache.stats()["bytes"]
                if u["id"] in spaces
                else 0,
            }
            for u in people
        ]

    @api.get("/audit")
    async def audit():
        reg.check(uid(), None, True)
        return [
            dict(r)
            for r in reg.db.execute(
                "SELECT at,actor,operation,target,outcome FROM management_audit ORDER BY id DESC LIMIT 100"
            )
        ]

    def disconnect(i):
        reg.db.execute("DELETE FROM sessions WHERE uid=?", (i,))
        if i in spaces:
            w = spaces[i]
            w.until = 0
            w.holder = None
            service = w.audio.preparation
            for row in service.summary()["batches"]:
                if row["state"] == "running":
                    service.control(row["id"], "pause", None)

    @api.post("/account/{action}")
    async def account(action: str, data: AccountInput, request: Request):
        actor = uid()
        if getattr(reg, "site", False):
            require(
                action in {"profile", "access", "sessions"},
                "Manage credentials and roles in Miniflux",
                403,
            )
        if getattr(reg, "staged", False):
            require(
                (actor in (3, 4) and action == "profile")
                or (
                    actor == 3 and action in {"sessions", "access"} and data.target == 4
                ),
                "Outside review scope",
                403,
            )
        personal = action in {"profile", "password", "disconnect", "repair"}
        require(personal or action in {"create", "access", "role", "reset", "sessions"})
        target = actor if personal else data.target
        if action != "profile":
            require(data.current, "Confirm your current password.")
            reg.check(actor, data.current, not personal)
        if action in {"create", "password", "reset"}:
            require(len(data.password) >= 6, "Use at least six characters.")
        if not personal:
            people = directory()
            if action != "create":
                require(
                    target != actor and any(u["id"] == target for u in people),
                    "Choose another account.",
                    403,
                )
        with reg.audit(actor, action, target or 0) as record:
            if action == "profile":
                require(
                    data.language in {"en_US", "fr_FR", "de_DE", "zh_CN"}
                    and data.timezone
                    in {
                        "Australia/Sydney",
                        "Europe/London",
                        "UTC",
                        "America/New_York",
                        "Asia/Shanghai",
                    },
                    "Select a supported review setting.",
                )
                changes = {"timezone": data.timezone, "language": data.language}
                call(f"users/{actor}", "PUT", changes)
                saved = call("me")
                require(
                    all(saved[k] == v for k, v in changes.items()),
                    "Settings unconfirmed",
                    409,
                )
            elif action == "create":
                require(re.fullmatch(r"[\w.@-]+", data.username), "Invalid username.")
                person = identity(
                    call(
                        "users",
                        "POST",
                        {
                            "username": data.username,
                            "password": data.password,
                            "is_admin": data.admin,
                        },
                    )
                )
                require(person in directory(), "User creation uncertain", 409)
                record["target"] = person["id"]
                reg.admission(person["id"], data.enabled)
                return {"created": person["id"]}
            elif action == "access":
                reg.admission(target, data.enabled)
                if not data.enabled:
                    disconnect(target)
            elif action == "role":
                require(
                    data.admin
                    or any(u["is_admin"] and u["id"] != target for u in people),
                    "Keep an administrator.",
                )
                try:
                    call(f"users/{target}", "PUT", {"is_admin": data.admin})
                finally:
                    disconnect(target)
                require(
                    any(
                        u["id"] == target and u["is_admin"] == data.admin
                        for u in directory()
                    ),
                    "Role unconfirmed",
                    409,
                )
            elif action == "sessions":
                disconnect(target)
            elif action in ("password", "reset"):
                try:
                    call(f"users/{target}", "PUT", {"password": data.password})
                finally:
                    disconnect(target)
                if personal:
                    person = identity(
                        reg.call("me", auth=(reg.row(actor)["username"], data.password))
                    )
                    require(person["id"] == target, "Check new credentials", 409)
            elif action == "disconnect":
                disconnect(actor)
                reg.revoke(actor)
            elif action == "repair":
                key = reg.provision(actor, (reg.row(actor)["username"], data.current))
                reg.verify(actor, key[1])
                if key[1] != reg.secret(reg.row(actor)):
                    reg.revoke(actor)
                    return {"logout": True}
            return {
                "message": "Confirmed",
                "logout": action in {"password", "disconnect"},
            }

    return api
