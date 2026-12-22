"""Vercel entry point: every /api/* request is handled by the same code as the local server.

With SUPABASE_URL set (in Vercel's environment variables) sign-in is Supabase Auth, each person's
data is in Supabase Postgres, and the jobs come from the snapshot the GitHub Actions updater uploads.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("USE_SNAPSHOT", "1")

from agent.web import Handler  # noqa: E402


class handler(Handler):
    pass
