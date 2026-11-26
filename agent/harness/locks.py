"""One piece of work at a time on each item."""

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
