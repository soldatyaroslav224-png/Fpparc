"""Minimal client for the Telegram Bot API."""
from __future__ import annotations

import json

import requests

API = "https://api.telegram.org/bot{token}/{method}"
MAX_LEN = 4000


class TelegramError(Exception):
    pass


class Telegram:
    def __init__(self, token: str, chat_id: str | None = None):
        self.token = token
        self.chat_id = chat_id

    def _call(self, method: str, http_timeout: int = 20, **params):
        try:
            response = requests.post(
                API.format(token=self.token, method=method),
                data=params,
                timeout=http_timeout,
            )
        except requests.RequestException as exc:
            raise TelegramError(f"{method}: network error ({type(exc).__name__})") from None

        try:
            data = response.json()
        except ValueError:
            raise TelegramError(
                f"{method}: HTTP {response.status_code}, invalid JSON response"
            ) from None

        if not isinstance(data, dict) or not data.get("ok"):
            error_code = data.get("error_code", "unknown") if isinstance(data, dict) else "unknown"
            description = data.get("description", "unknown Telegram API error") if isinstance(data, dict) else "invalid API response"
            description = str(description).replace(self.token, "[REDACTED]")
            raise TelegramError(f"{method}: API error {error_code}: {description}")
        return data.get("result")

    def send(self, text: str, chat_id: str | None = None) -> None:
        target_chat = chat_id if chat_id is not None else self.chat_id
        if target_chat is None:
            raise TelegramError("sendMessage: no destination chat is available")
        chunks = [text[i : i + MAX_LEN] for i in range(0, len(text), MAX_LEN)] or [""]
        for chunk in chunks:
            self._call(
                "sendMessage",
                chat_id=target_chat,
                text=chunk,
                disable_web_page_preview="true",
            )

    def get_updates(self, offset: int, wait: int = 20) -> list[dict]:
        updates = self._call(
            "getUpdates",
            http_timeout=wait + 10,
            offset=offset,
            allowed_updates=json.dumps(["message"]),
            **{"timeout": wait},
        )
        if not isinstance(updates, list):
            raise TelegramError("getUpdates: invalid result from Telegram API")
        return updates

    def set_commands(self, commands: list[tuple[str, str]]) -> None:
        payload = [{"command": command, "description": description} for command, description in commands]
        self._call("setMyCommands", commands=json.dumps(payload, ensure_ascii=False))

    def delete_webhook(self) -> None:
        self._call("deleteWebhook", drop_pending_updates="false")
