"""Recoup on Vercel: the API and the worker in one function.

There is no long-lived worker process here. Instead:
- Any request that writes also starts a worker pass, which carries on after the response is
  sent (`wait_until`), for up to MAX_WORK_SECONDS.
- A daily cron collects replies, fires follow-ups, looks through the user's email and works off anything left.

If Vercel cuts a pass off, nothing is lost. It's the same as a crashed worker: the lease runs
out, and the next pass resumes the run from its checkpoint.

Nobody gets in without signing in (login_api.py), so this refuses to start without WorkOS.
"""

import asyncio
import hmac
import logging
import os
from typing import Annotated

from fastapi import FastAPI, Header, HTTPException, Request
from sqlalchemy import select
from vercel.functions import wait_until

from .api import create_app
from .config import get_settings
from .connectors import ConnectorError
from .constants import ConnectorName
from .db import Database
from .email_replies import collect_replies
from .email_scan import scan_mailbox
from .models import User
from .spending import LimitReached
from .services import WORKOS_KEY_ENV, make_accounts, make_browser, make_login, make_orchestrator, make_slack, make_spending_limits, make_worker

# The function may run for 300 seconds. Stop taking new work early enough to finish a run.
MAX_WORK_SECONDS = 200
READ_METHODS = {"GET", "HEAD", "OPTIONS"}

logging.basicConfig(level=logging.INFO, format="%(name)s %(message)s")
logger = logging.getLogger("recoup.vercel")

settings = get_settings()
database = Database(settings.database_url)
accounts = make_accounts(database)
orchestrator = make_orchestrator(settings)
worker = make_worker(settings, database)
limits = make_spending_limits(settings)
login = make_login(settings)
if login is None:
    raise RuntimeError(f"{WORKOS_KEY_ENV} is not set, and without it anyone could use Recoup")

app = FastAPI(title="Recoup on Vercel")


@app.middleware("http")
async def work_after_writes(request: Request, call_next):
    response = await call_next(request)
    if request.method not in READ_METHODS and response.status_code < 400:
        wait_until(asyncio.to_thread(worker.run_until_done, MAX_WORK_SECONDS))
    return response


@app.get("/api/internal/daily")
def daily(authorization: Annotated[str, Header()] = "") -> dict[str, int]:
    """Called by Vercel's cron, which sends CRON_SECRET."""
    if not hmac.compare_digest(authorization, f"Bearer {os.environ['CRON_SECRET']}"):
        raise HTTPException(401, "wrong cron secret")
    with database.transaction() as session:
        user_ids = session.scalars(select(User.id)).all()
    new_findings = new_replies = 0
    for user_id in user_ids if accounts else ():
        try:
            if ConnectorName.GMAIL in accounts.connectors.connected(user_id):
                new_replies += collect_replies(database, accounts.mailbox, user_id)
                new_findings += scan_mailbox(database, accounts.mailbox, orchestrator, user_id, limits)
        except LimitReached:
            continue
        except ConnectorError:
            logger.exception("an email scan failed; the others and follow-ups still run")
    worker.run_until_done(MAX_WORK_SECONDS)
    return {"new_findings": new_findings, "new_replies": new_replies}


app.mount("/api", create_app(database, accounts, orchestrator, make_browser(database, limits), login, limits, make_slack(settings)))
