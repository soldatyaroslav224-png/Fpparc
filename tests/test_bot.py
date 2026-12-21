from fpbot.bot import Bot, COMMANDS


class FakeTelegram:
    def __init__(self, chat_id=None, updates=None):
        self.chat_id = chat_id
        self.updates = list(updates or [])
        self.sent = []
        self.calls = []

    def send(self, text, chat_id=None):
        self.sent.append((text, chat_id))

    def get_updates(self, offset, wait):
        self.calls.append(("get_updates", offset, wait))
        return self.updates.pop(0) if self.updates else []

    def set_commands(self, commands):
        self.calls.append(("set_commands", commands))

    def delete_webhook(self):
        self.calls.append(("delete_webhook",))


def update(update_id, text, chat_id=42):
    return {
        "update_id": update_id,
        "message": {"text": text, "chat": {"id": chat_id}},
    }


def test_processes_start_help_and_status_with_bot_mention():
    telegram = FakeTelegram(updates=[[update(5, "/start@sample_bot"), update(6, "/help"), update(7, "/status")]])
    bot = Bot(telegram)

    bot.process_updates(telegram.updates.pop(0))

    assert [chat_id for _, chat_id in telegram.sent] == ["42", "42", "42"]
    assert "проверки связи" in telegram.sent[0][0]
    assert "/status" in telegram.sent[1][0]
    assert "Бот работает" in telegram.sent[2][0]
    assert "Обработано команд: 3" in telegram.sent[2][0]
    assert bot.offset == 8


def test_ignores_non_commands_and_filters_chat_when_configured():
    telegram = FakeTelegram(chat_id="42")
    bot = Bot(telegram)

    bot.process_updates(
        [
            update(1, "hello"),
            update(2, "/start", chat_id=99),
            update(3, "/start", chat_id=42),
        ]
    )

    assert len(telegram.sent) == 1
    assert telegram.sent[0][1] == "42"
    assert bot.offset == 4


def test_run_initializes_polling_and_processes_start(monkeypatch):
    telegram = FakeTelegram(updates=[[update(10, "/start")]])
    bot = Bot(telegram)
    clock = iter([0.0, 0.0, 0.0, 1.0])
    monkeypatch.setattr("fpbot.bot.time.monotonic", lambda: next(clock))

    assert bot.run(1) is True
    assert telegram.calls[0] == ("delete_webhook",)
    assert telegram.calls[1] == ("set_commands", COMMANDS)
    assert telegram.calls[2][0:2] == ("get_updates", 0)
    assert telegram.sent and "проверки связи" in telegram.sent[0][0]


def test_reports_polling_errors_and_returns_failure(monkeypatch, capsys):
    class BrokenTelegram(FakeTelegram):
        def delete_webhook(self):
            from fpbot.telegram import TelegramError

            raise TelegramError("deleteWebhook: API error 409: conflict")

        def get_updates(self, offset, wait):
            from fpbot.telegram import TelegramError

            raise TelegramError("getUpdates: API error 409: conflict")

    telegram = BrokenTelegram()
    bot = Bot(telegram)
    clock = iter([0.0, 0.0, 0.0, 0.0, 1.0])
    monkeypatch.setattr("fpbot.bot.time.monotonic", lambda: next(clock))
    monkeypatch.setattr("fpbot.bot.time.sleep", lambda _: None)

    assert bot.run(1) is False
    output = capsys.readouterr().out
    assert "deleteWebhook failed" in output
    assert "getUpdates failed" in output
