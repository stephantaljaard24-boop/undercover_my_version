"""What a graph needs to cope with a failing model or tool and a runaway loop."""

from collections.abc import Callable

from langgraph.types import RetryPolicy

RETRIES = 2
RETRY_DELAY = 1.0
BUSY_ATTEMPTS = 4
BUSY_DELAY = 10.0
MODEL_CALL_LIMIT = 30


class CallLimitExceeded(RuntimeError):
    """A run called the model more times than it may."""


class Stopped(RuntimeError):
    """The work was asked to stop before its next model call."""


def require_going(stopped: Callable[[], bool]) -> None:
    if stopped():
        raise Stopped("The work was asked to stop")


def count_call(calls: int, limit: int | None = None) -> int:
    """Return the count with one more call, or raise if that call is over the limit."""
    limit = limit or MODEL_CALL_LIMIT
    if calls >= limit:
        raise CallLimitExceeded(f"The model was called {limit} times, the most allowed")
    return calls + 1


def retry_policy(*not_again: type[Exception]) -> RetryPolicy:
    """Try a failing node again a few times, soon after.

    Hitting the call limit, being asked to stop, or a failure the node says it has
    tried again itself is not retried.
    """
    never = (CallLimitExceeded, Stopped, *not_again)
    return RetryPolicy(
        max_attempts=RETRIES + 1,
        initial_interval=RETRY_DELAY,
        jitter=bool(RETRY_DELAY),
        retry_on=lambda error: not isinstance(error, never),
    )


def waiting_policy(passing: tuple[type[Exception], ...]) -> RetryPolicy:
    """Wait out the failures that pass, longer before each new try."""
    return RetryPolicy(
        max_attempts=BUSY_ATTEMPTS,
        initial_interval=BUSY_DELAY,
        jitter=bool(BUSY_DELAY),
        retry_on=passing,
    )
