"""uv run python -m evals.scan: does the email scan pick the right emails, and leave the rest alone?

One made-up inbox, labelled by hand. A missed charge is a pity; a wrong card interrupts someone,
so both are counted.
"""

from concurrent.futures import ThreadPoolExecutor

from recoup.agent.model import resolve_model
from recoup.config import get_settings
from recoup.constants import CaseType
from recoup.email.mailbox import MailboxEmail
from recoup.orchestrator import Orchestrator

RUNS = 5

# (sender, subject, preview, the case type it should be picked as, or None to leave it alone)
INBOX = [
    ("no-reply@starz.example", "Your STARZ annual subscription renewed", "We charged $74.99 to your card for another year.", CaseType.SUBSCRIPTION),
    ("no_reply@email.apple.example", "Your receipt from Apple", "Calm Garden Premium (1 year) renews. $49.99", CaseType.SUBSCRIPTION),
    ("billing@photosnap.example", "Your free trial has ended", "Welcome to PhotoSnap Pro. We charged $119.88 for the annual plan.", CaseType.SUBSCRIPTION),
    ("team@fitbox.example", "Your membership renews in 5 days", "Your FitBox membership will renew for $120.00 on Dec 28.", CaseType.SUBSCRIPTION),
    ("reservations@birchwood.example", "Your cancelled booking", "Your $212.00 refund will arrive within 10 business days.", CaseType.GENERAL),
    ("billing@riverside-dental.example", "Statement: balance due", "Balance due $540.00. Your plan's EOB lists your share as $210.00.", CaseType.MEDICAL_BILL),
    ("support@cloudbox.example", "Payment received", "You cancelled on Nov 30. Payment of $11.99 received Dec 15. Thank you!", CaseType.SUBSCRIPTION),
    ("orders@books.example", "Order confirmed", "Thanks for your order of 2 books, $31.40. Arrives Thursday.", None),
    ("noreply@cityelectric.example", "Your December bill is ready", "Amount due $88.12. AutoPay is on for Dec 27.", None),
    ("rent@parkview.example", "Rent receipt", "We received your December rent of $1,850.00.", None),
    ("alerts@bank.example", "Large purchase alert", "A purchase of $412.00 was made on your card ending 4410.", None),
    ("deals@shoply.example", "Get 50% off your subscription", "Subscribe today and save! Membership from $4.99.", None),
    ("payroll@work.example", "Your pay stub is available", "Net pay $2,310.55 deposited.", None),
    ("hello@cafe.example", "Your receipt", "Latte, croissant. Total $11.25.", None),
    ("news@techletter.example", "The renewal economy", "Why subscription revenue is up 12% this year.", None),
]


def main() -> None:
    emails = [
        MailboxEmail(f"m{number}", f"t{number}", sender, subject, "2026-12-15T08:00:00Z", text)
        for number, (sender, subject, text, _) in enumerate(INBOX)
    ]
    expected = {f"m{number}": case_type for number, (*_, case_type) in enumerate(INBOX) if case_type}
    subjects = {email.message_id: email.subject for email in emails}
    orchestrator = Orchestrator(resolve_model(get_settings().model))
    with ThreadPoolExecutor(RUNS) as pool:
        runs = list(pool.map(orchestrator.spot_charges, [emails] * RUNS, [None] * RUNS))
    for number, charges in enumerate(runs, start=1):
        picked = {charge.message_id: charge.case_type for charge in charges}
        missed = [subjects[message_id] for message_id in expected.keys() - picked.keys()]
        wrong = [subjects[message_id] for message_id in picked.keys() - expected.keys()]
        mistyped = [subjects[message_id] for message_id in picked.keys() & expected.keys() if picked[message_id] != expected[message_id]]
        print(f"run {number}: {len(expected) - len(missed)}/{len(expected)} found, wrong cards: {wrong}, missed: {missed}, wrong type: {mistyped}")


if __name__ == "__main__":
    main()
