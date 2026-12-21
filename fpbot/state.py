"""Настройки и состояние бота. Хранятся в state.json (коммитится workflow-ом)."""
from __future__ import annotations

import copy
import json
import os
import tempfile
from typing import Any

STATE_FILE = os.environ.get("STATE_FILE", "state.json")

DEFAULT_STATE: dict[str, Any] = {
    "settings": {
        "target_price": 0.41,   # порог цены, ₽
        "urls": [],             # страницы категорий FunPay (https://funpay.com/lots/...)
        "interval": 60,         # как часто проверять, секунд
        "paused": False,        # пауза проверок
        "notify_mode": "new",   # new = только новые/подешевевшие, all = каждый раз
        "report_minutes": 0,    # периодический отчёт о состоянии, минут (0 = выкл)
        "quiet": None,          # тихие часы, например "23-8" (уведомления о лотах не шлём)
        "tz_offset": 3,         # часовой пояс для тихих часов (Минск = +3)
        "max_lots": 5,          # сколько лотов показывать в сообщении
    },
    "runtime": {
        "offset": 0,            # offset getUpdates
        "last_check": 0.0,
        "last_ok": 0.0,
        "last_error": None,
        "last_error_sent": 0.0,
        "last_report": 0.0,
        "checks": 0,
        "errors": 0,
        "found_total": 0,
        "min_prices": {},       # url -> последняя минимальная цена
        "seen": {},             # ключ лота -> цена, о которой уже сообщали
        "pending_quiet": 0,     # сколько находок пропущено в тихие часы
    },
}


def _merge(base: dict, extra: dict) -> dict:
    out = copy.deepcopy(base)
    for key, value in extra.items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _merge(out[key], value)
        else:
            out[key] = value
    return out


def load_state(path: str = STATE_FILE) -> dict:
    try:
        with open(path, encoding="utf-8") as fh:
            return _merge(DEFAULT_STATE, json.load(fh))
    except (FileNotFoundError, json.JSONDecodeError):
        return copy.deepcopy(DEFAULT_STATE)


def save_state(state: dict, path: str = STATE_FILE) -> None:
    directory = os.path.dirname(os.path.abspath(path))
    fd, tmp = tempfile.mkstemp(dir=directory, suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump(state, fh, ensure_ascii=False, indent=2, sort_keys=True)
        fh.write("\n")
    os.replace(tmp, path)
