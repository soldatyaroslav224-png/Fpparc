import os
import requests
from bs4 import BeautifulSoup

URL = "https://funpay.com/chips/140/"
TARGET_PRICE = 0.41

headers = {
    "User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15"
}

resp = requests.get(URL, headers=headers, timeout=15)
soup = BeautifulSoup(resp.text, "html.parser")

found = list()
for item in soup.select("a.tc-item"):
    price_el = item.select_one(".tc-price")
    if not price_el:
        continue
    raw_price = "".join(ch for ch in price_el.text if ch.isdigit() or ch == ".")
    if not raw_price or float(raw_price) > TARGET_PRICE:
        continue
    seller_el = item.select_one(".media-user-name")
    amount_el = item.select_one(".tc-amount")
    seller = seller_el.text.strip() if seller_el else "Продавец"
    amount = amount_el.text.strip() if amount_el else "?"
    link = item.get("href", URL)
    found.append(f"{seller} | Наличие: {amount} | {raw_price} ₽\n{link}")

if found:
    text = f"Голда Standoff 2 до {TARGET_PRICE} ₽:\n\n" + "\n\n".join(found[:5])
    tg_url = "https://" + "api.telegram.org/bot" + os.environ["TG_TOKEN"] + "/sendMessage"
    requests.post(
        tg_url,
        data={"chat_id": os.environ["TG_CHAT_ID"], "text": text},
        timeout=15,
    )
