"""IsThereAnyDeal API：Steam 史低價查詢。需要免費 API key（https://isthereanydeal.com/apps/my/）。

金鑰放在環境變數 ITAD_API_KEY，或專案資料夾的 itad_key.txt。
史低判斷：目前價格 <= 該商店有紀錄以來最低價。
- 新史低：比過去更低，或這個最低價是在本次特價期間第一次出現
- 平史低：這個最低價在本次特價之前就出現過
"""
import os
import time
from datetime import datetime, timedelta
from pathlib import Path

API_URL = "https://api.isthereanydeal.com"
STEAM_SHOP_ID = 61
BATCH_SIZE = 200
KEY_FILE = Path(__file__).with_name("itad_key.txt")

NEW_LOW = "新史低"
EQUAL_LOW = "平史低"


def load_key():
    key = os.environ.get("ITAD_API_KEY", "").strip()
    if not key and KEY_FILE.exists():
        key = KEY_FILE.read_text(encoding="utf-8").strip()
    return key


def classify_low(price, store_low, low_since, deal_since):
    """回傳 新史低 / 平史低 / ""（不是史低）。low_since 是史低價第一次出現的時間。"""
    if store_low is None or price > store_low:
        return ""
    if price < store_low:
        return NEW_LOW
    if low_since and deal_since and _parse_time(low_since) < _parse_time(deal_since) - timedelta(hours=1):
        return EQUAL_LOW
    return NEW_LOW


class Client:
    def __init__(self, session, key, country="TW", delay=0.2):
        self.session = session
        self.key = key
        self.country = country
        self.delay = delay

    def steam_lows(self, appids):
        """回傳 {appid: {itad_id, store_low, low_since, deal_since}}，只看 Steam 商店本身的紀錄。"""
        ids = {}
        for chunk in _chunks([f"app/{a}" for a in dict.fromkeys(appids)]):
            ids.update(self._request("POST", f"/lookup/id/shop/{STEAM_SHOP_ID}/v1", json=chunk))
        uuid_to_appid = {uuid: shop_id.removeprefix("app/") for shop_id, uuid in ids.items() if uuid}

        lows = {}
        for chunk in _chunks(list(uuid_to_appid)):
            for game in self._request("POST", "/games/storelow/v2", json=chunk, params={"shops": STEAM_SHOP_ID}):
                for low in game["lows"]:
                    if low["shop"]["id"] == STEAM_SHOP_ID:
                        lows[game["id"]] = {"store_low": low["price"]["amount"], "low_since": low["timestamp"]}

        deal_since = {}
        for chunk in _chunks(list(uuid_to_appid)):
            for game in self._request("POST", "/games/prices/v3", json=chunk, params={"shops": STEAM_SHOP_ID}):
                for deal in game["deals"]:
                    if deal["shop"]["id"] == STEAM_SHOP_ID:
                        deal_since[game["id"]] = deal["timestamp"]

        return {
            appid: {"itad_id": uuid, **lows[uuid], "deal_since": deal_since.get(uuid)}
            for uuid, appid in uuid_to_appid.items() if uuid in lows
        }

    def _request(self, method, path, params=None, json=None):
        params = {"country": self.country, **(params or {})}
        # 金鑰放 header 而不是網址，避免出錯時被印進錯誤訊息與報告
        headers = {"ITAD-API-Key": self.key}
        for _ in range(3):
            resp = self.session.request(method, API_URL + path, params=params, json=json,
                                        headers=headers, timeout=30)
            if resp.status_code == 429:
                time.sleep(int(resp.headers.get("Retry-After", 10)))
                continue
            resp.raise_for_status()
            time.sleep(self.delay)
            return resp.json()
        resp.raise_for_status()


def _chunks(items):
    for i in range(0, len(items), BATCH_SIZE):
        yield items[i:i + BATCH_SIZE]


def _parse_time(text):
    return datetime.fromisoformat(text.replace("Z", "+00:00"))
