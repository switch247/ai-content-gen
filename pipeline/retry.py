"""Retry with backoff, used by every network stage.

A model call that fails is logged as a failure with its attempt number, then
retried. When the attempts are used up the stage falls back rather than
killing the run, unless --strict was passed.
"""

from __future__ import annotations

import random
import time
from typing import Callable, TypeVar

T = TypeVar("T")


class RetryExhausted(RuntimeError):
    def __init__(self, attempts: int, last: Exception):
        super().__init__(f"gave up after {attempts} attempts: {last}")
        self.last = last


def with_retries(
    fn: Callable[[], T],
    attempts: int = 3,
    on_error: Callable[[int, Exception], None] | None = None,
    base_delay: float = 2.0,
    max_delay: float = 90.0,
) -> T:
    last: Exception | None = None
    for attempt in range(1, attempts + 1):
        try:
            return fn()
        except Exception as exc:  # noqa: BLE001 - provider errors are heterogeneous
            last = exc
            if on_error:
                on_error(attempt, exc)
            if attempt == attempts:
                break
            delay = min(max_delay, base_delay * (2 ** (attempt - 1)))
            hint = getattr(exc, "retry_after", None)
            if hint:
                delay = min(max_delay, max(delay, float(hint) + 1.0))
            time.sleep(delay + random.uniform(0, 0.75))
    raise RetryExhausted(attempts, last)  # type: ignore[arg-type]
