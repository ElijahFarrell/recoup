"""The LangGraph checkpointer: SQLite locally, Postgres in production.

It owns its own tables and commits on its own connection, so a checkpoint write and a
Chase table write are never one transaction. That's why every Chase write a step makes
must be safe to repeat.
"""

import sqlite3

from langgraph.checkpoint.sqlite import SqliteSaver


def make_checkpointer(url: str):
    if url.startswith("sqlite:///"):
        connection = sqlite3.connect(url.removeprefix("sqlite:///"), check_same_thread=False)
        saver = SqliteSaver(connection)
        saver.setup()
        return saver

    if url.startswith(("postgres://", "postgresql://")):
        # Needs the extra: uv sync --extra postgres
        from langgraph.checkpoint.postgres import PostgresSaver
        from psycopg import Connection
        from psycopg.rows import dict_row

        connection = Connection.connect(url, autocommit=True, prepare_threshold=0, row_factory=dict_row)
        saver = PostgresSaver(connection)
        saver.setup()
        return saver

    raise ValueError(f"unsupported CHECKPOINT_URL: {url}")
