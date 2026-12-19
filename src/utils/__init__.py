from functools import wraps
import logging
from time import perf_counter

logger = logging.getLogger("creditseg")


def timed(function):
    @wraps(function)
    def measure(*args, **kwargs):
        start = perf_counter()
        try:
            return function(*args, **kwargs)
        except Exception:
            logger.exception("Lỗi %s", function.__qualname__)
            raise
        finally:
            logger.info("%s %.3fs", function.__qualname__, perf_counter() - start)
    return measure
