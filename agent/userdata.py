"""Which account the current request belongs to.

The web server sets it for each request; profile, applications, alerts, notifications and chats are
then read and written for that account only (see repo.py). With Supabase it also carries the
person's sign-in token, so the database's row-level security applies to every query.
Outside a request it is None, and the per-account functions return nothing.
"""
from __future__ import annotations

import contextvars
from contextlib import contextmanager

_user: contextvars.ContextVar[tuple[str | None, str | None, dict]] = contextvars.ContextVar("user", default=(None, None, {}))


def set_user(user_id: str | None, token: str | None = None) -> None:
    _user.set((user_id, token, {}))  # a fresh memo for each request


def current() -> str | None:
    return _user.get()[0]


def token() -> str | None:
    return _user.get()[1]


def memo() -> dict:
    """Values worth reading once per request (e.g. the profile)."""
    return _user.get()[2]


@contextmanager
def as_user(user_id: str, token: str | None = None):
    t = _user.set((user_id, token, {}))
    try:
        yield
    finally:
        _user.reset(t)
