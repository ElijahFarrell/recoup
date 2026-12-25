"""Recoup in Slack: open a case with a direct message, and approve emails with a button.

- `client.py`     everything we ask of Slack: connecting an account, posting, reading a file.
- `incoming.py`   what someone writes or presses there, turned into the same inputs the web app makes.
- `relay.py`      sends what's new on a case to its thread. A worker does this, like the email outbox.
- `messages.py`   which events are worth a message, and what it looks like.
- `feedback.py`   tells whoever runs Recoup about a thumbs down.
- `links.py`      who is connected, and from which case on.
"""

from .client import SlackApp
from .feedback import tell_about_feedback
from .relay import deliver_to_slack

__all__ = ["SlackApp", "deliver_to_slack", "tell_about_feedback"]
