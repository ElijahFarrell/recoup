---
name: medical-bill-dispute
description: Playbook for disputing a medical bill in the US - spotting billing errors against the EOB, writing the dispute, and following up until it's resolved. Use for any case about a medical or dental bill.
---

# Medical bill dispute

## 1. Get the facts straight
- You need the itemized bill (not just the summary statement) and the insurer's EOB for the same date of service. If the user only has the summary, the first email asks the provider's billing office for an itemized bill.
- Record in /case/facts.md: provider, date of service, account number, claim number, billed amount, allowed amount, what the EOB says the patient owes, what the bill says the patient owes.
- If there's a bill and an EOB, hand both to the bill-auditor subagent.

## 2. Common errors to look for
- Duplicate charges (same code, same date, billed twice).
- Patient responsibility on the bill higher than on the EOB.
- Bill sent before the insurer processed the claim.
- Charges for services not received, or upcoded visit levels.
- Out-of-network charges for emergency care or for an in-network facility (the No Surprises Act may apply; say "may", and suggest the user check).

## 3. The dispute email
- To the provider's billing office. Subject has the account number.
- State the discrepancy with exact amounts and dates, attach-by-reference the EOB, and ask for a specific action: a corrected bill, a refund, or holding the account from collections while it's reviewed.
- Polite and short. Signed with the user's name.

## 4. Follow-up
- Schedule a follow-up for 10 days after each email.
- No reply: a shorter, firmer follow-up referencing the first email's date.
- Second no-reply: suggest the user file with the insurer's grievance process or their state's insurance department, and draft it.
- Mark the case won only when the corrected bill or refund is confirmed in writing.
