"""Bounded exponential retry for transient agent API failures."""

import time
from typing import Any, Callable

from .api_client import is_retryable_error


def with_retries(
    operation: Callable[[], Any],
    max_attempts: int,
    base_delay_seconds: float,
    max_delay_seconds: float,
    sleep: Callable[[float], None] = time.sleep,
) -> Any:
    if max_attempts < 1:
        raise ValueError("max_attempts must be at least one")
    for attempt in range(max_attempts):
        try:
            return operation()
        except Exception as error:
            if attempt == max_attempts - 1 or not is_retryable_error(error):
                raise
            delay = min(base_delay_seconds * (2**attempt), max_delay_seconds)
            sleep(delay)
