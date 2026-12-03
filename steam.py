"""Steam 特價資料：搜尋頁（特價 + 熱銷排序）、商品頁截止日、全語言評價。"""
import json
import re
import time
from datetime import datetime, timedelta, timezone

from bs4 import BeautifulSoup

SEARCH_URL = "https://store.steampowered.com/search/results/"
APP_URL = "https://store.steampowered.com/app/{appid}/"
# 官方 API，一次可查多款；appreviews 端點在 2026-10 底開始被導回首頁，改用這個
STORE_ITEMS_URL = "https://api.steampowered.com/IStoreBrowseService/GetItems/v1"
STORE_ITEMS_BATCH = 100
# 跳過限制級遊戲的年齡驗證頁
AGE_COOKIES = {"birthtime": "0", "lastagecheckage": "1-0-1990", "wants_mature_content": "1"}

REVIEW_RE = re.compile(r"^(?P<desc>[^<]+)<br>(?P<count>[\d,]+) 篇使用者評論中有 (?P<pct>\d+)%")
# 快結束的特價只顯示 JS 倒數，截止時間是 InitDailyDealTimer 的 unix timestamp
COUNTDOWN_RE = re.compile(
    r'(?:InitDailyDealTimer\( \$DiscountCountdown, (?P<timestamp>\d+) \);[^<]*</script>)?'
    r'<p class="game_purchase_discount_countdown">(?P<text>[^<]+)<')
END_DATE_RE = re.compile(r"(\d+) 月 (\d+) 日")
TAIPEI = timezone(timedelta(hours=8))

PAGE_SIZE = 100


def fetch_specials(session, pages=2, cc="tw", lang="tchinese", delay=1.0):
    """依熱銷排序抓特價商品，每頁 100 筆。評價為該語言玩家的評論統計。"""
    items = []
    for page in range(pages):
        resp = session.get(SEARCH_URL, params={
            "specials": 1, "filter": "topsellers", "infinite": 1,
            "start": page * PAGE_SIZE, "count": PAGE_SIZE, "cc": cc, "l": lang,
        }, timeout=30)
        resp.raise_for_status()
        rows = BeautifulSoup(resp.json()["results_html"], "html.parser").select("a.search_result_row")
        if not rows:
            break
        for row in rows:
            item = _parse_row(row)
            if item:
                item["rank"] = len(items) + 1
                items.append(item)
        time.sleep(delay)
    return items


def _parse_row(row):
    block = row.select_one(".discount_block")
    if block is None:
        return None
    discount = int(block.get("data-discount") or 0) or int(block.get("data-bundlediscount") or 0)
    if not discount:
        return None

    original_el = block.select_one(".discount_original_price")
    review_el = row.select_one(".search_review_summary")
    review = REVIEW_RE.match(review_el["data-tooltip-html"]) if review_el else None
    released_el = row.select_one(".search_released")
    image_el = row.select_one(".search_capsule img")

    if row.get("data-ds-bundleid"):
        kind = "bundle"
    elif row.get("data-ds-packageid"):
        kind = "package"
    else:
        kind = "app"

    return {
        "rank": 0,
        "type": kind,
        "appid": row.get("data-ds-appid", "") if kind == "app" else "",
        "name": row.select_one(".title").get_text(strip=True),
        "discount_pct": discount,
        "original_price": _parse_price(original_el.get_text()) if original_el else None,
        "final_price": int(block["data-price-final"]) / 100,
        "review_desc": review["desc"] if review else "",
        "review_pct": int(review["pct"]) if review else None,
        "review_count": int(review["count"].replace(",", "")) if review else 0,
        "global_review_pct": None,
        "global_review_count": None,
        "store_low": None,
        "low_type": "",
        "sale_end": "",
        "sale_end_at": "",
        "release_date": released_el.get_text(strip=True) if released_el else "",
        "url": row["href"].split("?")[0],
        "image": image_el["src"] if image_el else "",
    }


def _parse_price(text):
    digits = re.sub(r"[^\d.]", "", text)
    return float(digits) if digits else None


def add_sale_end(session, item, cc="tw", lang="tchinese"):
    """從商品頁補上特價截止日（每款一個請求，只對報告會列出的遊戲使用）。"""
    if item["type"] != "app" or not item["appid"]:
        return
    page = session.get(APP_URL.format(appid=item["appid"]), params={"cc": cc, "l": lang},
                       cookies=AGE_COOKIES, timeout=30)
    match = COUNTDOWN_RE.search(page.text)
    if match and match["timestamp"]:
        end = datetime.fromtimestamp(int(match["timestamp"]), TAIPEI)
        item["sale_end"] = f"{end.month}/{end.day} {end:%H:%M}"
        item["sale_end_at"] = end.isoformat()
    elif match:
        text = match["text"].strip()
        date = END_DATE_RE.search(text)
        item["sale_end"] = f"{date[1]}/{date[2]}" if date else text
        if date:
            # 只有日期沒有時間，以當天結束計算；跨年時（例如 12 月看到 1 月）年份 +1
            today = datetime.now(TAIPEI)
            month, day = int(date[1]), int(date[2])
            year = today.year + 1 if month < today.month - 6 else today.year
            item["sale_end_at"] = datetime(year, month, day, 23, 59, tzinfo=TAIPEI).isoformat()


def fetch_store_info(session, appids, cc="TW", lang="tchinese"):
    """官方 API 批次查詢，回傳 {appid(str): {...}}：
    local / global：(好評率, 評論數) 或 None（local 是該語言玩家；評論太少時 Steam 不分語言，改用 global）
    sale_end_ts：特價截止 unix 時間；final / original / discount：該區價格；available：該區有沒有在賣。"""
    result = {}
    appids = list(dict.fromkeys(str(a) for a in appids if a))
    for start in range(0, len(appids), STORE_ITEMS_BATCH):
        chunk = appids[start:start + STORE_ITEMS_BATCH]
        request = {
            "ids": [{"appid": int(a)} for a in chunk],
            "context": {"language": lang, "country_code": cc},
            "data_request": {"include_reviews": True},
        }
        resp = session.get(STORE_ITEMS_URL, params={"input_json": json.dumps(request)}, timeout=60)
        resp.raise_for_status()
        for store_item in resp.json().get("response", {}).get("store_items", []):
            reviews = store_item.get("reviews") or {}
            glob = _review(reviews.get("summary_filtered"))
            purchase = store_item.get("best_purchase_option") or {}
            ends = [int(d["discount_end_date"]) for d in purchase.get("active_discounts") or []
                    if d.get("discount_end_date")]
            final = purchase.get("final_price_in_cents")
            result[str(store_item.get("appid") or store_item.get("id"))] = {
                "local": _review(reviews.get("summary_language_specific")) or glob,
                "global": glob,
                "sale_end_ts": min(ends) if ends else None,
                "final": int(final) / 100 if final is not None else (0.0 if store_item.get("is_free") else None),
                "original": int(purchase["original_price_in_cents"]) / 100
                if purchase.get("original_price_in_cents") else None,
                "discount": purchase.get("discount_pct") or 0,
                "available": final is not None or bool(store_item.get("is_free")),
            }
    return result


def _review(summary):
    count = (summary or {}).get("review_count") or 0
    return (summary.get("percent_positive", 0), count) if count else None


def add_store_info(session, items, region):
    """補上該區評價、全球評價與特價截止日（UTC+8）。美區的「當地評價」用全球評價。"""
    apps = [i for i in items if i["type"] == "app" and i["appid"]]
    info = fetch_store_info(session, [i["appid"] for i in apps], region["cc"], region["lang"])
    for item in apps:
        data = info.get(item["appid"])
        if not data:
            continue
        local = data["global"] if region.get("global_reviews") else data["local"]
        if local:
            item["review_pct"], item["review_count"] = local
        if data["global"]:
            item["global_review_pct"], item["global_review_count"] = data["global"]
        if data["sale_end_ts"] and not item["sale_end"]:
            end = datetime.fromtimestamp(data["sale_end_ts"], TAIPEI)
            item["sale_end"] = f"{end.month}/{end.day} {end:%H:%M}"
            item["sale_end_at"] = end.isoformat()


def fetch_global_reviews_batch(session, appids):
    """全語言評價，回傳 {appid(str): (好評率, 評論數) 或 None}。"""
    return {appid: data["global"] for appid, data in fetch_store_info(session, appids).items()}


def fetch_global_reviews(session, appid):
    """全語言評價，回傳 (好評率, 評論數) 或 None。"""
    return fetch_global_reviews_batch(session, [appid]).get(str(appid))
