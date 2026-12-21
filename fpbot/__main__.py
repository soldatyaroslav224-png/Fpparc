"""Start the Telegram connection-check bot with ``python -m fpbot``."""
from __future__ import annotations

import os
import re
import sys

from .bot import Bot
from .telegram import Telegram


def main() -> int:
    token = os.environ.get("TG_TOKEN", "")
    if not token or token.strip() != token:
        print("TG_TOKEN is required and must not contain surrounding whitespace.", file=sys.stderr)
        return 2

    raw_chat_id = os.environ.get("TG_CHAT_ID", "").strip()
    chat_id = raw_chat_id or None
    if chat_id is not None and not re.fullmatch(r"-?\d+", chat_id):
        print("TG_CHAT_ID must be a numeric Telegram chat ID when provided.", file=sys.stderr)
        return 2

    try:
        run_seconds = int(os.environ.get("RUN_SECONDS", "280"))
    except ValueError:
        print("RUN_SECONDS must be a positive integer.", file=sys.stderr)
        return 2
    if run_seconds <= 0:
        print("RUN_SECONDS must be a positive integer.", file=sys.stderr)
        return 2

    bot = Bot(Telegram(token, chat_id))
    return 0 if bot.run(run_seconds) else 1


if __name__ == "__main__":
    sys.exit(main())
