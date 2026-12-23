"""Single-entry, explicit state updates. No redirects, toggle endpoints or retries."""

import asyncio
import sqlite3
import time
from datetime import UTC, datetime
from weakref import WeakValueDictionary

import httpx
from fastapi import HTTPException

from . import history
from .live_miniflux import IdentityError, retry_delay
from .write_policy import journal
from .write_verification import Verification


class Writer:
    def __init__(self, reader, policy):
        self.reader = reader
        self.policy = policy
        self.locks = WeakValueDictionary()
        self.uncertain = set()
        self.identity_until = 0
        self.identity_lock = asyncio.Lock()
        self.saves = {}
        self.history_failed = set()
        self.test = Verification(policy) if policy.mode == "verification" else None

    async def identify(self, force=True):
        async with self.identity_lock:
            if not force and not self.test and time.monotonic() < self.identity_until:
                return
            self.identity_until = 0
            return await self._identify()

    async def _identify(self):
        result = await self.reader.identify()
        if self.reader.account_id != self.policy.account:
            raise IdentityError("Miniflux account mismatch")
        self.identity_until = time.monotonic() + 60
        return result

    async def _send(self, entry_id, field, value, authorize):
        reader = self.reader
        async with reader.slots:
            if time.monotonic() < reader.cooldown:
                raise HTTPException(429, "Feed busy. Check state later.")
            authorize()
            async with reader.client.stream(
                "PUT",
                reader.endpoint.origin + "/v1/entries",
                json={"entry_ids": [entry_id], field: value},
            ) as response:
                if response.status_code == 429 or (
                    response.status_code == 503 and "retry-after" in response.headers
                ):
                    reader.cooldown = time.monotonic() + retry_delay(
                        response.headers.get("retry-after", "")
                    )
                response.raise_for_status()

    async def run(
        self, entry_id, authorize, field=None, value=None, expected=None, category=None
    ):
        self.policy.require(entry_id)
        if field is not None and not (
            (field == "status" and value in ("read", "unread"))
            or (field == "starred" and type(value) is bool)
        ):
            raise HTTPException(422, "Invalid state")
        lock = self.locks.setdefault(entry_id, asyncio.Lock())
        deadline = asyncio.get_running_loop().time() + 14
        try:
            await asyncio.wait_for(lock.acquire(), 2)
        except TimeoutError:
            raise HTTPException(409, "Article busy. Check state again.") from None
        try:
            await self.identify(force=False)
            authorize()
            item = await self.reader.entry(entry_id)
            outcome = "Reconciled"
            if field:
                if self.test and self.test.step >= 4:
                    raise HTTPException(409, "Verification completed")
                if entry_id in self.uncertain:
                    raise HTTPException(409, "Check article state first")
                if expected is None:
                    raise HTTPException(422, "Expected state required")
                if getattr(item, field) == value:
                    outcome = "Already synchronized"
                elif (item.status, item.starred) != (expected.status, expected.starred):
                    raise HTTPException(
                        409, "Article changed elsewhere. Check state first."
                    )
                else:
                    item = await self.mutate(item, field, value, authorize)
                    outcome = "Confirmed"
            elif self.test and self.test.pending:
                self.test.confirm(item)
            self.uncertain.discard(entry_id)
            if not self.test and outcome == "Confirmed":
                action = value if field == "status" else ("star" if value else "unstar")
                stamp = datetime.now(UTC)
                item.activity[action] = stamp
                self.queue_history(item.id, action, stamp)
                return {
                    "entry": item,
                    "outcome": outcome,
                    "background": True,
                    "refreshCounts": field == "status"
                    or item.status == "unread"
                    or self.reader.counters.dirty,
                    "warning": None,
                }
            return await self.result(item, outcome, field, value, category, deadline)
        finally:
            lock.release()

    async def mutate(self, item, field, value, authorize):
        if self.test:
            try:
                self.test.prepare(item, field, value)
            except (OSError, ValueError):
                raise HTTPException(409, "Check verification recovery record") from None
        elif journal().exists():
            raise HTTPException(409, "Unfinished verification")
        self.uncertain.add(item.id)
        counters = self.reader.counters
        updated = None
        try:
            try:
                async with asyncio.timeout(5):
                    await self._send(item.id, field, value, authorize)
            except (TimeoutError, httpx.TransportError):
                pass
            updated = await self.reader.entry(item.id)
            if getattr(updated, field) != value:
                raise HTTPException(409, "Change unconfirmed. Check state first.")
        finally:
            if updated is None or getattr(updated, field) != value:
                counters.invalidate()
        counters.changed(item, updated)
        if self.test:
            self.test.confirm(updated)
        return updated

    def queue_history(self, entry_id, action, stamp):
        previous = self.saves.get(entry_id)

        async def save():
            if previous:
                await previous
            try:
                await asyncio.to_thread(
                    history.record, entry_id, action, self.policy.scope, stamp
                )
            except (OSError, ValueError, sqlite3.Error):
                self.history_failed.add(entry_id)
            else:
                self.history_failed.discard(entry_id)
            finally:
                if self.saves.get(entry_id) is asyncio.current_task():
                    self.saves.pop(entry_id, None)

        self.saves[entry_id] = asyncio.create_task(save())

    async def drain(self):
        if self.saves:
            await asyncio.gather(*list(self.saves.values()))

    async def saved(self, entry_id):
        task = self.saves.get(entry_id)
        if task:
            await asyncio.shield(task)
        return entry_id not in self.history_failed

    async def result(self, item, outcome, field, value, category, deadline):
        warnings = []
        scope = self.policy.scope
        try:
            if outcome == "Confirmed":
                action = value if field == "status" else ("star" if value else "unstar")
                await asyncio.to_thread(history.record, item.id, action, scope)
            await asyncio.to_thread(history.attach, [item], scope)
        except (OSError, ValueError, sqlite3.Error):
            item.historyAvailable = False
            warnings.append("Activity history unavailable.")
        counts = None
        try:
            async with asyncio.timeout_at(
                min(deadline, asyncio.get_running_loop().time() + 3)
            ):
                counts = await self.reader.counts(category, True)
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code in (401, 403):
                raise
        except (
            TimeoutError,
            httpx.HTTPError,
            ValueError,
            TypeError,
            KeyError,
            AttributeError,
            IndexError,
        ):
            pass
        if counts is not None and any(n is None for n in counts["categories"].values()):
            warnings.append("Some unread counts are unavailable.")
        if counts is None:
            warnings.append("Unread counts unavailable. Refresh to retry.")
        return {
            "entry": item,
            "counts": counts,
            "warning": " ".join(warnings) or None,
            "outcome": outcome,
        }
