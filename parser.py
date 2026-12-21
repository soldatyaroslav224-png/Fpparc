import os
import requests
from bs4 import BeautifulSoup

URL = "https://funpay.com"
TARGET_PRICE = 0.41

headers = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Accept-Language": "ru-RU,ru;q=0.9",
    "Cookie": "cy=rub; locale=ru",
}

resp = requests.get(URL, headers=headers, timeout=15)
soup = BeautifulSoup(resp.text, "html.parser")

items = soup.select("a.tc-item")
found = list()
all_prices = list()

for item in items:
    price_el = item.select_one(".tc-price")
    if not price_el:
        continue
    raw_price = "".join(ch for ch in price_el.text if ch.isdigit() or ch == ".")
    if not raw_price:
        continue
    price_val = float(raw_price)
    all_prices.append(price_val)
    if price_val <= TARGET_PRICE:
        seller_el = item.select_one(".media-user-name")
        amount_el = item.select_one(".tc-amount")
        seller = seller_el.text.strip() if seller_el else "Продавец"
        amount = amount_el.text.strip() if amount_el else "?"
        link = item.get("href", URL)
        found.append(f"{seller} | Наличие: {amount} | {price_val} ₽\n{link}")

if found:
    text = f"Найдены лоты до {TARGET_PRICE} ₽:\n\n" + "\n\n".join(found[:5])
elif not items:
    text = f"Ошибка: FunPay вернул пустую страницу (код {resp.status_code}), сработала защита от ботов."
else:
    min_p = min(all_prices) if all_prices else 0
    text = f"Проверка прошла: просмотрено {len(items)} лотов, мин. цена сейчас {min_p} ₽ (порог {TARGET_PRICE} ₽)."

tg_url = "https://" + "api.telegram.org/bot" + os.environ["TG_TOKEN"] + "/sendMessage"
requests.post(
    tg_url,
    data={"chat_id": os.environ["TG_CHAT_ID"], "text": text},
    timeout=15,
)
