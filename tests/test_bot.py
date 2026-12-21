import copy
import time

import pytest

from fpbot import bot as botmod
from fpbot.funpay import FunPayError, Lot, parse_lots, parse_price
from fpbot.state import DEFAULT_STATE

HTML = """
<div class="tc-header"></div>
<a href="https://funpay.com/lots/offer?id=111" class="tc-item">
  <div class="tc-desc"><div class="tc-desc-text">Товар A</div></div>
  <div class="tc-user"><div class="media-user-name">Seller1</div></div>
  <div class="tc-amount">1 500</div>
  <div class="tc-price" data-s="0.40"><div>0,40 <span class="unit">₽</span></div></div>
</a>
<a href="/lots/offer?id=222" class="tc-item">
  <div class="tc-user"><div class="media-user-name">Seller2</div></div>
  <div class="tc-amount">10</div>
  <div class="tc-price"><div>1 234,50 <span class="unit">₽</span></div></div>
</a>
<a href="/lots/offer?id=333" class="tc-item"><div class="tc-amount">1</div></a>
"""


def test_parse_price():
    assert parse_price("0,41 ₽") == 0.41
    assert parse_price("1 234,50 ₽") == 1234.5
    assert parse_price("1\u00a0000 ₽") == 1000
    assert parse_price("") is None and parse_price("abc") is None


def test_parse_lots():
    lots = parse_lots(HTML)
    assert [l.key for l in lots] == ["111", "222"]  # без цены пропущен
    assert lots[0].price == 0.40 and lots[0].seller == "Seller1"
    assert lots[0].title == "Товар A" and lots[0].amount == "1 500"
    assert lots[1].price == 1234.5
    assert lots[1].link == "https://funpay.com/lots/offer?id=222"


def test_parse_empty_page():
    assert parse_lots("<html><body>Главная</body></html>") == []


class FakeTG:
    chat_id = "42"

    def __init__(self):
        self.sent = []

    def send(self, text, chat_id=None):
        self.sent.append(text)

    def set_commands(self, c):
        pass


@pytest.fixture
def make_bot(monkeypatch, tmp_path):
    def factory(lots=None, error=None):
        state = copy.deepcopy(DEFAULT_STATE)
        state["settings"]["urls"] = ["https://funpay.com/lots/1/"]
        tg = FakeTG()
        b = botmod.Bot(tg, state, str(tmp_path / "state.json"))

        def fake_fetch(url):
            if error:
                raise FunPayError(error)
            return lots

        monkeypatch.setattr(botmod, "fetch_lots", fake_fetch)
        return b, tg

    return factory


def L(key, price):
    return Lot(key, "S", "5", price, f"https://funpay.com/lots/offer?id={key}")


def test_notifies_cheap_lot_once(make_bot):
    b, tg = make_bot([L("1", 0.3), L("2", 5.0)])
    b.check_once()
    assert len(tg.sent) == 1 and "0.3 ₽" in tg.sent[0] and "id=2" not in tg.sent[0]
    b.check_once()  # повторно то же самое — тишина
    assert len(tg.sent) == 1


def test_mode_all_repeats(make_bot):
    b, tg = make_bot([L("1", 0.3)])
    b.s["notify_mode"] = "all"
    b.check_once()
    b.check_once()
    assert len(tg.sent) == 2


def test_price_drop_renotifies(make_bot, monkeypatch):
    b, tg = make_bot([L("1", 0.4)])
    b.check_once()
    monkeypatch.setattr(botmod, "fetch_lots", lambda url: [L("1", 0.2)])
    b.check_once()
    assert len(tg.sent) == 2


def test_error_reported_once_per_hour(make_bot):
    b, tg = make_bot(error="блок")
    b.check_once()
    b.check_once()
    assert len(tg.sent) == 1 and "блок" in tg.sent[0]
    assert b.r["errors"] == 2


def test_manual_check_reports_min_price(make_bot):
    b, tg = make_bot([L("1", 7.0)])
    b.check_once(manual=True)
    assert "7 ₽" in tg.sent[0]


def test_quiet_hours_suppress(make_bot):
    b, tg = make_bot([L("1", 0.3)])
    b.s["quiet"] = "0-23"
    b.check_once()
    assert tg.sent == [] and b.r["pending_quiet"] == 1


def test_commands(make_bot):
    b, tg = make_bot([L("1", 7.0)])
    b.handle_command("/setprice 0,5", "42")
    assert b.s["target_price"] == 0.5
    b.handle_command("/interval 5", "42")
    assert b.s["interval"] == 60  # слишком мало — отклонено
    b.handle_command("/interval 30", "42")
    assert b.s["interval"] == 30
    b.handle_command("/pause", "42")
    assert b.s["paused"]
    b.handle_command("/resume", "42")
    assert not b.s["paused"]
    b.handle_command("/addurl https://evil.com/", "42")
    assert len(b.s["urls"]) == 1
    b.handle_command("/addurl https://funpay.com/lots/2/", "42")
    assert len(b.s["urls"]) == 2
    b.handle_command("/delurl 2", "42")
    assert len(b.s["urls"]) == 1
    b.handle_command("/quiet 23-8", "42")
    assert b.s["quiet"] == "23-8"
    b.handle_command("/quiet off", "42")
    assert b.s["quiet"] is None
    b.handle_command("/report 30", "42")
    assert b.s["report_minutes"] == 30
    b.handle_command("/status", "42")
    assert "Порог цены: 0.5 ₽" in tg.sent[-1]
    b.handle_command("/top", "42")
    assert "7 ₽" in tg.sent[-1]


def test_ignores_foreign_chat(make_bot):
    b, tg = make_bot([L("1", 7.0)])
    b.process_updates(
        [{"update_id": 5, "message": {"text": "/pause", "chat": {"id": 999}}}]
    )
    assert not b.s["paused"] and b.r["offset"] == 6


def test_periodic_report(make_bot):
    b, tg = make_bot([L("1", 7.0)])
    b.s["report_minutes"] = 1
    b.r["last_report"] = time.time() - 120
    b.maybe_periodic_report()
    assert tg.sent and "Отчёт" in tg.sent[0]
