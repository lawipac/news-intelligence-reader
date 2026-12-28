"""Stateful in-process REST double for the management review. No network."""

import json
from datetime import UTC, datetime
from secrets import compare_digest

import httpx
from argon2 import PasswordHasher
from argon2.exceptions import VerificationError

from . import mock_miniflux as mock
from .review_fixtures import PASSWORD, Fixture

hasher = PasswordHasher()


class ManagementFixture(Fixture):
    def __init__(self, folder, scale=False):
        super().__init__(folder)
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS people(id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT UNIQUE COLLATE NOCASE,is_admin INTEGER, language TEXT DEFAULT 'en_US',timezone TEXT DEFAULT 'Australia/Sydney',hash TEXT);
        CREATE TABLE IF NOT EXISTS categories(id INTEGER PRIMARY KEY AUTOINCREMENT,user_id INTEGER,title TEXT COLLATE NOCASE,hide_globally INTEGER DEFAULT 0,UNIQUE(user_id,title));
        CREATE TABLE IF NOT EXISTS feeds(id INTEGER PRIMARY KEY AUTOINCREMENT,user_id INTEGER,category_id INTEGER,title TEXT,feed_url TEXT, disabled INTEGER DEFAULT 0,hide_globally INTEGER DEFAULT 0,parsing_error_count INTEGER DEFAULT 0,checked_at TEXT, UNIQUE(user_id,feed_url));
        CREATE TABLE IF NOT EXISTS articles(uid INTEGER,id INTEGER,feed INTEGER,story INTEGER,PRIMARY KEY(uid,id));
        CREATE INDEX IF NOT EXISTS article_feed ON articles(feed);
        """)
        if not self.db.execute("select 1 from people").fetchone():
            self.db.execute("BEGIN")
            for uid in range(1, 21 if scale else 12):
                name = self.people.get(uid, {}).get("username", f"review{uid}")
                self.db.execute(
                    "insert into people(username,is_admin) values(?,?)",
                    (name, uid == 1),
                )
                self.seed(uid, scale)
            self.db.commit()
        self.reload()

    def reload(self):
        self.people = {
            r["id"]: dict(r) | {"is_admin": bool(r["is_admin"])}
            for r in self.db.execute(
                "select id,username,is_admin,language,timezone from people"
            )
        }

    def credentials(self, pair):
        name, _, password = pair.partition(":")
        row = self.db.execute(
            "select id,hash from people where username=?", (name,)
        ).fetchone()
        if row:
            try:
                if (
                    hasher.verify(row["hash"], password)
                    if row["hash"]
                    else compare_digest(password.encode(), PASSWORD.encode())
                ):
                    return row["id"]
            except VerificationError:
                pass
        return None

    def seed(self, uid, scale):
        cats = []
        for i in range(10 if scale else len(mock.categories)):
            title = (
                mock.categories[i]["title"]
                if i < len(mock.categories)
                else f"Section {i + 1}"
            )
            cats.append(
                self.db.execute(
                    "insert into categories(user_id,title) values(?,?)", (uid, title)
                ).lastrowid
            )
        for i in range(100 if scale else 14):
            title = mock.initial[i % 7]["feed"]["title"] + (
                f" · {i + 1}" if i >= 7 else ""
            )
            fid = self.db.execute(
                "insert into feeds(user_id,category_id,title,feed_url,disabled,parsing_error_count,checked_at) values(?,?,?,?,?,?,?)",
                (
                    uid,
                    cats[i % len(cats)],
                    title,
                    f"https://news{i + 1}.example.invalid/feed",
                    i == 13,
                    3 if i == 12 else 0,
                    datetime.now(UTC).isoformat(),
                ),
            ).lastrowid
            self.add_rows(uid, fid, 25 if scale else 4)

    def add_rows(self, uid, fid, count):
        self.db.executemany(
            "insert into articles values(?,?,?,?)",
            [
                (uid, fid * 100 + j, fid, ((fid - 1) * 4 + j) % len(mock.initial))
                for j in range(count)
            ],
        )

    def catalog(self, uid):
        cats = {
            r["id"]: dict(r) | {"hide_globally": bool(r["hide_globally"])}
            for r in self.db.execute("select * from categories where user_id=?", (uid,))
        }
        feeds = {
            r["id"]: dict(r)
            | {
                "disabled": bool(r["disabled"]),
                "hide_globally": bool(r["hide_globally"]),
                "category": cats[r["category_id"]],
                "parsing_error_message": "Synthetic parser error"
                if r["parsing_error_count"]
                else "",
            }
            for r in self.db.execute("select * from feeds where user_id=?", (uid,))
        }
        return cats, feeds

    def rows(self, uid, feed=None, entry=None):
        _, feeds = self.catalog(uid)
        sql = "select a.*,s.status,s.starred from articles a left join states s on s.uid=a.uid and s.id=a.id where a.uid=?"
        args = [uid]
        if feed:
            sql += " and a.feed=?"
            args.append(feed)
        if entry:
            sql += " and a.id=?"
            args.append(entry)
        out = []
        for r in self.db.execute(sql, args):
            f = feeds.get(r["feed"])
            if not f:
                continue
            story = mock.initial[r["story"]]
            out.append(
                story
                | {
                    "user_id": uid,
                    "id": r["id"],
                    "url": None,
                    "feed": f,
                    "feed_id": f["id"],
                    "status": r["status"] or story["status"],
                    "starred": bool(r["starred"])
                    if r["starred"] is not None
                    else story["starred"],
                }
            )
        return out

    def dispatch(self, r, uid):
        import sqlite3

        try:
            return self.handle_owned(r, uid)
        except sqlite3.IntegrityError:
            return httpx.Response(400)

    def handle_owned(self, r, uid):
        path = r.url.path[4:].split("/")
        kind = path[0]
        idx = int(path[1]) if len(path) > 1 and path[1].isdigit() else None
        method = r.method
        body = json.loads(r.content) if r.content else {}

        def ok(data, status=200):
            return httpx.Response(status, json=data)

        if kind == "users":
            if method not in ("POST", "PUT"):
                return httpx.Response(405)
            if not self.people[uid]["is_admin"] and (idx != uid or "is_admin" in body):
                return httpx.Response(403)
            if method == "POST":
                idx = self.db.execute(
                    "insert into people(username,is_admin,hash) values(?,?,?)",
                    (
                        body["username"],
                        body.get("is_admin", False),
                        hasher.hash(body["password"]),
                    ),
                ).lastrowid
                self.db.execute(
                    "insert into categories(user_id,title) values(?,?)",
                    (idx, "General"),
                )
            elif idx in self.people:
                for field in ("language", "timezone", "is_admin", "password"):
                    if field in body:
                        col = "hash" if field == "password" else field
                        self.db.execute(
                            f"update people set {col}=? where id=?",
                            (
                                hasher.hash(body[field])
                                if col == "hash"
                                else body[field],
                                idx,
                            ),
                        )
            else:
                return httpx.Response(404)
            self.reload()
            return ok(self.people[idx], 201)
        if kind == "discover":
            url = body["url"].rstrip("/")
            if url.endswith("/empty"):
                return httpx.Response(404)
            return ok(
                [
                    {"url": url + "/feed", "title": "Latest news", "type": "rss"},
                    {
                        "url": url + "/technology.xml",
                        "title": "Technology",
                        "type": "atom",
                    },
                ]
            )
        cats, feeds = self.catalog(uid)
        if kind == "feeds" and path[-1] == "counters":
            unread = dict.fromkeys(feeds, 0)
            for row in self.rows(uid):
                if row["status"] == "unread":
                    unread[row["feed_id"]] += 1
            return ok({"unreads": unread})
        if path[-1] == "entries" or kind == "entries":
            rows = self.rows(
                uid,
                idx if kind == "feeds" else None,
                idx if kind == "entries" else None,
            )
            return mock.fixture(r, rows)
        if kind not in ("feeds", "categories"):
            return httpx.Response(404)
        table = feeds if kind == "feeds" else cats
        if idx and idx not in table:
            return httpx.Response(404)
        if kind == "categories" and path[-1] == "feeds":
            return ok([f for f in feeds.values() if f["category_id"] == idx])
        if path[-1] == "refresh" and method == "PUT":
            if idx:
                self.db.execute(
                    "update feeds set checked_at=?,parsing_error_count=0 where user_id=? and id=?",
                    (datetime.now(UTC).isoformat(), uid, idx),
                )
            return httpx.Response(204)
        if method == "GET":
            return ok(table[idx] if idx else list(table.values()))
        if method == "DELETE" and idx:
            if kind == "categories" and any(
                f["category_id"] == idx for f in feeds.values()
            ):
                return httpx.Response(409)
            if kind == "feeds":
                self.db.execute(
                    "delete from articles where uid=? and feed=?", (uid, idx)
                )
            self.db.execute(f"delete from {kind} where user_id=? and id=?", (uid, idx))
            return httpx.Response(204)
        if "category_id" in body and body["category_id"] not in cats:
            return httpx.Response(400)
        if method == "POST":
            if kind == "feeds":
                fid = self.db.execute(
                    "insert into feeds(user_id,category_id,title,feed_url) values(?,?,?,?)",
                    (
                        uid,
                        body["category_id"],
                        body["feed_url"].split("/")[2],
                        body["feed_url"],
                    ),
                ).lastrowid
                self.add_rows(uid, fid, 3)
                return ok({"feed_id": fid}, 201)
            idx = self.db.execute(
                "insert into categories(user_id,title,hide_globally) values(?,?,?)",
                (uid, body["title"], body.get("hide_globally", False)),
            ).lastrowid
        elif method == "PUT" and idx:
            allowed = {"title", "hide_globally"} | (
                {"category_id", "disabled", "feed_url"} if kind == "feeds" else set()
            )
            if not body or set(body) - allowed:
                return httpx.Response(400)
            fields = ",".join(f"{key}=?" for key in body)
            self.db.execute(
                f"update {kind} set {fields} where user_id=? and id=?",
                (*body.values(), uid, idx),
            )
        else:
            return httpx.Response(405)
        return ok(self.catalog(uid)[kind == "feeds"][idx], 201)
