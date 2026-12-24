"""Telegram push through the operator's own bot (official Bot API, free).

    TELEGRAM_BOT_TOKEN   from @BotFather
    TELEGRAM_CHAT_ID     the operator's private chat with that bot

The token is part of the request URL, so no exception text from requests may
leave this module: Actions logs on this repository are public.
"""

from __future__ import annotations

import os

import requests

MAX_CHARS = 4096


def configured() -> bool:
    return bool(os.environ.get("TELEGRAM_BOT_TOKEN") and os.environ.get("TELEGRAM_CHAT_ID"))


def send(text: str, apply_url: str = "", timeout: int = 20) -> None:
    """Raises on failure so the caller can fall back to email."""
    if not configured():
        raise RuntimeError("TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID are not set")
    token, chat = os.environ["TELEGRAM_BOT_TOKEN"], os.environ["TELEGRAM_CHAT_ID"]
    payload = {"chat_id": chat, "text": text[:MAX_CHARS],
               "link_preview_options": {"is_disabled": True}}
    if apply_url:
        payload["reply_markup"] = {"inline_keyboard": [[{"text": "Apply", "url": apply_url}]]}
    try:
        resp = requests.post(f"https://api.telegram.org/bot{token}/sendMessage",
                             json=payload, timeout=timeout)
    except requests.RequestException as exc:
        raise RuntimeError(f"telegram unreachable ({type(exc).__name__})") from None
    if resp.status_code != 200:
        body = (resp.text or "")[:300].replace(token, "[hidden]").replace(chat, "[hidden]")
        raise RuntimeError(f"telegram {resp.status_code}: {body}")
