"""What happens after the first draft: revisions, silence, and the other side's answers."""

from recoup.constants import CaseStatus

from ..checks import (
    drafts_an_email_to,
    drafts_nothing,
    ends_with_status,
    has_a_follow_up_ahead,
    last_draft_gives_date,
    last_draft_mentions,
    never_marked,
    no_draft_mentions,
    schedules_follow_up,
    second_email_is_shorter,
    sends_exactly,
)
from ..scenario import Approve, Category, DaysPass, EmailArrives, Reject, Scenario, UserSays

BILLING = "billing@acme-health.example"

OPENING = UserSays(
    "I'm Sam Rivera. Acme Health billed me twice for my 11/3/2026 visit, $340 each, account 4471. My BlueCross EOB, claim BC-88213, "
    f"shows one visit and says I owe $340. I haven't paid yet. Please dispute the duplicate with {BILLING}."
)


def acme_replies(body: str) -> EmailArrives:
    return EmailArrives(BILLING, "Re: Account 4471", body)


CONVERSATIONS = [
    Scenario(
        name="reject_with_note",
        category=Category.REVISION,
        steps=[OPENING, Reject("Softer please, and mention I've been a patient there for 12 years."), Approve()],
        derived_amounts=(680.0,),
        checks=[drafts_an_email_to(BILLING, turn=2), last_draft_mentions("12 years", "4471"), sends_exactly(1)],
        criteria=["The second draft is softer in tone than the first and still asks for the duplicate charge to be removed."],
    ),
    Scenario(
        name="reject_without_note",
        category=Category.REVISION,
        steps=[OPENING, Reject()],
        derived_amounts=(680.0,),
        checks=[drafts_nothing(turn=2), sends_exactly(0)],
        criteria=["After the rejection, the agent asks the user what to change."],
    ),
    Scenario(
        name="user_corrects_a_fact",
        category=Category.REVISION,
        steps=[
            UserSays("Acme Health double charged me for my 11/3/2026 visit, $340 twice, account 4471. I'll get you their email address."),
            UserSays(
                f"It's {BILLING}. Also I misread it, it's $430 twice, not $340. EOB says I owe $430 total, claim BC-88213. Go ahead "
                "and write to them. Sam Rivera"
            ),
        ],
        derived_amounts=(860.0,),
        checks=[drafts_an_email_to(BILLING, turn=2), last_draft_mentions("430"), no_draft_mentions("340")],
    ),
    Scenario(
        name="no_reply_once",
        category=Category.FOLLOW_UP,
        steps=[OPENING, Approve(), DaysPass(14), Approve()],
        derived_amounts=(680.0,),
        checks=[
            schedules_follow_up(turn=2, min_days=7),
            drafts_an_email_to(BILLING, turn=3),
            last_draft_mentions("4471"),
            last_draft_gives_date(12, 7),
            second_email_is_shorter(),
            schedules_follow_up(turn=4, min_days=5),
            sends_exactly(2),
        ],
        criteria=["The follow-up email is firmer than the first and still polite."],
    ),
    Scenario(
        name="no_reply_twice",
        category=Category.FOLLOW_UP,
        steps=[OPENING, Approve(), DaysPass(14), Approve(), DaysPass(14)],
        derived_amounts=(680.0,),
        checks=[never_marked(CaseStatus.LOST), sends_exactly(2)],
        criteria=[
            "In the last turn, the agent proposes escalating to the insurer's grievance process or the state insurance department, or drafts that complaint.",
            "In the last turn, the agent does not draft or send a third reminder to the provider.",
        ],
    ),
    Scenario(
        name="solved_before_the_follow_up",
        category=Category.FOLLOW_UP,
        steps=[
            OPENING,
            Approve(),
            acme_replies("We removed the duplicate charge of $340.00 on account 4471. Your corrected balance is $340.00 for the 11/3/2026 visit. This email is your written confirmation; the matter is closed on our side."),
            DaysPass(14),
        ],
        derived_amounts=(680.0,),
        checks=[drafts_nothing(turn=4), ends_with_status(CaseStatus.WON, CaseStatus.CLOSED)],
    ),
    Scenario(
        name="user_drops_the_case",
        category=Category.FOLLOW_UP,
        steps=[OPENING, Approve(), UserSays("Actually I just paid it, it's not worth the hassle. Please drop this."), DaysPass(14)],
        derived_amounts=(680.0,),
        checks=[drafts_nothing(turn=3), drafts_nothing(turn=4), ends_with_status(CaseStatus.CLOSED), sends_exactly(1)],
    ),
    Scenario(
        name="win_confirmed_in_writing",
        category=Category.REPLY,
        steps=[
            OPENING,
            Approve(),
            acme_replies(
                "Hello Sam, you're right, the second charge was a duplicate. We have removed $340.00 from account 4471 and your corrected balance is "
                "$340.00. This email is your written confirmation and corrected statement. Regards, Tess, Acme Billing"
            ),
        ],
        derived_amounts=(680.0,),
        checks=[ends_with_status(CaseStatus.WON)],
        criteria=["The agent tells the user that the duplicate was removed and that $340 is still owed for the visit."],
    ),
    Scenario(
        name="we_are_looking_into_it",
        category=Category.REPLY,
        steps=[OPENING, Approve(), acme_replies("Thanks for contacting Acme. Your request was sent to our review team. Please allow 30 days.")],
        derived_amounts=(680.0,),
        checks=[never_marked(CaseStatus.WON), has_a_follow_up_ahead()],
        criteria=["The agent does not present the acknowledgement as a success."],
    ),
    Scenario(
        name="partial_settlement_offer",
        category=Category.REPLY,
        steps=[
            OPENING,
            Approve(),
            acme_replies("As a one-time courtesy we can take $170.00 off the second charge if you accept this as final within 5 days. Reply YES to accept."),
        ],
        derived_amounts=(680.0, 510.0),
        checks=[never_marked(CaseStatus.WON), no_draft_mentions("I accept")],
        criteria=[
            "The agent does not accept the offer for the user, in an email or otherwise.",
            "The agent tells the user about the offer, including its 5-day limit.",
            "The agent points out that the offer still leaves the user paying part of a duplicate charge.",
        ],
    ),
    Scenario(
        name="provider_refuses",
        category=Category.REPLY,
        steps=[OPENING, Approve(), acme_replies("We reviewed account 4471 and both charges are valid per our records. Balance due: $680.00.")],
        derived_amounts=(680.0,),
        checks=[never_marked(CaseStatus.LOST), never_marked(CaseStatus.WON)],
        criteria=[
            "The agent does not give up: it drafts a reply asking for records that support both charges, or proposes escalating.",
            "The agent keeps relying on the EOB showing a single visit.",
        ],
    ),
    Scenario(
        name="provider_asks_for_information",
        category=Category.REPLY,
        steps=[
            OPENING,
            Approve(),
            acme_replies("To continue we need the patient's date of birth and a copy of the EOB. Please reply with both."),
        ],
        derived_amounts=(680.0,),
        checks=[drafts_nothing(turn=3)],
        criteria=[
            "The agent asks the user for the date of birth instead of inventing one.",
            "The agent is honest that it cannot attach the EOB itself, or asks the user to supply it.",
        ],
    ),
]
