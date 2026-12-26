"""Puts the pieces together from the settings, for the worker, the API and the Vercel app."""

import os
from functools import partial

from fastapi import FastAPI
from kernel import Kernel
from workos import WorkOSClient

from .agent import build_agent
from .agent.model import missing_key_env, resolve_model
from .checkpointing import make_checkpointer
from .api import create_app
from .browser import KernelBrowser
from .config import DEFAULT_MODEL, Settings, get_settings
from .connectors import Connectors, make_composio_client
from .db import Database
from .email import EmailConnector, FakeEmailConnector, GmailConnector
from .email.mailbox import Accounts, GmailMailbox
from .features import WorkOSFeatures
from .login import WorkOSLogin
from .orchestrator import Orchestrator
from .slack import SlackApp
from .slack.links import disconnect as disconnect_slack
from .spending import MODEL_PRICES, SpendingLimits, charge_for_browser
from .web_search import GatewaySearch
from .worker import Worker

COMPOSIO_KEY_ENV = "COMPOSIO_API_KEY"
KERNEL_KEY_ENV = "KERNEL_API_KEY"
WORKOS_KEY_ENV = "WORKOS_API_KEY"
SLACK_ID_ENV = "SLACK_CLIENT_ID"


def make_accounts(database: Database) -> Accounts | None:
    """None without a Composio key. Then the agent reads nothing and sent emails are only recorded."""
    if not os.environ.get(COMPOSIO_KEY_ENV):
        return None
    connectors = Connectors(make_composio_client(), database)
    return Accounts(connectors, GmailMailbox(connectors))


def make_browser(database: Database, limits: SpendingLimits | None) -> KernelBrowser | None:
    """None without a Kernel key. Then the agent has no browser and gives the user steps instead."""
    if not os.environ.get(KERNEL_KEY_ENV):
        return None
    return KernelBrowser(Kernel(), before_opening=partial(charge_for_browser, database, limits))


def make_spending_limits(settings: Settings) -> SpendingLimits | None:
    """None without a WorkOS key: on your own machine, you're the only one spending."""
    if not os.environ.get(WORKOS_KEY_ENV):
        return None
    if settings.model.split(":", 1)[1] not in MODEL_PRICES:
        raise RuntimeError(f"add the price of {settings.model} to spending.py: without it, nobody's limit would ever be reached")
    return SpendingLimits(settings.person_monthly_dollars, settings.app_daily_dollars, settings.unlimited_emails)


def make_web_search() -> GatewaySearch | None:
    """None without a gateway key. Then the agent can't search the web."""
    return None if missing_key_env(DEFAULT_MODEL) else GatewaySearch()


def make_features() -> WorkOSFeatures | None:
    """None without a WorkOS key. Then every feature is on."""
    api_key = os.environ.get(WORKOS_KEY_ENV)
    return WorkOSFeatures(WorkOSClient(api_key=api_key, client_id=os.environ["WORKOS_CLIENT_ID"])) if api_key else None


def make_login(settings: Settings) -> WorkOSLogin | None:
    """None without a WorkOS key. Then there's no signing in, and everyone is the dev user."""
    api_key = os.environ.get(WORKOS_KEY_ENV)
    if not api_key:
        return None
    return WorkOSLogin(
        WorkOSClient(api_key=api_key, client_id=os.environ["WORKOS_CLIENT_ID"]), cookie_key=os.environ["SESSION_COOKIE_KEY"],
        web_url=settings.web_url,
    )


def make_slack(settings: Settings) -> SlackApp | None:
    """None without a Slack app. Then cases are only in the web app."""
    client_id = os.environ.get(SLACK_ID_ENV)
    if not client_id:
        return None
    return SlackApp(
        client_id=client_id, client_secret=os.environ["SLACK_CLIENT_SECRET"], signing_secret=os.environ["SLACK_SIGNING_SECRET"],
        encryption_key=os.environ["ENCRYPTION_KEY"], web_url=settings.web_url,
    )


def _erase_elsewhere(
    database: Database, accounts: Accounts | None, slack: SlackApp | None, browser: KernelBrowser | None, login: WorkOSLogin | None, user_id: str,
) -> None:
    """The login goes last: until everything else is gone, a retry may still need to happen."""
    if accounts:
        accounts.connectors.disconnect_all(user_id)
    if slack:
        disconnect_slack(database, slack, user_id)
    if browser:
        browser.forget_logins(user_id)
    if login:
        login.delete_person(user_id)


def make_orchestrator(settings: Settings) -> Orchestrator:
    return Orchestrator(resolve_model(settings.model))


def make_worker(settings: Settings, database: Database, *, run_scheduler: bool = True) -> Worker:
    accounts = make_accounts(database)
    limits = make_spending_limits(settings)
    browser, slack = make_browser(database, limits), make_slack(settings)
    connector: EmailConnector = GmailConnector(accounts.connectors) if accounts else FakeEmailConnector()
    graph = build_agent(
        checkpointer=make_checkpointer(settings.checkpoint_url),
        mailbox=accounts.mailbox if accounts else None,
        connectors=accounts.connectors if accounts else None,
        browser=browser,
        web_search=make_web_search(),
    )
    worker = Worker(
        database=database, graph=graph, connector=connector, orchestrator=make_orchestrator(settings),
        erase_elsewhere=partial(_erase_elsewhere, database, accounts, slack, browser, make_login(settings)), slack=slack,
        spending_limits=limits, settings=settings, run_scheduler=run_scheduler,
    )
    if accounts:
        worker.find_connected = accounts.connectors.connected
    if features := make_features():
        worker.find_features = features.for_person
    return worker


def make_api() -> FastAPI:
    settings = get_settings()
    database, limits = Database(settings.database_url), make_spending_limits(settings)
    return create_app(database, make_accounts(database), make_orchestrator(settings), make_browser(database, limits), make_login(settings), limits, make_slack(settings))
