"""Private per-account stores sharing only a fair inference lane."""

import asyncio
import time
from contextlib import asynccontextmanager
from pathlib import Path

import httpx
from fastapi import HTTPException

from . import audio, history, translation
from .dispatch import Dispatcher
from .review_fixtures import Library, mock_voice
from .review_translations import repair_placeholders


class Lane:
    def __init__(self):
        self.waiting = []
        self.last = {}
        self.turn = 0
        self.changed = asyncio.Event()
        self.busy = False

    def next(self):
        now = time.monotonic()
        return min(
            self.waiting,
            key=lambda w: (
                max(0, w[1]["priority"] - int((now - w[2]) / 15)),
                self.last.get(w[0], 0),
                w[2],
            ),
        )


class AccountWorker(Dispatcher):
    def __init__(self, lane, uid):
        super().__init__()
        self.lane = lane
        self.uid = uid
        self.changed = lane.changed

    @asynccontextmanager
    async def slot(self, job):
        lane = self.lane
        ticket = (self.uid, job, time.monotonic())
        lane.waiting.append(ticket)
        try:
            while lane.busy or lane.next() is not ticket:
                self.changed.clear()
                await self.changed.wait()
        finally:
            lane.waiting.remove(ticket)
            self.changed.set()
        lane.turn += 1
        lane.last[self.uid] = lane.turn
        lane.busy = True
        try:
            yield
        finally:
            lane.busy = False
            self.changed.set()


class Workspace:
    def __init__(self, root: Path, accounts, fixture, row, lane):
        uid = row["uid"]
        self.uid = uid
        self.accounts = accounts
        self.folder = root / "accounts" / row["workspace"]
        self.lock = asyncio.Lock()
        self.writer = None
        live = fixture is None
        if live:
            from .live_accounts import live_writer

            self.writer = live_writer(
                accounts, row, getattr(accounts, "test_transport", None)
            )
            self.source = self.writer.reader
            transport = getattr(accounts, "media_transport", None)
            if uid == 3 and not getattr(accounts, "staged", False):
                self.folder = root.parent
        else:
            self.source = Library(accounts, fixture, uid)
            transport = httpx.MockTransport(mock_voice)
        legacy = live and uid == 3 and not getattr(accounts, "staged", False)
        a = self.audio = audio.Audio(transport, dev=legacy, folder=self.folder)
        a.zh.synthetic = not live
        a.worker = AccountWorker(lane, uid)
        a.preparation.batch_limit = 1
        a.preparation.schedule_uid = uid
        self.translation = translation.Translations(
            legacy, a.worker, transport, folder=self.folder
        )
        if not live:
            repair_placeholders(self.translation.db)
        self.translation.synthetic = not live
        self.translation.max_bytes = 10**9
        a.preparation.bind(
            self.source,
            self.authorized,
            translations=self.translation,
            unattended=self.enabled,
            read=self.background if live else None,
        )
        self.holder = None
        self.until = 0

    async def background(self, action):
        try:
            async with asyncio.timeout(20):
                return await action()
        except (httpx.HTTPError, TimeoutError) as exc:
            raise HTTPException(503, "Feed unavailable") from exc

    def enabled(self):
        if self.writer:
            return (
                self.accounts.allow is None or self.uid in self.accounts.allow
            ) and self.source.current()
        try:
            return bool(self.accounts.refresh(self.uid)["ciphertext"])
        except HTTPException:
            return False

    def authorized(self, key):
        return (
            bool(
                self.accounts.db.execute(
                    "SELECT 1 FROM sessions WHERE hash=? AND uid=? AND expires>?",
                    (key, self.uid, self.accounts.clock()),
                ).fetchone()
            )
            and self.enabled()
        )

    async def close(self):
        await self.audio.close()
        await self.translation.close()
        if self.writer:
            await self.writer.drain()
            await self.source.close()

    def remember(self, items):
        history.attach(items, self.writer.policy.scope if self.writer else self.folder)
        self.audio.remember(items)
        self.translation.remember(items)

    async def change(self, i, field=None, data=None, *, key=None, category=None):
        if self.writer:

            def authorize():
                if not self.authorized(key):
                    raise HTTPException(401, "Sign in required")

            return await self.writer.run(
                i,
                authorize,
                field,
                getattr(data, field) if field else None,
                data.expected if data else None,
                category,
            )

        async with self.lock:
            item = await self.source.entry(i)
            if field:
                desired = getattr(data, field)
                if getattr(item, field) != desired:
                    if data.expected and getattr(item, field) != getattr(
                        data.expected, field
                    ):
                        raise HTTPException(409, "Reload the article")
                    self.source.save(item, field, desired)
                    item = await self.source.entry(i)
                    if getattr(item, field) != desired:
                        raise HTTPException(409, "Change unconfirmed")
                    history.record(
                        i,
                        desired
                        if field == "status"
                        else ("star" if desired else "unstar"),
                        self.folder,
                    )
            self.remember([item])
            return {
                "entry": item,
                "counts": await self.source.counts(),
                "warning": None,
            }
