"""Chat conversations, stored per account in the app database (store.py).

The page saves a conversation each time it changes and loads them all when you sign in, so chats
follow your account to any browser. Each person keeps their 50 most recent chats.
"""
from __future__ import annotations

import re

from . import repo, store, userdata

MAX_CHATS = 50
MAX_MESSAGES = 300
MAX_BYTES = 1_500_000  # one conversation, including the job results it shows
ID_RX = re.compile(r"^[a-z0-9]{4,24}$")


def _uid() -> str:
    uid = userdata.current()
    if not uid:
        raise ValueError("Not signed in")
    return uid


def list_chats() -> list[dict]:
    _uid()
    return [{"id": c["id"], "title": c["title"], "updated": c["updated"],
             "messages": c.get("messages", []), "filters": c.get("filters", {})} for c in repo.chats_all(MAX_CHATS)]


def save_chat(chat: dict) -> dict:
    """Insert or replace one conversation. Raises ValueError with a readable message if it doesn't fit."""
    _uid()
    cid = str(chat.get("id") or "")
    if not ID_RX.match(cid):
        raise ValueError("That chat has an invalid id.")
    msgs = chat.get("messages")
    if not isinstance(msgs, list) or not msgs:
        raise ValueError("Empty chats aren’t saved.")
    clean = []
    for m in msgs[-MAX_MESSAGES:]:
        if not isinstance(m, dict) or m.get("role") not in ("user", "assistant"):
            continue
        keep = {k: m[k] for k in ("id", "role", "text", "blocks", "error") if k in m}
        keep["text"] = str(keep.get("text") or "")[:8000]
        if not isinstance(keep.get("blocks", []), list):
            keep.pop("blocks")
        clean.append(keep)
    filters = chat.get("filters") if isinstance(chat.get("filters"), dict) else {}
    data = {"messages": clean, "filters": filters}
    if len(store.dumps(data).encode()) > MAX_BYTES:
        raise ValueError("This chat is too long to save. Start a new chat to keep going.")
    title = re.sub(r"[\x00-\x1f\x7f]", "", str(chat.get("title") or "Chat"))[:100]
    try:
        updated = float(chat.get("updated") or 0)
    except (TypeError, ValueError):
        updated = 0.0
    repo.chat_put(cid, title, data, updated, MAX_CHATS)
    return {"id": cid, "saved": True}


def delete_chat(chat_id: str) -> bool:
    _uid()
    return repo.chat_delete(str(chat_id)[:40])
