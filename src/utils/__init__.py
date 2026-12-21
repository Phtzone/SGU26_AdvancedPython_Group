"""Shared utility helpers and logging decorators."""

from __future__ import annotations

import logging
from collections.abc import Callable
from functools import wraps
from time import perf_counter

logger = logging.getLogger("creditseg")


def timed[**P, R](function: Callable[P, R]) -> Callable[P, R]:
    """Measure execution time and log unexpected exceptions."""

    @wraps(function)
    def measure(*args: P.args, **kwargs: P.kwargs) -> R:
        start = perf_counter()
        try:
            return function(*args, **kwargs)
        except Exception:
            logger.exception("Lỗi %s", function.__qualname__)
            raise
        finally:
            logger.info("%s %.3fs", function.__qualname__, perf_counter() - start)

    return measure
