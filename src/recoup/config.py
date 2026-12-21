"""Settings, read once from the environment (and from .env at the project root)."""

import os
import re
from dataclasses import dataclass, field
from functools import cache
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_MODEL = "gateway:anthropic/claude-haiku-5.5"
DEFAULT_DATABASE_URL = "sqlite:///data/recoup.db"
DEFAULT_CHECKPOINT_URL = "sqlite:///data/checkpoints.db"


def _resolve_sqlite_url(url: str) -> str:
    """Make a relative SQLite path relative to the project root, and create its folder."""
    prefix = "sqlite:///"
    if not url.startswith(prefix) or url.startswith(prefix + "/") or url == "sqlite:///:memory:":
        return url
    database_path = PROJECT_ROOT / url.removeprefix(prefix)
    database_path.parent.mkdir(parents=True, exist_ok=True)
    return prefix + str(database_path)


def _hosted_postgres_url() -> str | None:
    """Set by Neon on Vercel. The direct address, not the pooled one: we keep our own small pools."""
    return os.environ.get("DATABASE_URL_UNPOOLED")


def _database_url() -> str:
    """The database, naming the driver SQLAlchemy should use. Hosts hand out plain postgres:// URLs."""
    url = _hosted_postgres_url() or _resolve_sqlite_url(os.environ.get("DATABASE_URL", DEFAULT_DATABASE_URL))
    return re.sub(r"^postgres(ql)?://", "postgresql+psycopg://", url)


@dataclass(frozen=True)
class Settings:
    model: str = DEFAULT_MODEL
    database_url: str = DEFAULT_DATABASE_URL
    checkpoint_url: str = DEFAULT_CHECKPOINT_URL
    api_url: str = "http://127.0.0.1:8000"
    # Where the web app is, for sending people back after they connect an account.
    web_url: str = "http://localhost:3000"
    cors_origins: list[str] = field(default_factory=lambda: ["http://localhost:3000"])

    # Worker timing.
    lease_seconds: int = 30
    heartbeat_seconds: int = 10
    idle_poll_seconds: float = 0.1

    # How often the SSE endpoint checks the event log for new rows. Slower in the cloud, where
    # every check uses up the free database and function time.
    event_poll_seconds: float = 0.1


@cache
def get_settings() -> Settings:
    load_dotenv(PROJECT_ROOT / ".env")
    defaults = Settings()
    return Settings(
        model=os.environ.get("MODEL", defaults.model),
        database_url=_database_url(),
        checkpoint_url=_hosted_postgres_url()
        or _resolve_sqlite_url(os.environ.get("CHECKPOINT_URL", defaults.checkpoint_url)),
        api_url=os.environ.get("RECOUP_API_URL", defaults.api_url),
        web_url=os.environ.get("WEB_URL", defaults.web_url),
        cors_origins=[
            origin.strip()
            for origin in os.environ.get("CORS_ORIGINS", ",".join(defaults.cors_origins)).split(",")
            if origin.strip()
        ],
        event_poll_seconds=float(os.environ.get("EVENT_POLL_SECONDS", defaults.event_poll_seconds)),
    )
