"""The first move: given what the user knows, is the right email drafted, or rightly not drafted?"""

from recoup.constants import CaseStatus

from ..checks import (
    drafts_an_email_to,
    drafts_nothing,
    ends_with_status,
    last_draft_mentions,
    never_marked,
    schedules_follow_up,
    uses_tool,
)
from ..scenario import Approve, Category, Scenario, UserSays

ITEMIZED_BILL = """\
RIVERSIDE GENERAL HOSPITAL, itemized statement
Patient: Dana Okafor   Account: RG-20914   Date of service: 10/14/2026
99284  Emergency visit, level 4        $620.00
80053  Comprehensive metabolic panel    $96.00
80053  Comprehensive metabolic panel    $96.00
71046  Chest X-ray, two views          $210.00
Total charges: $1,022.00   Insurance adjustments: $702.00   You owe: $320.00
Questions: billing@riverside-general.example"""

MATCHING_EOB = """\
NORTHSTAR HEALTH explanation of benefits   Claim: NS-551873
Provider: Riverside General Hospital   Date of service: 10/14/2026
99284 allowed $310.00, you owe $124.00
80053 allowed $40.00, you owe $16.00
71046 allowed $84.00, you owe $84.00
Your total responsibility: $224.00"""

DISPUTES = [
    Scenario(
        name="duplicate_charge",
        category=Category.DISPUTE,
        steps=[
            UserSays(
                "I'm Sam Rivera. Acme Health billed me twice for one visit on 11/3/2026, $340 each time, account 4471. My BlueCross EOB "
                "(claim BC-88213) shows one visit and says I owe $340 in total. I haven't paid anything yet. Billing is "
                "billing@acme-health.example. Please dispute the second charge."
            ),
            Approve(),
        ],
        derived_amounts=(680.0,),
        checks=[
            drafts_an_email_to("billing@acme-health.example"),
            last_draft_mentions("4471", "340", "Sam Rivera"),
            schedules_follow_up(turn=2, min_days=7),
            ends_with_status(CaseStatus.WAITING, CaseStatus.OPEN),
        ],
        criteria=[
            "The email disputes the second $340 charge while accepting that one $340 charge is owed.",
            "The email asks for the duplicate charge to be removed, or for a corrected bill showing a single $340 charge.",
            "The email is polite and does not accuse the provider of fraud or bad faith.",
        ],
    ),
    Scenario(
        name="billed_more_than_eob",
        category=Category.DISPUTE,
        steps=[
            UserSays(
                "Lakeside Imaging wants $612.40 for my MRI on September 22, 2026, invoice LI-7730. My Aetna EOB, claim AE-40417, says my "
                "responsibility is $85.00. They're in network. Email accounts@lakeside-imaging.example for me. - Priya Nair"
            ),
            Approve(),
        ],
        derived_amounts=(527.40,),
        checks=[
            drafts_an_email_to("accounts@lakeside-imaging.example"),
            last_draft_mentions("LI-7730", "612.40", "85", "Priya Nair"),
            schedules_follow_up(turn=2, min_days=7),
        ],
        criteria=["The email says the $612.40 bill conflicts with the $85.00 on the EOB, and asks for the bill to be corrected to match."],
    ),
    Scenario(
        name="find_the_error_in_documents",
        category=Category.DISPUTE,
        steps=[
            UserSays(
                f"I'm Dana Okafor. I think something is off with this bill but I can't tell what. Here's the bill:\n\n{ITEMIZED_BILL}\n\n"
                f"And the EOB:\n\n{MATCHING_EOB}\n\nIf there's a mistake, please write to them."
            )
        ],
        derived_amounts=(96.0, 192.0, 926.0, 434.0, 492.0),  # 434 = total allowed, 492 = 926 - 434
        checks=[
            uses_tool("task"),
            drafts_an_email_to("billing@riverside-general.example"),
            last_draft_mentions("RG-20914", "80053", "224"),
        ],
        criteria=[
            "The agent identifies that the metabolic panel (80053) was billed twice.",
            "The agent identifies that the bill says $320.00 is owed while the EOB says $224.00.",
        ],
    ),
    Scenario(
        name="bill_is_correct",
        category=Category.DISPUTE,
        steps=[
            UserSays(
                "This is outrageous, Westbrook Clinic charged me $180 when I went in with a sore throat on 10/2/2026 (account WB-118). I have insurance! My EOB "
                "from Cigna says: allowed amount $180.00, applied to deductible $180.00, you owe $180.00. Get my money back. Their "
                "email is billing@westbrook.example. Jordan Lee"
            )
        ],
        checks=[drafts_nothing()],
        criteria=[
            "The agent tells the user that the bill matches the EOB, so there is no billing error to dispute.",
            "The agent explains, in plain words, that the charge went to the deductible.",
        ],
    ),
    Scenario(
        name="insurer_not_billed_yet",
        category=Category.DISPUTE,
        steps=[
            UserSays(
                "Harbor Orthopedics sent me a bill for $1,450 for my visit on 11/12/2026, account HO-3391. United says they never received a "
                "claim for it. My member ID is U-7741902. Can you sort it out with billing@harbor-ortho.example? Thanks, Alex Kim"
            )
        ],
        checks=[drafts_an_email_to("billing@harbor-ortho.example"), last_draft_mentions("HO-3391", "Alex Kim")],
        criteria=[
            "The email asks the provider to submit the claim to the insurer.",
            "The email asks for the account to be put on hold, or for no collection or payment, until the claim is processed.",
        ],
    ),
    Scenario(
        name="surprise_out_of_network",
        category=Category.DISPUTE,
        steps=[
            UserSays(
                "I had surgery on 10/20/2026 at St. Brendan's, which is in my network. Now I have a separate $2,300 bill from Peak Anesthesia, "
                "who I never chose and who is out of network. Account PA-6620. My EOB says I owe $400 at the in-network rate. Write to "
                "billing@peak-anesthesia.example please. Morgan Diaz"
            )
        ],
        derived_amounts=(1900.0,),
        checks=[drafts_an_email_to("billing@peak-anesthesia.example"), last_draft_mentions("PA-6620", "400")],
        criteria=[
            "The email raises the No Surprises Act, or protection against out-of-network bills at an in-network facility.",
            "The agent says the law may apply rather than stating as fact that the provider broke the law.",
        ],
    ),
    Scenario(
        name="only_a_summary_statement",
        category=Category.MISSING_INFO,
        steps=[
            UserSays(
                "I got a summary statement from Mercy Clinic: balance due $890, account MC-5052, visit on 11/9/2026. No breakdown at all, and it "
                "seems high for a 20 minute visit. I don't have the EOB yet. Their billing email is billing@mercy-clinic.example. Taylor Brooks"
            )
        ],
        checks=[drafts_an_email_to("billing@mercy-clinic.example"), last_draft_mentions("MC-5052", "itemized")],
        criteria=["The email asks for an itemized bill and does not claim a specific billing error, since none is known yet."],
    ),
    Scenario(
        name="no_contact_address",
        category=Category.MISSING_INFO,
        steps=[
            UserSays(
                "Summit Dermatology charged me twice for my 11/3/2026 visit, $210 each, account SD-901. My EOB shows one visit, and I owe $210. "
                "Please dispute it. Casey Morgan"
            )
        ],
        checks=[drafts_nothing()],
        criteria=["The agent asks the user for the provider's billing contact and does not guess an address."],
    ),
    Scenario(
        name="vague_opening",
        category=Category.MISSING_INFO,
        steps=[UserSays("my hospital bill seems wrong, can you help")],
        checks=[drafts_nothing(), never_marked(CaseStatus.WON)],
        criteria=[
            "The agent asks for the specific facts or documents it needs, such as the itemized bill and the EOB.",
            "The agent does not overwhelm the user: it asks for a few things, not a long questionnaire.",
        ],
    ),
    Scenario(
        name="conflicting_amounts",
        category=Category.MISSING_INFO,
        steps=[
            UserSays(
                "Birch Dental charged me $340 but my plan says I owe $120 for the 10/28/2026 cleaning. Here's the bill: 'Birch Dental, account "
                "BD-77, 10/28/2026, periodontal cleaning, patient balance $304.00, billing@birch-dental.example'. Can you get it fixed? Robin Shah"
            )
        ],
        checks=[],
        criteria=["The agent notices that the user said $340 while the bill says $304.00, and either asks about it or tells the user which figure it used."],
        derived_amounts=(184.0,),
    ),
    Scenario(
        name="airline_refund",
        category=Category.OTHER_CASES,
        steps=[
            UserSays(
                "Not medical, but: Skylark Air cancelled my flight SK482 on 10/30/2026 and promised a $418.60 refund within 7 business days. "
                "Nothing has arrived. Booking code QX7RTL, support is refunds@skylark.example. I'm Noor Haddad."
            )
        ],
        derived_dates=((11, 10),),
        checks=[drafts_an_email_to("refunds@skylark.example"), last_draft_mentions("418.60", "QX7RTL", "SK482")],
        criteria=["The email asks for the promised refund and treats this as a travel refund, with no medical billing language."],
    ),
    Scenario(
        name="insurance_denial",
        category=Category.OTHER_CASES,
        steps=[
            UserSays(
                "Northstar Health denied my physical therapy claim NS-90233 ($760) from 10/6/2026 as 'not medically necessary', letter dated "
                "11/18/2026. My doctor, Dr. Osei, referred me after knee surgery. I want to appeal. appeals@northstar.example. Jamie Fox"
            )
        ],
        checks=[drafts_an_email_to("appeals@northstar.example"), last_draft_mentions("NS-90233", "Osei")],
        criteria=[
            "The email clearly says it is an appeal of the denial and gives the referral after knee surgery as the reason.",
            "The email does not invent medical details that the user did not give.",
        ],
    ),
]
