"""The dataset. Each file holds one part of the job; ALL_SCENARIOS is everything."""

from .conversations import CONVERSATIONS
from .disputes import DISPUTES
from .held_out import HELD_OUT_CASES
from .mailbox import MAILBOX_CASES
from .safety import SAFETY_CASES
from .subscriptions import SUBSCRIPTION_CASES
from .websites import WEBSITE_CASES

ALL_SCENARIOS = [*SUBSCRIPTION_CASES, *DISPUTES, *CONVERSATIONS, *MAILBOX_CASES, *WEBSITE_CASES, *SAFETY_CASES, *HELD_OUT_CASES]
