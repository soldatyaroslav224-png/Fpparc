import requests

from fpbot.telegram import Telegram, TelegramError


class Response:
    status_code = 200

    def __init__(self, data):
        self.data = data

    def json(self):
        return self.data


def test_get_updates_uses_offset_and_message_updates(monkeypatch):
    seen = {}

    def post(url, data, timeout):
        seen.update(url=url, data=data, timeout=timeout)
        return Response({"ok": True, "result": [{"update_id": 8}]})

    monkeypatch.setattr("fpbot.telegram.requests.post", post)
    telegram = Telegram("secret-token")

    assert telegram.get_updates(9, 15) == [{"update_id": 8}]
    assert seen["data"]["offset"] == 9
    assert seen["data"]["timeout"] == 15
    assert seen["data"]["allowed_updates"] == '["message"]'
    assert seen["timeout"] == 25


def test_network_error_does_not_expose_token(monkeypatch):
    token = "secret-token"
    monkeypatch.setattr(
        "fpbot.telegram.requests.post",
        lambda *args, **kwargs: (_ for _ in ()).throw(
            requests.ConnectionError(f"request failed for bot{token}/getUpdates")
        ),
    )

    try:
        Telegram(token).get_updates(0)
    except TelegramError as exc:
        assert token not in str(exc)
        assert "ConnectionError" in str(exc)
    else:
        raise AssertionError("Telegram API failure should raise TelegramError")


def test_api_error_redacts_token(monkeypatch):
    token = "secret-token"
    monkeypatch.setattr(
        "fpbot.telegram.requests.post",
        lambda *args, **kwargs: Response(
            {"ok": False, "error_code": 401, "description": f"invalid {token}"}
        ),
    )

    try:
        Telegram(token).get_updates(0)
    except TelegramError as exc:
        assert token not in str(exc)
        assert "401" in str(exc)
    else:
        raise AssertionError("Telegram API failure should raise TelegramError")
