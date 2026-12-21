"""Основная логика: проверка цен, уведомления, команды из Telegram."""
from __future__ import annotations

import time
from datetime import datetime, timedelta, timezone

from .funpay import FunPayError, Lot, fetch_lots
from .state import save_state
from .telegram import Telegram, TelegramError

MIN_INTERVAL = 15

COMMANDS = [
    ("status", "Статус бота и текущая минимальная цена"),
    ("check", "Проверить цены прямо сейчас"),
    ("top", "Самые дешёвые лоты сейчас"),
    ("setprice", "Изменить порог цены: /setprice 0.5"),
    ("interval", "Как часто проверять (сек): /interval 60"),
    ("pause", "Поставить проверки на паузу"),
    ("resume", "Возобновить проверки"),
    ("urls", "Список отслеживаемых страниц"),
    ("addurl", "Добавить страницу категории FunPay"),
    ("delurl", "Удалить страницу по номеру"),
    ("mode", "Режим: new (только новые) или all (каждый раз)"),
    ("report", "Отчёт о состоянии каждые N минут (0 = выкл)"),
    ("quiet", "Тихие часы: /quiet 23-8 или /quiet off"),
    ("maxlots", "Сколько лотов показывать в сообщении"),
    ("reset", "Забыть уже отправленные лоты"),
    ("help", "Список команд"),
]


def fmt_price(value: float | None) -> str:
    return "—" if value is None else f"{value:g} ₽"


def fmt_ago(ts: float) -> str:
    if not ts:
        return "ещё не было"
    secs = int(time.time() - ts)
    if secs < 60:
        return f"{secs} сек назад"
    if secs < 3600:
        return f"{secs // 60} мин назад"
    return f"{secs // 3600} ч {secs % 3600 // 60} мин назад"


class Bot:
    def __init__(self, tg: Telegram, state: dict, state_path: str | None = None):
        self.tg = tg
        self.state = state
        self.state_path = state_path
        self.force_check = False

    # ---------- утилиты ----------
    @property
    def s(self) -> dict:
        return self.state["settings"]

    @property
    def r(self) -> dict:
        return self.state["runtime"]

    def save(self) -> None:
        if self.state_path:
            save_state(self.state, self.state_path)
        else:
            save_state(self.state)

    def safe_send(self, text: str, chat_id: str | None = None) -> None:
        try:
            self.tg.send(text, chat_id)
        except TelegramError as exc:
            print(f"[telegram] не удалось отправить сообщение: {exc}", flush=True)

    def in_quiet_hours(self) -> bool:
        quiet = self.s.get("quiet")
        if not quiet:
            return False
        start, end = (int(x) for x in quiet.split("-"))
        now = datetime.now(timezone(timedelta(hours=self.s["tz_offset"]))).hour
        if start <= end:
            return start <= now < end
        return now >= start or now < end

    # ---------- проверка цен ----------
    def check_once(self, manual: bool = False) -> str | None:
        """Один проход по всем страницам. Возвращает текст ошибки, если была."""
        r, s = self.r, self.s
        r["last_check"] = time.time()
        r["checks"] += 1
        if not s["urls"]:
            r["last_error"] = "Не добавлено ни одной страницы. Используйте /addurl <ссылка>"
            self._maybe_report_error(r["last_error"], manual)
            return r["last_error"]

        found: list[tuple[str, Lot]] = []
        errors: list[str] = []
        current_keys: set[str] = set()
        for url in s["urls"]:
            try:
                lots = fetch_lots(url)
            except FunPayError as exc:
                errors.append(f"{url}\n{exc}")
                continue
            r["min_prices"][url] = min(l.price for l in lots)
            for lot in lots:
                current_keys.add(lot.key)
                if lot.price > s["target_price"]:
                    continue
                prev = r["seen"].get(lot.key)
                is_new = prev is None or lot.price < prev
                if is_new or s["notify_mode"] == "all":
                    found.append((url, lot))
                r["seen"][lot.key] = lot.price

        # забываем лоты, которых уже нет на странице (если все страницы отдали данные)
        if not errors:
            r["seen"] = {k: v for k, v in r["seen"].items() if k in current_keys}

        if errors:
            r["errors"] += 1
            r["last_error"] = "\n".join(errors)
            self._maybe_report_error(r["last_error"], manual)
        else:
            r["last_error"] = None
            r["last_ok"] = time.time()

        if found:
            found.sort(key=lambda x: x[1].price)
            r["found_total"] += len(found)
            if self.in_quiet_hours() and not manual:
                r["pending_quiet"] += len(found)
            else:
                self._notify(found)
        elif manual:
            mins = [v for v in r["min_prices"].values()]
            low = min(mins) if mins else None
            self.safe_send(
                f"Проверка завершена. Лотов до {s['target_price']:g} ₽ нет. "
                f"Минимальная цена сейчас: {fmt_price(low)}."
                + (f"\n\n⚠️ Были ошибки:\n{r['last_error']}" if errors else "")
            )
        self.save()
        return r["last_error"]

    def _notify(self, found: list[tuple[str, Lot]]) -> None:
        s, r = self.s, self.r
        lines = [f"🔔 Найдено лотов до {s['target_price']:g} ₽: {len(found)}\n"]
        for _, lot in found[: s["max_lots"]]:
            lines.append(
                f"{lot.seller} | Наличие: {lot.amount} | {lot.price:g} ₽\n{lot.link}\n"
            )
        if len(found) > s["max_lots"]:
            lines.append(f"…и ещё {len(found) - s['max_lots']} (см. /top)")
        if r["pending_quiet"]:
            lines.append(f"Пропущено в тихие часы: {r['pending_quiet']}")
            r["pending_quiet"] = 0
        self.safe_send("\n".join(lines))

    def _maybe_report_error(self, error: str, manual: bool) -> None:
        r = self.r
        if manual:
            self.safe_send(f"⚠️ Ошибка проверки:\n{error}")
            return
        # не спамим: одну и ту же ошибку повторяем не чаще раза в час
        if time.time() - r["last_error_sent"] > 3600:
            r["last_error_sent"] = time.time()
            self.safe_send(f"⚠️ Ошибка проверки:\n{error}")

    # ---------- команды ----------
    def status_text(self) -> str:
        s, r = self.s, self.r
        state = "⏸ на паузе" if s["paused"] else "✅ работает"
        lines = [
            f"Бот: {state}",
            f"Порог цены: {s['target_price']:g} ₽",
            f"Интервал: {s['interval']} сек",
            f"Режим уведомлений: {s['notify_mode']}",
            f"Тихие часы: {s['quiet'] or 'выкл'} (UTC{s['tz_offset']:+d})",
            f"Отчёт о состоянии: "
            + (f"каждые {s['report_minutes']} мин" if s["report_minutes"] else "выкл"),
            f"Последняя проверка: {fmt_ago(r['last_check'])}",
            f"Последняя успешная: {fmt_ago(r['last_ok'])}",
            f"Проверок: {r['checks']} | ошибок: {r['errors']} | найдено лотов: {r['found_total']}",
        ]
        if r["last_error"]:
            lines.append(f"⚠️ Последняя ошибка: {r['last_error']}")
        lines.append("\nСтраницы:")
        if s["urls"]:
            for i, url in enumerate(s["urls"], 1):
                lines.append(f"{i}. {url} — мин. {fmt_price(r['min_prices'].get(url))}")
        else:
            lines.append("нет, добавьте через /addurl <ссылка>")
        return "\n".join(lines)

    def top_text(self, n: int) -> str:
        lots: list[Lot] = []
        errors = []
        for url in self.s["urls"]:
            try:
                lots += fetch_lots(url)
            except FunPayError as exc:
                errors.append(str(exc))
        if not lots:
            return "Лоты не получены." + ("\n" + "\n".join(errors) if errors else "")
        lots.sort(key=lambda l: l.price)
        out = [f"Самые дешёвые лоты ({min(n, len(lots))}):\n"]
        for lot in lots[:n]:
            out.append(f"{lot.seller} | Наличие: {lot.amount} | {lot.price:g} ₽\n{lot.link}\n")
        return "\n".join(out)

    def handle_command(self, text: str, chat_id: str) -> None:
        parts = text.strip().split()
        cmd = parts[0].lstrip("/").split("@")[0].lower()
        args = parts[1:]
        s = self.s
        reply = lambda t: self.safe_send(t, chat_id)  # noqa: E731

        if cmd in ("start", "help"):
            reply(
                "Бот следит за ценами на FunPay.\n\n"
                + "\n".join(f"/{c} — {d}" for c, d in COMMANDS)
            )
        elif cmd == "status":
            reply(self.status_text())
        elif cmd == "check":
            reply("Проверяю…")
            self.force_check = True
        elif cmd == "top":
            n = int(args[0]) if args and args[0].isdigit() else 5
            reply(self.top_text(max(1, min(n, 20))))
        elif cmd == "setprice":
            try:
                value = float(args[0].replace(",", "."))
                if value <= 0:
                    raise ValueError
            except (IndexError, ValueError):
                return reply("Использование: /setprice 0.5")
            s["target_price"] = value
            self.r["seen"] = {}
            reply(f"Порог цены: {value:g} ₽ ✅")
        elif cmd == "interval":
            try:
                value = int(args[0])
                if value < MIN_INTERVAL:
                    raise ValueError
            except (IndexError, ValueError):
                return reply(f"Использование: /interval 60 (минимум {MIN_INTERVAL} сек)")
            s["interval"] = value
            reply(f"Интервал проверки: {value} сек ✅")
        elif cmd == "pause":
            s["paused"] = True
            reply("⏸ Проверки на паузе. Вернуть: /resume")
        elif cmd == "resume":
            s["paused"] = False
            self.force_check = True
            reply("▶️ Проверки возобновлены")
        elif cmd == "urls":
            reply(
                "\n".join(f"{i}. {u}" for i, u in enumerate(s["urls"], 1))
                or "Список пуст. Добавьте: /addurl https://funpay.com/lots/123/"
            )
        elif cmd == "addurl":
            if not args or not args[0].startswith("https://funpay.com/"):
                return reply("Использование: /addurl https://funpay.com/lots/123/")
            if args[0] in s["urls"]:
                return reply("Эта страница уже добавлена")
            s["urls"].append(args[0])
            self.force_check = True
            reply(f"Добавлено ✅ Сейчас проверю.\nВсего страниц: {len(s['urls'])}")
        elif cmd == "delurl":
            try:
                removed = s["urls"].pop(int(args[0]) - 1)
            except (IndexError, ValueError):
                return reply("Использование: /delurl 1 (номер из /urls)")
            self.r["min_prices"].pop(removed, None)
            reply(f"Удалено: {removed}")
        elif cmd == "mode":
            if not args or args[0] not in ("new", "all"):
                return reply(
                    "Использование: /mode new — только новые/подешевевшие лоты, "
                    "/mode all — каждую проверку"
                )
            s["notify_mode"] = args[0]
            reply(f"Режим: {args[0]} ✅")
        elif cmd == "report":
            try:
                value = int(args[0])
                if value < 0:
                    raise ValueError
            except (IndexError, ValueError):
                return reply("Использование: /report 60 (минут, 0 = выкл)")
            s["report_minutes"] = value
            self.r["last_report"] = time.time()
            reply("Отчёты выключены ✅" if value == 0 else f"Отчёт каждые {value} мин ✅")
        elif cmd == "quiet":
            if args and args[0].lower() in ("off", "выкл"):
                s["quiet"] = None
                return reply("Тихие часы выключены ✅")
            try:
                start, end = (int(x) for x in args[0].split("-"))
                if not (0 <= start <= 23 and 0 <= end <= 23) or start == end:
                    raise ValueError
            except (IndexError, ValueError):
                return reply("Использование: /quiet 23-8 или /quiet off")
            s["quiet"] = f"{start}-{end}"
            reply(f"Тихие часы: {start}:00–{end}:00 (UTC{s['tz_offset']:+d}) ✅")
        elif cmd == "maxlots":
            try:
                value = int(args[0])
                if not 1 <= value <= 20:
                    raise ValueError
            except (IndexError, ValueError):
                return reply("Использование: /maxlots 5 (от 1 до 20)")
            s["max_lots"] = value
            reply(f"Лотов в сообщении: {value} ✅")
        elif cmd == "reset":
            self.r["seen"] = {}
            reply("Список отправленных лотов очищен ✅")
        else:
            reply("Неизвестная команда. Список: /help")
        self.save()

    def process_updates(self, updates: list[dict]) -> None:
        for upd in updates:
            self.r["offset"] = upd["update_id"] + 1
            msg = upd.get("message") or {}
            text = msg.get("text", "")
            chat_id = str(msg.get("chat", {}).get("id", ""))
            if not text.startswith("/"):
                continue
            if chat_id != self.tg.chat_id:  # чужим не отвечаем
                continue
            try:
                self.handle_command(text, chat_id)
            except Exception as exc:  # команда не должна ронять бота
                self.safe_send(f"Ошибка команды: {exc}", chat_id)
        self.save()

    # ---------- главный цикл ----------
    def maybe_periodic_report(self) -> None:
        minutes = self.s["report_minutes"]
        if minutes and time.time() - self.r["last_report"] >= minutes * 60:
            self.r["last_report"] = time.time()
            self.safe_send("📊 Отчёт\n\n" + self.status_text())
            self.save()

    def run(self, run_seconds: int) -> None:
        try:
            self.tg.set_commands(COMMANDS)
        except TelegramError as exc:
            print(f"[telegram] setMyCommands: {exc}", flush=True)
        deadline = time.time() + run_seconds
        while time.time() < deadline:
            wait = int(max(1, min(20, deadline - time.time())))
            try:
                updates = self.tg.get_updates(self.r["offset"], wait)
            except TelegramError as exc:
                print(f"[telegram] getUpdates: {exc}", flush=True)
                time.sleep(5)
                updates = []
            if updates:
                self.process_updates(updates)

            due = time.time() - self.r["last_check"] >= self.s["interval"]
            if self.force_check or (due and not self.s["paused"]):
                manual = self.force_check
                self.force_check = False
                self.check_once(manual=manual)
            self.maybe_periodic_report()
        self.save()
