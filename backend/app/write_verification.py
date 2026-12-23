"""Four explicit changes. Persist intent before dispatch. Never replay after restart."""

import asyncio
import json
import os

from fastapi import HTTPException

from .entry_service import Expected
from .write_policy import journal

STEPS = (
    ("status", "read"),
    ("status", "unread"),
    ("starred", True),
    ("starred", False),
)
BASELINE = ("unread", False)
BEFORE = (BASELINE, ("read", False), BASELINE, ("unread", True))


class Verification:
    def __init__(self, policy):
        self.policy = policy
        self.step = 0
        self.pending = False

    def prepare(self, item, field, value):
        if (
            self.pending
            or self.step >= len(STEPS)
            or STEPS[self.step] != (field, value)
            or (item.status, item.starred) != BEFORE[self.step]
        ):
            raise HTTPException(409, "Verification sequence or baseline mismatch")
        path = journal()
        path.parent.mkdir(parents=True, exist_ok=True)
        record = {
            "account": self.policy.account,
            "entry": self.policy.target,
            "baseline": BASELINE,
            "step": self.step,
        }
        with path.open("x" if self.step % 2 == 0 else "r+") as file:
            if self.step % 2:
                previous = json.load(file)
                if previous != {
                    **record,
                    "baseline": list(BASELINE),
                    "step": self.step - 1,
                }:
                    raise HTTPException(409, "Recovery record mismatch")
                file.seek(0)
            json.dump(record, file)
            file.truncate()
            file.flush()
            os.fsync(file.fileno())
        self.pending = True

    def confirm(self, item):
        expected = BEFORE[(self.step + 1) % 4]
        if (item.status, item.starred) != expected:
            raise HTTPException(
                409, "Unexpected verification state. Reconcile manually."
            )
        if expected == BASELINE:
            journal().unlink()
        self.step += 1
        self.pending = False


async def exercise(writer, authorize):
    """Run once through a fresh restricted writer, never as a browser route."""
    test = writer.test
    if test is None or test.step or test.pending or journal().exists():
        raise ValueError("Fresh verification authorization required")
    target = writer.policy.target

    async def call(index=None):
        async with asyncio.timeout(15):
            if index is None:
                return await writer.run(target, authorize)
            status, starred = BEFORE[index]
            return await writer.run(
                target,
                authorize,
                *STEPS[index],
                Expected(status=status, starred=starred),
            )

    def state(result):
        item = result["entry"]
        return item.status, item.starred

    baseline = await call()
    if state(baseline) != BASELINE or not baseline["counts"]:
        raise ValueError("Unexpected baseline")
    for index in (0, 2):
        try:
            result = await call(index)
            if (
                test.step != index + 1
                or result["outcome"] != "Confirmed"
                or result["warning"]
            ):
                raise ValueError("Verification incomplete")
            if state(await call()) != BEFORE[index + 1]:
                raise ValueError("Read-back mismatch")
        finally:
            # Only undo a change confirmed by this process. Never infer ownership
            # from an external change, or retry an ambiguous PUT automatically.
            if test.step == index + 1 and not test.pending:
                restored = await call(index + 1)
                if (
                    restored["outcome"] != "Confirmed"
                    or state(await call()) != BASELINE
                    or restored["warning"]
                ):
                    raise ValueError("Restoration needs review")
    return {"steps": test.step, "restored": test.step == 4 and not journal().exists()}
