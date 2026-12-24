"""Database engine and sessions.

Recoup's own tables live here (see models.py). LangGraph's checkpoint tables are
separate and owned by the checkpointer (see checkpointing.py).
"""

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from typing import TypeVar

from sqlalchemy import ColumnElement, Engine, create_engine, event, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker


class Base(DeclarativeBase):
    pass


def utc_now() -> datetime:
    """Naive UTC. SQLite drops time zones, so every timestamp in Recoup is naive UTC."""
    return datetime.now(UTC).replace(tzinfo=None)


RowT = TypeVar("RowT", bound="Base")


def insert_once(session: Session, row: RowT, *identity: ColumnElement[bool]) -> tuple[RowT, bool]:
    """Insert `row` unless a row matching `identity` already exists. Returns (row, inserted).

    This is how every replayed write in Recoup becomes idempotent (outbox, timers, events):
    1. Look for the existing row: the common replay case, and cheap.
    2. Otherwise insert inside a SAVEPOINT. A unique constraint backs `identity`, so if a
       concurrent writer inserted the same row between steps 1 and 2, the insert fails
       and we return their row instead.

    The savepoint matters on Postgres: a failed INSERT aborts the whole transaction
    unless it ran inside one, and the caller's other writes would be lost with it.
    """
    model = type(row)
    existing = session.scalars(select(model).where(*identity)).first()
    if existing is not None:
        return existing, False
    try:
        with session.begin_nested():
            session.add(row)
    except IntegrityError:
        existing = session.scalars(select(model).where(*identity)).first()
        if existing is None:
            raise  # a different constraint failed; not a duplicate
        return existing, False
    return row, True


def _configure_sqlite(engine: Engine) -> None:
    """WAL lets the API read while a worker writes; busy_timeout makes writers wait, not fail."""

    @event.listens_for(engine, "connect")
    def _on_connect(dbapi_connection, _record) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA busy_timeout=5000")
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()


class Database:
    def __init__(self, url: str) -> None:
        self.url = url
        # pre_ping: a serverless Postgres drops idle connections when it goes to sleep.
        self.engine = create_engine(url, pool_pre_ping=True)
        if url.startswith("sqlite"):
            _configure_sqlite(self.engine)
        self._session_factory = sessionmaker(self.engine, expire_on_commit=False)

    @contextmanager
    def transaction(self) -> Iterator[Session]:
        """One unit of work: commits on success, rolls back on any exception."""
        with self._session_factory() as session, session.begin():
            yield session

    def create_tables(self) -> None:
        """For tests and throwaway databases. Real databases use Alembic migrations."""
        from . import models  # noqa: F401  (registers the tables on Base.metadata)

        Base.metadata.create_all(self.engine)
