"""Puts the pieces together from the settings, for the worker, the API and the Vercel app."""

import os

from fastapi import FastAPI
from kernel import Kernel
from workos import WorkOSClient

from .agent import build_agent
from .agent.model import resolve_model
from .checkpointing import make_checkpointer
from .api import create_app
from .browser import KernelBrowser
from .config import Settings, get_settings
from .connectors import Connectors, make_composio_client
from .db import Database
from .email import EmailConnector, FakeEmailConnector, GmailConnector
from .email.mailbox import Accounts, GmailMailbox
from .login import WorkOSLogin
from .orchestrator import Orchestrator
from .worker import Worker

COMPOSIO_KEY_ENV = "COMPOSIO_API_KEY"
KERNEL_KEY_ENV = "KERNEL_API_KEY"
WORKOS_KEY_ENV = "WORKOS_API_KEY"


def make_accounts() -> Accounts | None:
    """None without a Composio key. Then the agent reads nothing and sent emails are only recorded."""
    if not os.environ.get(COMPOSIO_KEY_ENV):
        return None
    connectors = Connectors(make_composio_client())
    return Accounts(connectors, GmailMailbox(connectors))


def make_browser() -> KernelBrowser | None:
    """None without a Kernel key. Then the agent has no browser and gives the user steps instead."""
    return KernelBrowser(Kernel()) if os.environ.get(KERNEL_KEY_ENV) else None


def make_login(settings: Settings) -> WorkOSLogin | None:
    """None without a WorkOS key. Then there's no signing in, and everyone is the dev user."""
    api_key = os.environ.get(WORKOS_KEY_ENV)
    if not api_key:
        return None
    invited = os.environ["INVITED_EMAILS"].split(",")
    return WorkOSLogin(
        WorkOSClient(api_key=api_key, client_id=os.environ["WORKOS_CLIENT_ID"]), cookie_key=os.environ["SESSION_COOKIE_KEY"],
        invited_emails=frozenset(email.strip().lower() for email in invited if email.strip()), web_url=settings.web_url,
    )


def make_orchestrator(settings: Settings) -> Orchestrator:
    return Orchestrator(resolve_model(settings.model))


def make_worker(settings: Settings, database: Database, *, run_scheduler: bool = True) -> Worker:
    accounts = make_accounts()
    connector: EmailConnector = GmailConnector(accounts.connectors) if accounts else FakeEmailConnector()
    graph = build_agent(
        checkpointer=make_checkpointer(settings.checkpoint_url),
        mailbox=accounts.mailbox if accounts else None,
        connectors=accounts.connectors if accounts else None,
        browser=make_browser(),
    )
    worker = Worker(
        database=database, graph=graph, connector=connector, orchestrator=make_orchestrator(settings),
        settings=settings, run_scheduler=run_scheduler,
    )
    if accounts:
        worker.find_connected = accounts.connectors.connected
    return worker


def make_api() -> FastAPI:
    settings = get_settings()
    return create_app(Database(settings.database_url), make_accounts(), make_orchestrator(settings), make_browser(), make_login(settings))
