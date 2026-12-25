"""What running Recoup costs, and the limits that keep one person from using it all up.

Every model call and every browser we open is one row in `spending`, for the person whose case it
is. A row is written *before* the call, with a guess, and corrected afterwards. So calls made at
the same time count against each other, and one whose worker died still counts.

SpendingMeter is a LangChain callback, so it sees every model call a run makes, also those of
subagents. When a limit is reached it raises before the call is made. The worker then pauses the
input (inbox.py), and the run continues from its checkpoint once there's room again.
"""

from dataclasses import dataclass
from datetime import datetime, time, timedelta
from typing import Any
from uuid import UUID

from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.messages.ai import UsageMetadata
from langchain_core.outputs import LLMResult
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .constants import SpendingKind, SpendingLimit
from .db import Database, utc_now
from .models import Spending, User

# Costs are whole millionths of a dollar, so sums are exact.
MICROS_PER_DOLLAR = 1_000_000

# What a model call counts for until we know its real cost. More than nearly all of them.
MODEL_CALL_GUESS = 20_000
# Kernel bills by the second, but only it knows how long. This is about six minutes of use.
BROWSER_COST = 50_000


@dataclass(frozen=True)
class ModelPrice:
    """Dollars per million tokens, which is also millionths of a dollar per token."""

    input: float
    cached_input: float
    output: float
    # Everything costs this many times more in a call with more input tokens than `long_prompt`.
    long_prompt: int
    long_prompt_factor: float


# From https://ai-gateway.vercel.sh/v1/models. `input` is the price of writing to the cache: the
# provider doesn't tell us which tokens it stored, so we count on the higher price.
MODEL_PRICES = {
    "anthropic/claude-haiku-5.5": ModelPrice(input=0.125, cached_input=0.01, output=0.5, long_prompt=100_000, long_prompt_factor=5),
}


@dataclass(frozen=True)
class SpendingLimits:
    person_monthly_dollars: float
    app_daily_dollars: float
    # People these limits don't apply to.
    unlimited_emails: frozenset[str] = frozenset()


class LimitReached(Exception):
    def __init__(self, limit: SpendingLimit, renews_at: datetime) -> None:
        super().__init__(limit)
        self.limit = limit
        self.renews_at = renews_at


def model_cost(model_name: str, usage: UsageMetadata) -> int:
    """In millionths of a dollar. A model we have no price for counts as free."""
    price = MODEL_PRICES.get(model_name)
    if price is None:
        return 0
    cached_tokens = usage.get("input_token_details", {}).get("cache_read", 0)
    cost = (usage["input_tokens"] - cached_tokens) * price.input + cached_tokens * price.cached_input + usage["output_tokens"] * price.output
    return round(cost * price.long_prompt_factor if usage["input_tokens"] > price.long_prompt else cost)


def check_limits(session: Session, user_id: str, limits: SpendingLimits | None) -> None:
    """Raise LimitReached if this person can't spend anything right now."""
    if limits is None or is_unlimited(session, user_id, limits):
        return
    if spent_this_month(session, user_id) >= limits.person_monthly_dollars * MICROS_PER_DOLLAR:
        raise LimitReached(SpendingLimit.PERSON_MONTHLY, start_of_next_month())
    spent_today = session.scalar(_total_since(_start_of_today()))
    if spent_today >= limits.app_daily_dollars * MICROS_PER_DOLLAR:
        raise LimitReached(SpendingLimit.APP_DAILY, _start_of_today() + timedelta(days=1))


def is_unlimited(session: Session, user_id: str, limits: SpendingLimits) -> bool:
    user = session.get(User, user_id)
    return user is not None and user.email.lower() in limits.unlimited_emails


def spent_this_month(session: Session, user_id: str) -> int:
    return session.scalar(_total_since(_start_of_today().replace(day=1)).where(Spending.user_id == user_id))


def start_of_next_month() -> datetime:
    return (_start_of_today().replace(day=1) + timedelta(days=32)).replace(day=1)


def charge_for_browser(database: Database, limits: SpendingLimits | None, user_id: str, case_id: str) -> None:
    """Called before a browser is opened. Raises LimitReached if there's nothing left for one."""
    with database.transaction() as session:
        check_limits(session, user_id, limits)
        session.add(Spending(user_id=user_id, case_id=case_id, kind=SpendingKind.BROWSER, cost_micros=BROWSER_COST))


class SpendingMeter(BaseCallbackHandler):
    """Records what one run (or one email scan) spends on models, and stops it at a limit."""

    # LangChain only logs what a callback raises, unless told otherwise.
    raise_error = True
    run_inline = True

    def __init__(self, database: Database, limits: SpendingLimits | None, *, user_id: str, case_id: str | None = None) -> None:
        self.database = database
        self.limits = limits
        self.user_id = user_id
        self.case_id = case_id
        self.unfinished_calls: dict[UUID, int] = {}

    def on_chat_model_start(self, serialized: dict[str, Any], messages: list[Any], *, run_id: UUID, **kwargs: Any) -> None:
        with self.database.transaction() as session:
            check_limits(session, self.user_id, self.limits)
            row = Spending(user_id=self.user_id, case_id=self.case_id, kind=SpendingKind.MODEL, cost_micros=MODEL_CALL_GUESS)
            session.add(row)
            session.flush()
            self.unfinished_calls[run_id] = row.id

    def on_llm_end(self, response: LLMResult, *, run_id: UUID, **kwargs: Any) -> None:
        message = response.generations[0][0].message
        spending_id = self.unfinished_calls.pop(run_id)
        if not message.usage_metadata:
            return  # the guess stands
        with self.database.transaction() as session:
            row = session.get_one(Spending, spending_id)
            row.model = message.response_metadata.get("model_name", "")
            row.input_tokens = message.usage_metadata["input_tokens"]
            row.output_tokens = message.usage_metadata["output_tokens"]
            row.cost_micros = model_cost(row.model, message.usage_metadata)

    def on_llm_error(self, error: BaseException, *, run_id: UUID, **kwargs: Any) -> None:
        """A call that failed isn't billed."""
        if spending_id := self.unfinished_calls.pop(run_id, None):
            with self.database.transaction() as session:
                session.delete(session.get_one(Spending, spending_id))


def _total_since(since: datetime):
    return select(func.coalesce(func.sum(Spending.cost_micros), 0)).where(Spending.created_at >= since)


def _start_of_today() -> datetime:
    return datetime.combine(utc_now(), time.min)
