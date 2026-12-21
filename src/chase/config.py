"""Settings, read once from the environment (and from .env at the project root)."""

import os
from dataclasses import dataclass, field
from functools import cache
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_MODEL = "gateway:anthropic/claude-haiku-5.5"


def _resolve_sqlite_url(url: str) -> str:
    """Make a relative SQLite path relative to the project root, and create its folder."""
    prefix = "sqlite:///"
    if not url.startswith(prefix) or url.startswith(prefix + "/") or url == "sqlite:///:memory:":
        return url
    database_path = PROJECT_ROOT / url.removeprefix(prefix)
    database_path.parent.mkdir(parents=True, exist_ok=True)
    return prefix + str(database_path)


@dataclass(frozen=True)
class Settings:
    model: str = DEFAULT_MODEL
    database_url: str = "sqlite:///data/chase.db"
    checkpoint_url: str = "sqlite:///data/checkpoints.db"
    api_url: str = "http://127.0.0.1:8000"
    cors_origins: list[str] = field(default_factory=lambda: ["http://localhost:3000"])

    # Worker timing. Milestone 1 makes these matter.
    lease_seconds: int = 30
    heartbeat_seconds: int = 10
    idle_poll_seconds: float = 1.0

    # How often the SSE endpoint checks the event log for new rows.
    event_poll_seconds: float = 0.5


@cache
def get_settings() -> Settings:
    load_dotenv(PROJECT_ROOT / ".env")
    defaults = Settings()
    return Settings(
        model=os.environ.get("MODEL", defaults.model),
        database_url=_resolve_sqlite_url(os.environ.get("DATABASE_URL", defaults.database_url)),
        checkpoint_url=_resolve_sqlite_url(os.environ.get("CHECKPOINT_URL", defaults.checkpoint_url)),
        api_url=os.environ.get("CHASE_API_URL", defaults.api_url),
        cors_origins=[
            origin.strip()
            for origin in os.environ.get("CORS_ORIGINS", ",".join(defaults.cors_origins)).split(",")
            if origin.strip()
        ],
    )
