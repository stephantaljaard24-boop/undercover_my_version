"""One piece of work at a time: on each item, or at all."""

import threading
from collections import defaultdict


class Locks:
    """A lock for each item, so that two pieces of work never run on one item."""

    def __init__(self):
        self._guard = threading.Lock()
        self._locks: defaultdict[str, threading.Lock] = defaultdict(threading.Lock)

    def of(self, item: str) -> threading.Lock:
        """The item's lock, to hold for the length of the work."""
        with self._guard:
            return self._locks[item]

    def held(self, item: str) -> bool:
        """True while some work holds the item."""
        return self.of(item).locked()


class OneStretch:
    """One stretch of work at a time, which can say what is running."""

    def __init__(self):
        self._lock = threading.Lock()
        self._running = ""

    def take(self, what: str) -> str | None:
        """Take the one place for some work, or else name the work that holds it."""
        if not self._lock.acquire(blocking=False):
            return self._running
        self._running = what
        return None

    def release(self) -> None:
        self._lock.release()

    def taken(self) -> bool:
        return self._lock.locked()
