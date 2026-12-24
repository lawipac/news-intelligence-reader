"""Single non-preemptive local synthesizer. Cache reads bypass admission."""

import asyncio
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from math import ceil


class Dispatcher:
    def __init__(self):
        self.busy = False
        self.waiting = []
        self.changed = asyncio.Event()
        self.samples = defaultdict(lambda: deque(maxlen=512))

    @asynccontextmanager
    async def slot(self, job):
        self.waiting.append(job)
        try:
            while (
                self.busy or min(self.waiting, key=lambda j: j["priority"]) is not job
            ):
                self.changed.clear()
                await self.changed.wait()
        finally:
            self.waiting.remove(job)
            self.changed.set()
        self.busy = True
        try:
            yield
        finally:
            self.busy = False
            self.changed.set()

    def record(self, name, start):
        ms = round((time.perf_counter() - start) * 1000, 2)
        self.samples[name].append(ms)
        return ms

    def metrics(self):
        return {
            name: {
                "count": len(v),
                "median": v[(len(v) - 1) // 2],
                "p95": v[ceil(len(v) * 0.95) - 1],
            }
            for name, values in self.samples.items()
            if (v := sorted(values))
        }
