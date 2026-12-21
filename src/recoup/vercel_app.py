"""ReCoup on Vercel: the API and the worker in one function.

There is no long-lived worker process here. Instead:
- Any request that writes also starts a worker pass, which carries on after the response is
  sent (`wait_until`), for up to MAX_WORK_SECONDS.
- A daily cron fires follow-ups, looks through the user's email and works off anything left.

If Vercel cuts a pass off, nothing is lost. It's the same as a crashed worker: the lease runs
out, and the next pass resumes the run from its checkpoint.

Signing in is Vercel's job for now: Deployment Protection keeps everyone but the owner out.
"""

import asyncio
import hmac
import logging
import os
from typing import Annotated

from fastapi import FastAPI, Header, HTTPException, Request
from vercel.functions import wait_until

from .api import create_app
from .config import get_settings
from .connectors import ConnectorError
from .constants import DEV_USER_ID, ConnectorName
from .db import Database
from .email_scan import scan_mailbox
from .services import make_accounts, make_browser, make_orchestrator, make_worker

# The function may run for 300 seconds. Stop taking new work early enough to finish a run.
MAX_WORK_SECONDS = 200
READ_METHODS = {"GET", "HEAD", "OPTIONS"}

logging.basicConfig(level=logging.INFO, format="%(name)s %(message)s")
logger = logging.getLogger("recoup.vercel")

settings = get_settings()
database = Database(settings.database_url)
accounts = make_accounts()
orchestrator = make_orchestrator(settings)
worker = make_worker(settings, database)

app = FastAPI(title="ReCoup on Vercel")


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
    new_findings = 0
    try:
        if accounts and ConnectorName.GMAIL in accounts.connectors.connected(DEV_USER_ID):
            new_findings = scan_mailbox(database, accounts.mailbox, orchestrator, DEV_USER_ID)
    except ConnectorError:
        logger.exception("the email scan failed; follow-ups still run")
    worker.run_until_done(MAX_WORK_SECONDS)
    return {"new_findings": new_findings}


app.mount("/api", create_app(database, accounts, orchestrator, make_browser()))
