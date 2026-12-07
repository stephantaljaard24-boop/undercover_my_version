"""Running work apart from whoever asks for it, and handing one item to an agent."""

import contextvars
from collections.abc import Callable
from dataclasses import dataclass


def never() -> bool:
    return False


@dataclass(frozen=True)
class Run:
    """The run an item is worked in, whether it keeps work that pauses, to be
    resumed later, the other tags its traces carry, whether to stop, and whether it
    is an evaluation, whose work leaves nothing behind."""

    run_id: str
    keep_paused: bool = True
    tags: tuple[str, ...] = ()
    # Asked before each model call.
    stopped: Callable[[], bool] = never
    evaluation: bool = False


@dataclass(frozen=True)
class Handled:
    """How work on an item ended: a line saying so, and whether to try it again."""

    line: str
    again: bool = False


Work = Callable[[str, Run], Handled]


def apart[Result](work: Callable[[], Result]) -> Result:
    """Do work in a context of its own.

    So a graph it runs is no part of its caller's graph: it saves its progress on
    its own thread and has a trace of its own.
    """
    return contextvars.Context().run(work)


def hand_off(work: Work, item: str, run: Run) -> Handled:
    """Hand an item to the agent that works it, apart from the caller."""
    return apart(lambda: work(item, run))
