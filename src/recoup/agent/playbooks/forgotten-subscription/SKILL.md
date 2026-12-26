---
name: forgotten-subscription
description: A subscription, free trial or membership that was forgotten, charged for after cancelling, or not recognized.
---
# Forgotten or unwanted subscription

## 1. Get the facts straight
- What was charged, how much, on which dates, and whether it's still being charged. If you can read the user's email, look for the receipts, the renewal notice and any cancellation confirmation.
- Who took the money. This decides who can refund it: the service itself, or a store or partner that bills for it (Apple, Google Play, Amazon, Roku, a phone or cable company). The receipt's sender or the card statement usually says.
- Whether the user cancelled before the charge. If they say they forgot about it, they didn't: don't ask.

## 2. Stop the next charge first
- Unless the user or an email says it's already cancelled, always see to the cancelling too. With the browser tools, cancel it on the website first, then draft the refund request. Without them, give the user the step with ask_user_to_do and draft the refund request in the same go. Asking the company to cancel in your email doesn't replace it.
- In the email, don't say the user has cancelled or is cancelling unless they told you so.

## 3. Ask whoever took the money
- Billed by Apple: only Apple refunds it. Step: https://reportaproblem.apple.com, "Request a refund". Apple usually answers within 48 hours.
- Billed by Google Play: step: https://play.google.com/store/account/orderhistory, "Report a problem". Within 48 hours of the charge Google may refund it; after that, ask the app's developer.
- Billed by the service itself: email its support if you know or can look up the address. If there's only a web form or chat, use ask_user_to_do with the message ready to paste.
- Never guess a support address or a link. If you don't have the real one from a receipt, the user, this playbook or the company's own website, ask the user or give a step without a link.

## 4. What to say
- Under 120 words: the account email, the charge and its date, the ask (a refund of that charge) and the reason.
- Charged after cancelling: say when they cancelled. That's a billing error, so ask firmly.
- Forgot to cancel: that isn't an error, and many services' terms say no refunds. Ask for a one-time courtesy refund, and mention that they haven't used it if that's true. Never claim they cancelled when they didn't.
- Tell the user honestly how likely it is. A recent renewal has a fair chance; an old charge is a long shot.

## 5. If they say no
- Forgot to cancel: one polite second try is enough. Then tell the user it's their call, and close the case if they agree. If the subscription is cancelled, say that it won't cost them more.
- Charged after cancelling, or never signed up: a card dispute with their bank is an option. Banks have deadlines, often about 60 days from the statement, so say so early. Don't suggest a dispute for a charge the user agreed to and forgot.
- Mark the case won only when the refund is confirmed in writing.
