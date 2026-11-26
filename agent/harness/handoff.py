"""Handing one item to an agent, apart from whoever asks for the work."""

import contextvars
from collections.abc import Callable
from dataclasses import dataclass


@dataclass(frozen=True)
class Run:
    """The run an item is worked in, and whether it keeps work that pauses, to be
    resumed later."""

    run_id: str
    keep_paused: bool = True


@dataclass(frozen=True)
class Handled:
    """How work on an item ended: a line saying so, and whether to try it again."""

    line: str
    again: bool = False


Work = Callable[[str, Run], Handled]


def hand_off(work: Work, item: str, run: Run) -> Handled:
    """Hand an item to the agent that works it, in a context of its own.

    So an agent that is a graph is no part of its caller's graph: it saves its
    progress on its own thread and has a trace of its own.
    """
    return contextvars.Context().run(work, item, run)
