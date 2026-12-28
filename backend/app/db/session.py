import logging
import time
from collections.abc import Iterator
from functools import lru_cache

from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings

logger = logging.getLogger("app.db")


@lru_cache
def get_engine():
    url = get_settings().database_url
    # The password is replaced with *** so it never reaches the log.
    safe_url = make_url(url).render_as_string(hide_password=True)
    logger.info("Creating database engine for %s", safe_url)
    engine = create_engine(url, pool_pre_ping=True)

    @event.listens_for(engine, "connect")
    def _log_new_connection(_dbapi_connection, _connection_record):
        logger.info("Database connection opened to %s", safe_url)

    return engine


def check_database() -> bool:
    """Open one connection and run SELECT 1. Logs the result and never raises."""
    started = time.perf_counter()
    try:
        with get_engine().connect() as connection:
            connection.execute(text("SELECT 1"))
    except Exception:
        elapsed_ms = (time.perf_counter() - started) * 1000
        logger.exception("Database check FAILED after %.0f ms. Logins will fail until this is fixed.", elapsed_ms)
        return False
    elapsed_ms = (time.perf_counter() - started) * 1000
    logger.info("Database check OK (SELECT 1 in %.0f ms)", elapsed_ms)
    return True


@lru_cache
def get_session_factory() -> sessionmaker[Session]:
    return sessionmaker(bind=get_engine(), autoflush=False, expire_on_commit=False)


def get_db() -> Iterator[Session]:
    """One session per request. Services commit their own transactions."""
    db = get_session_factory()()
    try:
        yield db
    finally:
        db.close()
