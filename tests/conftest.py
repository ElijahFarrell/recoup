"""Shared fixtures. Everything runs offline: SQLite in a temp folder and a scripted model.

Set TEST_DATABASE_URL to an empty Postgres to run the same tests against it: the deployed app
uses Postgres, where concurrent writes behave differently.
"""

import os

import pytest
from langgraph.checkpoint.memory import InMemorySaver

from recoup.agent import build_agent
from recoup.config import get_settings
from recoup.db import Base, Database
from recoup.email import FakeEmailConnector
from recoup.testing import add_dev_user, scripted_model
from recoup.worker import Worker


@pytest.fixture
def database(tmp_path):
    test_database = Database(os.environ.get("TEST_DATABASE_URL") or f"sqlite:///{tmp_path / 'recoup.db'}")
    Base.metadata.drop_all(test_database.engine)
    test_database.create_tables()
    add_dev_user(test_database)
    yield test_database
    test_database.engine.dispose()


@pytest.fixture
def connector() -> FakeEmailConnector:
    return FakeEmailConnector()


@pytest.fixture
def make_worker(database, connector):
    """make_worker(script, checkpointer=None) → a Worker whose agent replays `script`."""

    def factory(script, checkpointer=None, worker_id: str = "worker_test", orchestrator=None, browser=None, web_search=None) -> Worker:
        graph = build_agent(model=scripted_model(script), checkpointer=checkpointer or InMemorySaver(), browser=browser, web_search=web_search)
        return Worker(database=database, graph=graph, connector=connector, settings=get_settings(), worker_id=worker_id, orchestrator=orchestrator)

    return factory
