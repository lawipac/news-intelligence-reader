"""Process-level write capability, independent of browser input."""

import os
from dataclasses import dataclass

from fastapi import HTTPException

from .config import flag
from .history import database


def journal():
    return database().parent / "miniflux" / "pending-verification.json"


def positive(name):
    text = os.getenv(name, "")
    if (
        not text.isascii()
        or not text.isdecimal()
        or len(text) > 16
        or not 0 < int(text) < 2**53
    ):
        raise RuntimeError(f"Invalid {name}")
    return int(text)


@dataclass(frozen=True)
class Policy:
    mode: str
    account: int
    target: int | None = None

    @property
    def scope(self):
        return self.mode, self.account

    def require(self, entry_id):
        if (
            not 0 < entry_id < 2**53
            or self.mode not in ("interactive", "verification")
            or (self.mode == "verification" and entry_id != self.target)
        ):
            raise HTTPException(403, "Article outside write authorization")


def configured(approval):
    mode = os.getenv("READER_WRITE_MODE", "disabled")
    target = os.getenv("READER_WRITE_TEST_ENTRY_ID", "")
    enabled = flag("READER_ALLOW_LIVE_WRITES", "false")
    if mode == "disabled" and not enabled and not target:
        return None
    if (
        not enabled
        or not flag("READER_ENABLE_LIVE_READS", "false")
        or flag("READER_READ_ONLY", "true")
        or mode not in ("interactive", "verification")
    ):
        raise RuntimeError("Conflicting write configuration")
    account = positive("MINIFLUX_EXPECTED_USER_ID")
    if journal().exists():
        raise RuntimeError("Unfinished verification. Reconcile before enabling writes.")
    if mode == "verification":
        entry = positive("READER_WRITE_TEST_ENTRY_ID")
        if approval != f"dev:{account}:{entry}":
            raise RuntimeError("Missing process verification approval")
        return Policy(mode, account, entry)
    if target or approval:
        raise RuntimeError("Verification settings in interactive mode")
    return Policy(mode, account)
