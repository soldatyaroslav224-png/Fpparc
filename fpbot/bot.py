"""Telegram polling and the bot's connection-check commands."""
from __future__ import annotations

import time

from .telegram import Telegram, TelegramError

COMMANDS = [
    ("start", "Проверить связь с ботом"),
    ("help", "Показать список команд"),
    ("status", "Показать состояние бота"),
]


class Bot:
    def __init__(self, tg: Telegram):
        self.tg = tg
        self.offset = 0
        self.commands_processed = 0
        self.had_telegram_errors = False

    def safe_send(self, text: str, chat_id: str) -> None:
        try:
            self.tg.send(text, chat_id)
        except TelegramError as exc:
            self.had_telegram_errors = True
            print(f"[telegram] sendMessage failed: {exc}", flush=True)

    def status_text(self) -> str:
        return (
            "✅ Бот работает и получает сообщения через polling.\n"
            f"Обработано команд: {self.commands_processed}"
        )

    def handle_command(self, text: str, chat_id: str) -> None:
        command = text.strip().split(maxsplit=1)[0].split("@", 1)[0].lower()
        if command in ("/start", "/help"):
            self.safe_send(
                "Привет! Я бот для проверки связи с Telegram.\n\n"
                "Доступные команды:\n"
                "/start — проверить связь\n"
                "/help — показать эту справку\n"
                "/status — проверить состояние бота",
                chat_id,
            )
        elif command == "/status":
            self.safe_send(self.status_text(), chat_id)
        else:
            self.safe_send("Неизвестная команда. Список команд: /help", chat_id)

    def process_updates(self, updates: list[dict]) -> None:
        for update in updates:
            if not isinstance(update, dict):
                continue
            update_id = update.get("update_id")
            if isinstance(update_id, int):
                self.offset = max(self.offset, update_id + 1)

            message = update.get("message")
            if not isinstance(message, dict):
                continue
            text = message.get("text")
            chat = message.get("chat")
            if not isinstance(text, str) or not text.startswith("/"):
                continue
            if not isinstance(chat, dict) or chat.get("id") is None:
                continue

            chat_id = str(chat["id"])
            if self.tg.chat_id is not None and chat_id != self.tg.chat_id:
                continue

            self.commands_processed += 1
            self.handle_command(text, chat_id)

    def run(self, run_seconds: int) -> bool:
        try:
            # getUpdates cannot be used while a webhook is configured.
            self.tg.delete_webhook()
        except TelegramError as exc:
            self.had_telegram_errors = True
            print(f"[telegram] deleteWebhook failed: {exc}", flush=True)

        try:
            self.tg.set_commands(COMMANDS)
        except TelegramError as exc:
            self.had_telegram_errors = True
            print(f"[telegram] setMyCommands failed: {exc}", flush=True)

        deadline = time.monotonic() + run_seconds
        while time.monotonic() < deadline:
            wait = int(max(1, min(20, deadline - time.monotonic())))
            try:
                updates = self.tg.get_updates(self.offset, wait)
            except TelegramError as exc:
                self.had_telegram_errors = True
                print(f"[telegram] getUpdates failed: {exc}", flush=True)
                time.sleep(min(5, max(0, deadline - time.monotonic())))
                continue
            if updates:
                self.process_updates(updates)

        return not self.had_telegram_errors
