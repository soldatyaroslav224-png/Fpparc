import os
import requests
from bs4 import BeautifulSoup

URL = "https://funpay.com"
TARGET_PRICE = 500.0

headers = {
    "User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15"
}

resp = requests.get(URL, headers=headers, timeout=15)
soup = BeautifulSoup(resp.text, "html.parser")

found = list()
for item in soup.select(".tc-item"):
    title_el = item.select_one(".tc-desc-text")
    price_el = item.select_one(".tc-price")
    if not title_el or not price_el:
        continue
    raw_price = "".join(ch for ch in price_el.text if ch.isdigit() or ch == ".")
    if raw_price and float(raw_price) <= TARGET_PRICE:
        link = item.get("href", URL)
        found.append(f"{title_el.text.strip()} — {raw_price} ₽\n{link}")

if found:
    text = "Найдены лоты ниже порога:\n\n" + "\n\n".join(found[:5])
    tg_url = "https://" + "api.telegram.org/bot" + os.environ["TG_TOKEN"] + "/sendMessage"
    requests.post(
        tg_url,
        data={"chat_id": os.environ["TG_CHAT_ID"], "text": text},
        timeout=15,
    )
