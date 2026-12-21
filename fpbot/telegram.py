"""Минимальный клиент Telegram Bot API."""
from __future__ import annotations

import requests

API = "https://api.telegram.org/bot{token}/{method}"
MAX_LEN = 4000


class TelegramError(Exception):
    pass


class Telegram:
    def __init__(self, token: str, chat_id: str):
        self.token = token
        self.chat_id = str(chat_id)

    def _call(self, method: str, http_timeout: int = 20, **params):
        try:
            resp = requests.post(
                API.format(token=self.token, method=method), data=params, timeout=http_timeout
            )
            data = resp.json()
        except (requests.RequestException, ValueError) as exc:
            raise TelegramError(f"{method}: {exc}") from exc
        if not data.get("ok"):
            raise TelegramError(f"{method}: {data.get('description', data)}")
        return data["result"]

    def send(self, text: str, chat_id: str | None = None) -> None:
        """Отправляет текст, при необходимости разбивая на части."""
        chat = chat_id or self.chat_id
        chunks = [text[i : i + MAX_LEN] for i in range(0, len(text), MAX_LEN)] or [""]
        for chunk in chunks:
            self._call(
                "sendMessage",
                chat_id=chat,
                text=chunk,
                disable_web_page_preview="true",
            )

    def get_updates(self, offset: int, wait: int = 20) -> list[dict]:
        return self._call(
            "getUpdates",
            http_timeout=wait + 10,
            offset=offset,
            allowed_updates='["message"]',
            **{"timeout": wait},
        )

    def set_commands(self, commands: list[tuple[str, str]]) -> None:
        import json

        payload = [{"command": c, "description": d} for c, d in commands]
        self._call("setMyCommands", commands=json.dumps(payload))
