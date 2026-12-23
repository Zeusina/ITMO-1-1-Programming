from collections.abc import Callable
from functools import wraps
from logging import getLogger


class LoggerManager:
    def __init__(self, logger_name: str):
        self.__logger = getLogger(logger_name)

    def logger(self, func: Callable):
        @wraps(func)
        def wrapper(*args, **kwargs):
            self.__logger.debug("Function %s started", func.__name__)
            try:
                res = func(*args, **kwargs)
            except Exception:
                self.__logger.exception("Function %s failed", func.__name__)
                raise
            self.__logger.debug("Function %s ended", func.__name__)
            return res

        return wrapper
