import asyncio
import sqlite3
from typing import Literal

import httpx
from fastapi import HTTPException
from pydantic import BaseModel, StrictBool

from . import history
from . import miniflux as mf
from . import mock_miniflux as mock


class Expected(BaseModel, extra="forbid"):
    status: Literal["read", "unread"]
    starred: StrictBool


class Change(BaseModel, extra="forbid"):
    expected: Expected | None = None


class Status(Change):
    status: Literal["read", "unread"]


class Star(Change):
    starred: StrictBool


LOCK_SECONDS = 2
STEP_SECONDS = 5
TOTAL_SECONDS = 15
locks = {row["id"]: asyncio.Lock() for row in mock.initial}


async def current(entry_id):
    async with asyncio.timeout(STEP_SECONDS):
        row = await asyncio.to_thread(mf.fetch, f"entries/{entry_id}")
        return mf.project(row)


async def synchronize(entry_id, field=None, desired=None):
    lock = locks.get(entry_id)
    if lock is None:
        raise HTTPException(404, "Article unavailable")
    try:
        await asyncio.wait_for(lock.acquire(), LOCK_SECONDS)
    except TimeoutError:
        raise HTTPException(409, "Article busy. Check its state again.") from None
    try:
        item = await current(entry_id)
        warning = None
        if field and getattr(item, field) != desired:
            try:
                async with asyncio.timeout(STEP_SECONDS):
                    await mock.change(entry_id, field, desired)
            except (TimeoutError, httpx.TransportError):
                # A lost acknowledgement may follow a successful toggle.
                pass
            item = await current(entry_id)
            if getattr(item, field) != desired:
                raise HTTPException(
                    409, "Change could not be confirmed. Check article state."
                )
            action = desired if field == "status" else ("star" if desired else "unstar")
            try:
                await asyncio.to_thread(history.record, entry_id, action)
            except (sqlite3.Error, OSError):
                warning = "Change confirmed. Activity history could not be saved."
        try:
            await asyncio.to_thread(history.attach, [item])
        except (sqlite3.Error, OSError, ValueError):
            warning = warning or "Activity history unavailable."
        return {"entry": item, "counts": mock.counts(), "warning": warning}
    finally:
        lock.release()


async def run(entry_id, field=None, desired=None):
    try:
        async with asyncio.timeout(TOTAL_SECONDS):
            return await synchronize(entry_id, field, desired)
    except (TimeoutError, httpx.HTTPError, ValueError, KeyError, TypeError):
        raise HTTPException(504, "State uncertain. Check article state.") from None
