"""Request-local durations only. No arguments, identities or credentials."""

from contextlib import contextmanager
from contextvars import ContextVar
from time import perf_counter

metrics: ContextVar[list[str] | None] = ContextVar("account_metrics", default=None)


@contextmanager
def measure(stage):
    start = perf_counter()
    try:
        yield
    finally:
        values = metrics.get()
        if values is not None:
            values.append(f"{stage};dur={(perf_counter() - start) * 1000:.2f}")
