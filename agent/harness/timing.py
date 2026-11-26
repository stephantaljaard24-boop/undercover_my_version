"""Timing a stretch of work, whether it ends well or not."""

import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager

clock = time.monotonic


@contextmanager
def timed(record: Callable[[int], object]) -> Iterator[None]:
    """Hand record the milliseconds the block took, however the block ends."""
    started = clock()
    try:
        yield
    finally:
        record(round((clock() - started) * 1000))
