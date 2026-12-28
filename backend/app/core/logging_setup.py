import logging

from app.core.config import get_settings

_FORMAT = "%(asctime)s %(levelname)s [%(name)s] %(message)s"


def setup_logging() -> None:
    """Send the app's own log lines (logger names starting with 'app') to stdout.

    uvicorn configures only its own loggers, so without this the app.* messages would be dropped.
    Safe to call more than once.
    """
    logger = logging.getLogger("app")
    if logger.handlers:
        return
    level = getattr(logging, get_settings().log_level.upper(), logging.INFO)
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter(_FORMAT))
    logger.addHandler(handler)
    logger.setLevel(level)
    logger.propagate = False
