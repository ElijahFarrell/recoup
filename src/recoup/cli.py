"""The `recoup` command: run the server and workers, and talk to cases from the terminal.

The case commands go through the HTTP API, like any other interface would.
"""

import json
import logging
import time
from typing import Annotated, Any

import httpx
import typer

from .config import PROJECT_ROOT, get_settings
from .constants import DEV_USER_ID, Decision, EventKind, InputSource, LiveEventKind

app = typer.Typer(help="Recoup: a durable case manager.", no_args_is_help=True)

DIM, BOLD, GREEN, YELLOW, RED, RESET = "\033[2m", "\033[1m", "\033[32m", "\033[33m", "\033[31m", "\033[0m"


# ---------- running the system ----------


@app.command()
def serve(host: str = "127.0.0.1", port: int = 8000, reload: bool = False) -> None:
    """Run the API server."""
    import uvicorn

    uvicorn.run("recoup.services:make_api", factory=True, host=host, port=port, reload=reload)


@app.command()
def worker(
    concurrency: Annotated[int, typer.Option(min=1, help="How many cases to run at once.")] = 4,
    scheduler: Annotated[bool, typer.Option(help="Also fire timers and relay the outbox.")] = True,
) -> None:
    """Run a worker: claims cases with pending inputs and runs the agent on them."""
    from .agent.model import missing_key_env
    from .db import Database
    from .services import make_worker

    settings = get_settings()
    if key_env := missing_key_env(settings.model):
        raise typer.BadParameter(f"{key_env} is not set (needed for MODEL={settings.model}). Add it to .env.")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    make_worker(settings, Database(settings.database_url), run_scheduler=scheduler).run_forever(concurrency)


@app.command("init-db")
def init_db() -> None:
    """Create or upgrade the tables: Recoup's own (Alembic) and LangGraph's checkpoints."""
    from alembic.config import Config

    from alembic import command

    from .checkpointing import create_checkpoint_tables

    config = Config(str(PROJECT_ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(PROJECT_ROOT / "alembic"))
    command.upgrade(config, "head")
    create_checkpoint_tables(get_settings().checkpoint_url)
    typer.echo("database is up to date")


@app.command()
def scan() -> None:
    """Look through your Gmail for charges worth asking about. Deployed, this runs once a day."""
    found = _call("POST", "/findings/scan", timeout=120)["new_findings"]
    typer.echo(f"{found} new. See them on the home page." if found else "nothing new")


# ---------- talking to cases (through the API) ----------


def _api() -> httpx.Client:
    return httpx.Client(base_url=get_settings().api_url, timeout=30)


def _call(method: str, path: str, **kwargs: Any) -> Any:
    try:
        with _api() as client:
            response = client.request(method, path, **kwargs)
    except httpx.ConnectError:
        raise typer.Exit(_fail(f"can't reach the API at {get_settings().api_url}; is `recoup serve` running?"))
    if response.status_code >= 400:
        raise typer.Exit(_fail(f"{response.status_code}: {response.text}"))
    return response.json()


def _fail(message: str) -> int:
    typer.echo(f"{RED}{message}{RESET}", err=True)
    return 1


@app.command()
def new(title: str, details: Annotated[str, typer.Option(help="What happened. Becomes the first input.")] = "") -> None:
    """Open a new case."""
    case = _call("POST", "/cases", json={"title": title, "details": details, "source": InputSource.CLI})
    typer.echo(f"opened {BOLD}{case['id']}{RESET}  {case['title']}")
    typer.echo(f"{DIM}watch it: recoup watch {case['id']}{RESET}")


@app.command()
def cases() -> None:
    """List your cases."""
    for case in _call("GET", "/cases"):
        typer.echo(f"{BOLD}{case['id']}{RESET}  {case['status']:<15} {case['title']}  {DIM}{case['summary']}{RESET}")


@app.command()
def say(case_id: str, text: str) -> None:
    """Send a message to a case."""
    _call("POST", f"/cases/{case_id}/inputs", json={"text": text, "source": InputSource.CLI})
    typer.echo("queued")


@app.command()
def approvals(case_id: str) -> None:
    """Show a case's pending approvals."""
    pending = _call("GET", f"/cases/{case_id}/approvals")
    if not pending:
        typer.echo("nothing waiting on you")
    for approval in pending:
        typer.echo(f"{YELLOW}{approval['id']}{RESET}")
        for action in approval["action_requests"]:
            typer.echo(f"  {action['name']}:")
            for key, value in action["args"].items():
                typer.echo(f"    {key}: {value}")


@app.command()
def approve(approval_id: str) -> None:
    """Approve a pending action."""
    _call("POST", f"/approvals/{approval_id}", json={"decision": Decision.APPROVE, "source": InputSource.CLI})
    typer.echo(f"{GREEN}approved{RESET}")


@app.command()
def reject(approval_id: str, message: Annotated[str, typer.Option(help="What to change; the agent sees it.")] = "") -> None:
    """Reject a pending action."""
    _call("POST", f"/approvals/{approval_id}", json={"decision": Decision.REJECT, "message": message or None, "source": InputSource.CLI})
    typer.echo("rejected")


@app.command()
def email(
    case_id: str,
    body: str,
    from_address: Annotated[str, typer.Option("--from")] = "billing@acme-health.example",
    subject: str = "Re: your dispute",
) -> None:
    """Simulate an email arriving for a case (stands in for the Composio Gmail trigger)."""
    _call("POST", "/webhooks/email", json={"case_id": case_id, "from_address": from_address, "subject": subject, "body": body})
    typer.echo("delivered to the case inbox")


@app.command()
def watch(case_id: str, follow: bool = True) -> None:
    """Stream a case's events. Reconnects with Last-Event-ID if the connection drops."""
    last_event_id: str | None = None
    while True:
        headers = {"Last-Event-ID": last_event_id} if last_event_id else {}
        try:
            with _api() as client, client.stream(
                "GET", f"/cases/{case_id}/events", params={"follow": follow}, headers=headers, timeout=None
            ) as response:
                if response.status_code >= 400:
                    raise typer.Exit(_fail(f"{response.status_code}: {response.read().decode()}"))
                for event_id, data in _parse_sse(response.iter_lines()):
                    last_event_id = event_id or last_event_id
                    event = json.loads(data)
                    if event["kind"] != LiveEventKind.AGENT_TYPING:  # the finished message follows
                        typer.echo(format_event(event))
            if not follow:
                return
        except (httpx.ConnectError, httpx.ReadError, httpx.RemoteProtocolError):
            typer.echo(f"{DIM}… connection lost, reconnecting from event {last_event_id or 0}{RESET}", err=True)
            time.sleep(1)


def _parse_sse(lines):
    """Yield (id, data) per SSE event. Skips comments (keep-alive pings)."""
    event_id, data_lines = None, []
    for line in lines:
        if line == "":
            if data_lines:
                yield event_id, "\n".join(data_lines)
            event_id, data_lines = None, []
        elif line.startswith(":"):
            continue
        elif line.startswith("id:"):
            event_id = line[3:].strip()
        elif line.startswith("data:"):
            data_lines.append(line[5:].lstrip())


def format_event(event: dict[str, Any]) -> str:
    kind, payload = event["kind"], event["payload"]
    prefix = f"{DIM}#{event['seq']:<4}{RESET}"
    if kind == EventKind.AGENT_MESSAGE:
        return f"{prefix} {BOLD}recoup{RESET} {payload['text']}"
    if kind == EventKind.INPUT_RECEIVED:
        text = payload.get("text") or payload.get("body") or payload.get("reason") or payload.get("kind")
        return f"{prefix} {BOLD}in{RESET} [{payload.get('source')}] {text}"
    if kind == EventKind.TOOL_CALLED:
        return f"{prefix} {DIM}→ {payload['name']}({json.dumps(payload['args'])[:200]}){RESET}"
    if kind == EventKind.TOOL_RESULT:
        return f"{prefix} {DIM}← {payload['name']}: {payload['content'][:200]}{RESET}"
    if kind == EventKind.APPROVAL_REQUESTED:
        return f"{prefix} {YELLOW}⏸ approval needed: recoup approve {payload['approval_id']}{RESET}"
    if kind == EventKind.STEP_SUGGESTED:
        return f"{prefix} {YELLOW}☐ {payload['title']}{RESET} {payload['instructions']} {payload['url']}"
    if kind in (EventKind.EMAIL_SENT, EventKind.EMAIL_QUEUED):
        return f"{prefix} {GREEN}✉ {kind.split('.')[1]} to {payload['to']}: {payload['subject']}{RESET}"
    if kind == EventKind.RUN_FAILED:
        return f"{prefix} {RED}run failed: {payload['error']}{RESET}"
    return f"{prefix} {DIM}{kind} {json.dumps(payload)[:160]}{RESET}"


def main() -> None:
    app()
