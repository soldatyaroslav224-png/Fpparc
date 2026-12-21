"""Загрузка и разбор страницы категории FunPay."""
from __future__ import annotations

import re
import time
from dataclasses import dataclass
from urllib.parse import parse_qs, urljoin, urlparse

import requests
from bs4 import BeautifulSoup

BASE_URL = "https://funpay.com"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml",
    "Accept-Language": "ru-RU,ru;q=0.9",
    "Cookie": "cy=rub; locale=ru",
}

_NUM_RE = re.compile(r"\d+(?:\.\d+)?")


class FunPayError(Exception):
    """Не удалось получить или разобрать страницу."""


@dataclass(frozen=True)
class Lot:
    key: str
    seller: str
    amount: str
    price: float
    link: str
    title: str = ""


def parse_price(text: str | None) -> float | None:
    """'1 234,50 ₽' -> 1234.5; None если числа нет."""
    if not text:
        return None
    cleaned = re.sub(r"[\s\u00a0\u202f]", "", text).replace(",", ".")
    match = _NUM_RE.search(cleaned)
    return float(match.group()) if match else None


def parse_lots(html: str) -> list[Lot]:
    soup = BeautifulSoup(html, "html.parser")
    lots: list[Lot] = []
    for item in soup.select("a.tc-item"):
        price_el = item.select_one(".tc-price")
        if not price_el:
            continue
        # у FunPay точная цена лежит в data-s, текст — запасной вариант
        price = parse_price(price_el.get("data-s")) or parse_price(price_el.get_text(" "))
        if price is None:
            continue
        href = item.get("href", "")
        link = urljoin(BASE_URL, href) if href else BASE_URL
        offer_id = parse_qs(urlparse(link).query).get("id", [link])[0]
        seller_el = item.select_one(".media-user-name")
        amount_el = item.select_one(".tc-amount")
        title_el = item.select_one(".tc-desc-text")
        lots.append(
            Lot(
                key=str(offer_id),
                seller=seller_el.get_text(strip=True) if seller_el else "Продавец",
                amount=amount_el.get_text(strip=True) if amount_el else "?",
                price=price,
                link=link,
                title=title_el.get_text(strip=True) if title_el else "",
            )
        )
    return lots


def fetch_lots(url: str, retries: int = 2, timeout: int = 15) -> list[Lot]:
    """Скачивает страницу категории и возвращает лоты. Бросает FunPayError."""
    if not url.startswith(BASE_URL):
        raise FunPayError(f"Ссылка должна начинаться с {BASE_URL}: {url}")
    last_exc: Exception | None = None
    for attempt in range(retries + 1):
        try:
            resp = requests.get(url, headers=HEADERS, timeout=timeout)
        except requests.RequestException as exc:
            last_exc = FunPayError(f"Сеть: {exc}")
        else:
            if resp.status_code != 200:
                last_exc = FunPayError(f"FunPay ответил кодом {resp.status_code}")
            else:
                lots = parse_lots(resp.text)
                if lots:
                    return lots
                last_exc = FunPayError(
                    "Лоты не найдены: это не страница категории (нужна ссылка вида "
                    "https://funpay.com/lots/123/) или сработала защита от ботов"
                )
        if attempt < retries:
            time.sleep(2 * (attempt + 1))
    assert last_exc is not None
    raise last_exc
