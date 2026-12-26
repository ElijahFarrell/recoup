"""The daily look through the user's Gmail for charges worth asking about.

Code does the searching and a model does the sorting. The result is only ever a card that asks
"want me to look into it?". Opening a case takes the user's yes.
"""

from sqlalchemy import select
from sqlalchemy.orm import Session

from .cases import open_case
from .constants import CaseType, FindingDecision, FindingStatus, InputSource
from .db import Database, insert_once
from .email.mailbox import Mailbox
from .models import Finding
from .orchestrator import Orchestrator
from .people import personal_workspace_id
from .spending import SpendingLimits, SpendingMeter

# The same 30 days every time. Rereading them costs a fraction of a cent, and it means a missed
# day needs no catching up. Merchants already on a card aren't asked about again.
SCAN_QUERY = (
    "newer_than:30d -category:promotions "
    '(receipt OR invoice OR subscription OR renewal OR renewed OR renews OR "free trial" OR membership OR charged OR refund OR "amount due" OR "explanation of benefits")'
)
MAX_EMAILS = 50  # from each mailbox


class FindingAlreadyDecided(Exception):
    pass


def scan_mailbox(database: Database, mailbox: Mailbox, orchestrator: Orchestrator, owner_id: str, limits: SpendingLimits | None = None) -> int:
    """Returns how many new findings there are. Raises LimitReached if the owner has nothing left to spend."""
    emails = mailbox.search(owner_id, SCAN_QUERY, MAX_EMAILS).emails
    if not emails:
        return 0
    emails_by_id = {email.message_id: email for email in emails}
    new_count = 0
    for charge in orchestrator.spot_charges(emails, SpendingMeter(database, limits, user_id=owner_id)):
        email = emails_by_id[charge.message_id]
        merchant_key = charge.merchant.strip().lower()[:200]
        with database.transaction() as session:
            _, inserted = insert_once(
                session,
                Finding(
                    owner_id=owner_id, merchant_key=merchant_key, merchant=charge.merchant[:200],
                    case_type=CaseType.GENERAL if charge.case_type == CaseType.UNSORTED else charge.case_type,
                    title=charge.title[:200], reason=charge.reason,
                    mailbox=email.mailbox or None, message_id=email.message_id, thread_id=email.thread_id, received_at=email.received_at,
                ),
                Finding.owner_id == owner_id, Finding.merchant_key == merchant_key,
            )
        new_count += inserted
    return new_count


def new_findings(session: Session, owner_id: str) -> list[Finding]:
    return list(
        session.scalars(select(Finding).where(Finding.owner_id == owner_id, Finding.status == FindingStatus.NEW).order_by(Finding.received_at.desc()))
    )


def decide_finding(session: Session, finding: Finding, decision: FindingDecision, *, source: InputSource, author_id: str) -> Finding:
    if finding.status != FindingStatus.NEW:
        raise FindingAlreadyDecided(f"{finding.id} is already {finding.status}")
    if decision == FindingDecision.DISMISS:
        finding.status = FindingStatus.DISMISSED
        return finding
    case = open_case(
        session, workspace_id=personal_workspace_id(finding.owner_id), owner_id=finding.owner_id, title=finding.title,
        case_type=CaseType(finding.case_type), source=source, author_id=author_id,
        first_message={
            "text": f"Please look into this one from my email: {finding.title}. {finding.reason} "
            f"The email is Gmail thread {finding.thread_id}{f' in {finding.mailbox}' if finding.mailbox else ''}, received {finding.received_at}.",
            "written_by_recoup": True,  # from an email's contents, so never proof of what the user said
        },
    )
    finding.status = FindingStatus.OPENED
    finding.case_id = case.id
    return finding
