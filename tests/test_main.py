from fpbot import __main__ as app


def test_main_requires_token_without_printing_secret(monkeypatch, capsys):
    monkeypatch.delenv("TG_TOKEN", raising=False)
    monkeypatch.setenv("TG_CHAT_ID", "42")

    assert app.main() == 2
    output = capsys.readouterr()
    assert "TG_TOKEN is required" in output.err
    assert "42" not in output.out + output.err


def test_main_starts_bot_with_optional_chat_id(monkeypatch):
    received = {}

    class FakeTelegram:
        def __init__(self, token, chat_id):
            received["token"] = token
            received["chat_id"] = chat_id

    class FakeBot:
        def __init__(self, telegram):
            received["telegram"] = telegram

        def run(self, run_seconds):
            received["run_seconds"] = run_seconds
            return True

    monkeypatch.setenv("TG_TOKEN", "test-token")
    monkeypatch.delenv("TG_CHAT_ID", raising=False)
    monkeypatch.setenv("RUN_SECONDS", "30")
    monkeypatch.setattr(app, "Telegram", FakeTelegram)
    monkeypatch.setattr(app, "Bot", FakeBot)

    assert app.main() == 0
    assert received["token"] == "test-token"
    assert received["chat_id"] is None
    assert received["run_seconds"] == 30


def test_main_rejects_non_numeric_chat_id(monkeypatch, capsys):
    monkeypatch.setenv("TG_TOKEN", "test-token")
    monkeypatch.setenv("TG_CHAT_ID", "not-a-chat")

    assert app.main() == 2
    assert "TG_CHAT_ID must be a numeric" in capsys.readouterr().err
