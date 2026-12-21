"""Shared fixtures. Everything runs offline: SQLite in a temp folder and a scripted model."""

import pytest
from langgraph.checkpoint.memory import InMemorySaver

from chase.agent import build_agent
from chase.config import get_settings
from chase.db import Database
from chase.email import FakeEmailConnector
from chase.testing import scripted_model
from chase.worker import Worker


@pytest.fixture
def database(tmp_path) -> Database:
    test_database = Database(f"sqlite:///{tmp_path / 'chase.db'}")
    test_database.create_tables()
    return test_database


@pytest.fixture
def connector() -> FakeEmailConnector:
    return FakeEmailConnector()


@pytest.fixture
def make_worker(database, connector):
    """make_worker(script, checkpointer=None) → a Worker whose agent replays `script`."""

    def factory(script, checkpointer=None, worker_id: str = "worker_test") -> Worker:
        graph = build_agent(model=scripted_model(script), checkpointer=checkpointer or InMemorySaver())
        return Worker(database=database, graph=graph, connector=connector, settings=get_settings(), worker_id=worker_id)

    return factory
