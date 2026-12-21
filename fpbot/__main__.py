"""Запуск: python -m fpbot"""
from __future__ import annotations

import os
import sys

from .bot import Bot
from .state import STATE_FILE, load_state
from .telegram import Telegram


def main() -> int:
    token = os.environ.get("TG_TOKEN")
    chat_id = os.environ.get("TG_CHAT_ID")
    if not token or not chat_id:
        print("Не заданы TG_TOKEN и TG_CHAT_ID", file=sys.stderr)
        return 1
    run_seconds = int(os.environ.get("RUN_SECONDS", "280"))
    bot = Bot(Telegram(token, chat_id), load_state(), STATE_FILE)
    bot.run(run_seconds)
    return 0


if __name__ == "__main__":
    sys.exit(main())
