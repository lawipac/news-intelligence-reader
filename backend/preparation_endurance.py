"""Run after mocks. Two real hours, real loopback providers, disposable data.
No browser sessions are created for scheduled processing. Output aggregates only."""

import asyncio
import json
import os
import sys
import tempfile
import time
from datetime import UTC, datetime
from pathlib import Path
from statistics import median

from argon2 import PasswordHasher

from app.preparation import Selection
from app.scheduling import Schedule
from sample_preparation import configure


def local_only(event, args):
    if event == "socket.connect" and args[1][0] != "127.0.0.1":
        raise RuntimeError("Loopback only")


def report(**values):
    print(json.dumps(values), flush=True)


async def finish(service, b):
    async with asyncio.timeout(600):
        if b in service.tasks:
            await service.tasks[b]
    row = service.get(b)
    assert row["state"] == "done", dict(row)
    details = service.details(b)
    errors = [
        (d["article"], d["asset"], d["error"])
        for d in details
        if d["state"] not in ("ready", "cached")
    ]
    assert not errors, errors
    return len(details)


async def verify(folder, bench):
    os.environ["READER_PASSWORD_HASH"] = PasswordHasher().hash(os.urandom(32))
    main, fixture = configure(folder)
    entries = fixture.initial[:6]
    fixture.initial = []

    def add(index):
        row = entries[index % 6].copy()
        _, title, text = fixture.stories[index % 6]
        row.update(
            id=index + 1,
            title=f"{title}. Edition {index + 1}",
            content=text,
            status="unread",
            starred=False,
            url=None,
            published_at=datetime.now(UTC).isoformat(),
        )
        fixture.initial.append(row)

    if bench:
        for i in range(30):
            add(i)
        async with main.lifespan(main.app):
            a = main.app.state.audio
            s = a.preparation
            page = await main.source.entries("unread", None, 100, 0)
            a.remember(page.items)
            s.translations.remember(page.items)
            s.schedule(
                Schedule(enabled=True, persistent=True, mode="bilingual"),
                None,
                time.time(),
            )
            for j, size in enumerate((1, 5, 10)):
                ids = list(range(1 + 10 * j, 11 + 10 * j))
                t = time.monotonic()
                b = s.create(
                    Selection(ids=ids, mode="bilingual", grouping=size), s.service_key
                )
                await finish(s, b)
                elapsed = time.monotonic() - t
                hits = []
                for _ in range(12):
                    t = time.perf_counter()
                    ready = await s.readiness(ids)
                    assert all(r["en"] and r["text"] and r["zh"] for r in ready)
                    hits.append(time.perf_counter() - t)
                report(
                    group=size,
                    seconds=round(elapsed, 2),
                    cached_ms=round(median(hits) * 1000, 2),
                    metrics=a.worker.metrics(),
                )
        return
    start = time.monotonic()
    for half in range(2):
        async with main.lifespan(main.app):
            a = main.app.state.audio
            s = a.preparation
            if half == 0:
                s.schedule(
                    Schedule(
                        enabled=True,
                        persistent=True,
                        mode="bilingual",
                        cycle=5,
                        minutes=5,
                    ),
                    None,
                    time.time(),
                )
                s.due = time.time()
            else:
                assert s.permitted(s.owner)
            last = 0
            while time.monotonic() - start < 3600 * (half + 1):
                if (
                    s.due - time.time() < 8
                    and len(fixture.initial) < 24
                    and not s.cycling
                    and not s.tasks
                ):
                    add(len(fixture.initial))
                    while s.due - time.time() < 8 and not s.cycling:
                        await asyncio.sleep(0.2)
                        assert time.time() - s.due < 15
                await asyncio.sleep(1)
                assert not s.timer.done() and not main.sessions
                for b in s.summary()["batches"]:
                    if b["state"] == "running":
                        assert time.time() - b["created"] < 240
                    else:
                        assert b["state"] == "done" and not b["failed"], b
                if time.monotonic() - last >= 60:
                    last = time.monotonic()
                    report(
                        elapsed=round(last - start),
                        articles=len(fixture.initial),
                        batches=len(s.summary()["batches"]),
                        cache=a.cache.stats(),
                    )
            for b in list(s.tasks):
                await finish(s, b)
            assert all(
                r["state"] == "done" and not r["failed"] for r in s.summary()["batches"]
            )
            if half:
                a.remember([main.mf.project(r) for r in fixture.initial])
                s.translations.remember(list(a.items.values()))
                states = await s.readiness(list(a.items))
                assert len(states) >= 22 and all(
                    r["en"] and r["text"] and r["zh"] for r in states
                )
                assert not fixture.state
                report(
                    finished=True,
                    seconds=time.monotonic() - start,
                    articles=len(states),
                    cycles=s.db.execute("SELECT count(*) FROM cycles").fetchone()[0],
                    cache=a.cache.stats(),
                    metrics=a.worker.metrics(),
                )


if __name__ == "__main__":
    if sys.argv[1:] not in (["--benchmark"], ["--two-hours"]):
        raise SystemExit("Choose --benchmark or --two-hours")
    sys.addaudithook(local_only)
    with tempfile.TemporaryDirectory(
        dir=Path(__file__).resolve().parents[1] / ".tools"
    ) as folder:
        asyncio.run(verify(folder, sys.argv[1] == "--benchmark"))
