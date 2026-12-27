"""Run only after mocked acceptance. Four elapsed hours with a temporary Reader."""

import asyncio
import hashlib
import os
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import UTC, datetime
from pathlib import Path

import uvicorn
from argon2 import PasswordHasher

from app.scheduling import Schedule
from preparation_endurance import local_only, report
from sample_acceptance import ROOT
from sample_preparation import configure


def resources():
    stats = {"cpu_s": round(time.process_time(), 2)}
    if sys.platform == "win32":
        import ctypes

        # PROCESS_MEMORY_COUNTERS: cb, fault count, peak working set, working set.
        counters = (ctypes.c_size_t * 10)()
        if ctypes.windll.psapi.GetProcessMemoryInfo(
            ctypes.c_void_p(-1),
            ctypes.byref(counters),
            ctypes.sizeof(counters),
        ):
            stats["reader_mb"] = round(counters[2] * 1e-6, 2)
    if shutil.which("nvidia-smi"):
        try:
            stats["gpu_mib_percent"] = subprocess.check_output(
                [
                    "nvidia-smi",
                    "--query-gpu=memory.used,utilization.gpu",
                    "--format=csv,noheader,nounits",
                ],
                text=True,
                timeout=4,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            ).strip()
        except (OSError, subprocess.SubprocessError):
            stats["gpu_mib_percent"] = None
    return stats


async def run(folder):
    password = secrets.token_urlsafe()
    os.environ.update(
        READER_PASSWORD_HASH=PasswordHasher().hash(password), READER_SAMPLE_3F="true"
    )
    main, fixture = configure(folder)
    source = fixture.initial[:6]
    fixture.initial = []

    def add():
        i = len(fixture.initial)
        _, title, body = fixture.stories[i % 6]
        fixture.initial.append(
            dict(
                source[i % 6],
                title=f"{title}. Edition {i + 1}",
                content=body,
                id=i + 1,
                status="unread",
                starred=False,
                published_at=datetime.now(UTC).isoformat(),
                url=None,
            )
        )

    for _ in range(5):
        add()
    begin = time.monotonic()
    epoch = int(time.time() * 1000)
    hashes = {}
    faults = []
    for half in (1, 2):
        main.sessions.clear()
        server = uvicorn.Server(
            uvicorn.Config(
                main.app,
                host="127.0.0.1",
                port=8088,
                access_log=False,
                log_level="warning",
            )
        )
        task = asyncio.create_task(server.serve())
        while not server.started:
            if task.done():
                raise RuntimeError("Review server unavailable")
            await asyncio.sleep(0.1)
        audio = main.app.state.audio
        prep = audio.preparation
        if half == 1:
            prep.schedule(
                Schedule(
                    enabled=True, persistent=True, mode="bilingual", cycle=5, minutes=5
                ),
                None,
                time.time(),
            )
            prep.due = time.time()
        else:
            assert prep.permitted(prep.owner)
            real = audio.zh.render

            async def interrupted(q, real=real):
                if not faults:
                    faults.append(time.monotonic())
                    raise ConnectionError("Injected disconnect before submission")
                result = await real(q)
                if len(faults) == 1:
                    faults.append(time.monotonic())
                    report(recovery_s=faults[1] - faults[0])
                return result

            audio.zh.render = interrupted
        stop = folder / f"stop-{half}"
        browser = None
        beat = 0
        previous = None
        try:
            while time.monotonic() - begin < 7200 * half:
                assert not task.done() and not prep.timer.done()
                if (
                    prep.due - time.time() < 8
                    and not prep.cycling
                    and not prep.tasks
                    and len(fixture.initial) < 52
                    and previous != prep.due
                ):
                    previous = prep.due
                    if (
                        len(fixture.initial) > 5
                        or prep.db.execute("SELECT count(*) FROM cycles").fetchone()[0]
                    ):
                        add()
                assert time.time() - prep.due < 240
                for row in prep.db.execute("SELECT state,created FROM batches"):
                    assert row["state"] == "done" or (
                        row["state"] == "running" and time.time() - row["created"] < 240
                    )
                if (
                    browser is None
                    and audio.cache.stats()["count"] >= 10
                    and not prep.tasks
                ):
                    browser = await asyncio.create_subprocess_exec(
                        "node",
                        str(ROOT / "frontend/e2e/acceptance.cjs"),
                        str(stop),
                        str(half),
                        str(epoch),
                        stdin=asyncio.subprocess.PIPE,
                        env={
                            k: v
                            for k, v in os.environ.items()
                            if not k.startswith(("READER", "MINIFLUX"))
                        },
                    )
                    browser.stdin.write(password.encode())
                    await browser.stdin.drain()
                    browser.stdin.close()
                if browser:
                    assert browser.returncode is None, "Browser ended early"
                if time.monotonic() - beat >= 60:
                    beat = time.monotonic()
                    report(
                        elapsed=round(beat - begin, 2),
                        articles=len(fixture.initial),
                        cache=audio.cache.stats(),
                        cycles=prep.db.execute(
                            "SELECT count(*) FROM cycles"
                        ).fetchone()[0],
                        **await asyncio.to_thread(resources),
                    )
                await asyncio.sleep(1)
            assert browser
            stop.touch()
            assert await asyncio.wait_for(browser.wait(), 25) == 0
            assert not fixture.state and not prep.tasks
            audio.remember([main.mf.project(x) for x in fixture.initial])
            prep.translations.remember(list(audio.items.values()))
            states = await prep.readiness(list(audio.items))
            assert len(states) == len(fixture.initial)
            assert all(r["en"] and r["zh"] and r["text"] for r in states)
            files = {
                p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                for p in audio.cache.folder.glob("*.wav")
            }
            assert files.items() >= hashes.items() and len(files) == 2 * len(states)
            hashes = files
            cycles = prep.db.execute("SELECT count(*) FROM cycles").fetchone()[0]
            assert not prep.db.execute(
                "SELECT count(*) FROM stages WHERE state NOT IN ('ready','cached')"
            ).fetchone()[0]
            report(
                half=half,
                cycles=cycles,
                articles=len(states),
                files=len(files),
                metrics=audio.worker.metrics(),
            )
        finally:
            stop.touch()
            server.should_exit = True
            await task
    assert len(faults) == 2 and cycles >= 47
    report(finished=True, seconds=time.monotonic() - begin)


if __name__ == "__main__":
    if sys.argv[1:] != ["--four-hours"] or not __debug__:
        raise SystemExit("Run with --four-hours and assertions enabled")
    sys.addaudithook(local_only)
    with tempfile.TemporaryDirectory(dir=ROOT / ".tools") as temp:
        asyncio.run(run(Path(temp)))
