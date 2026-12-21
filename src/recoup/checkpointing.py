"""The LangGraph checkpointer: SQLite locally, Postgres when deployed.

It owns its own tables and commits on its own connection, so a checkpoint write and a
ReCoup table write are never one transaction. That's why every ReCoup write a step makes
must be safe to repeat.
"""

import sqlite3

from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.checkpoint.sqlite import SqliteSaver
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

MAX_CHECKPOINT_CONNECTIONS = 4


def make_checkpointer(url: str):
    if url.startswith("sqlite:///"):
        connection = sqlite3.connect(url.removeprefix("sqlite:///"), check_same_thread=False)
        saver = SqliteSaver(connection)
        saver.setup()
        return saver

    if url.startswith(("postgres://", "postgresql://")):
        # A pool, because several cases run at once, and because a serverless Postgres drops
        # idle connections: `check` replaces a dead one before it's used.
        pool = ConnectionPool(
            url, min_size=0, max_size=MAX_CHECKPOINT_CONNECTIONS, check=ConnectionPool.check_connection,
            kwargs={"autocommit": True, "prepare_threshold": None, "row_factory": dict_row},
        )
        return PostgresSaver(pool)

    raise ValueError(f"unsupported CHECKPOINT_URL: {url}")


def create_checkpoint_tables(url: str) -> None:
    make_checkpointer(url).setup()
