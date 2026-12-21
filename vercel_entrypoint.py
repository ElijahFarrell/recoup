"""Where Vercel looks for the app: it needs a file at the project root, and ours is under src/."""

from recoup.vercel_app import app

__all__ = ["app"]
