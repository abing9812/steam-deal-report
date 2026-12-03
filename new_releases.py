"""近期新作：熱門新作、新開放搶先體驗（EA）、叫好不叫座。

資料來自 Steam 搜尋頁依上架日排序（只含遊戲本體），評價用官方 API 的全語言統計。
- 熱門新作／新開放 EA：該區熱銷清單中，N 天內上架的遊戲，依評論數排序
- 叫好不叫座：N 天內上架的所有遊戲中，全球好評率高但評論數少的
全部新作的清單各區相同，只抓一次（最花時間）；熱銷清單與價格每區各抓。
"""
import re
import time
from datetime import date

from bs4 import BeautifulSoup

import steam

EARLY_ACCESS_TAG = "493"
DATE_RE = re.compile(r"(\d{4}) 年 (\d{1,2}) 月 (\d{1,2}) 日")


def fetch_recent(session, days=30, topsellers=False, delay=1.0, max_pages=80, cc="TW", lang="tchinese"):
    """依上架日新到舊抓遊戲，直到超過 days 天。topsellers=True 只看熱銷清單裡的。
    還沒上架（預購）和日期不完整（例如只寫月份）的會略過。"""
    today = date.today()
    items = []
    for page in range(max_pages):
        params = {"sort_by": "Released_DESC", "category1": 998, "infinite": 1,
                  "start": page * steam.PAGE_SIZE, "count": steam.PAGE_SIZE, "cc": cc, "l": lang}
        if topsellers:
            params["filter"] = "topsellers"
        resp = _get_with_retry(session, steam.SEARCH_URL, params)
        rows = BeautifulSoup(resp.json()["results_html"], "html.parser").select("a.search_result_row")
        if not rows:
            break
        oldest = today
        for row in rows:
            item = _parse_row(row, today)
            if item is None:
                continue
            oldest = min(oldest, item["_released"])
            if 0 <= item["days_ago"] <= days:
                items.append(item)
        if (today - oldest).days > days:
            break
        time.sleep(delay)
    return _dedupe(items)


def _get_with_retry(session, url, params, retries=4):
    """連續抓幾十頁會被 Steam 限流（429），等一下再重試。"""
    for attempt in range(retries + 1):
        resp = session.get(url, params=params, timeout=30)
        if resp.status_code != 429 or attempt == retries:
            resp.raise_for_status()
            return resp
        wait = 30 * (attempt + 1)
        print(f"  Steam 限流，{wait} 秒後重試…")
        time.sleep(wait)


def _parse_row(row, today):
    appid = row.get("data-ds-appid", "")
    released_el = row.select_one(".search_released")
    match = DATE_RE.search(released_el.get_text()) if released_el else None
    if not appid or "," in appid or not match or row.get("data-ds-packageid") or row.get("data-ds-bundleid"):
        return None
    released = date(int(match[1]), int(match[2]), int(match[3]))

    block = row.select_one(".discount_block")
    final = block.get("data-price-final") if block else None
    discount = int(block.get("data-discount") or 0) if block else 0
    original_el = block.select_one(".discount_original_price") if block else None
    image_el = row.select_one(".search_capsule img")
    return {
        "appid": appid,
        "name": row.select_one(".title").get_text(strip=True),
        "release_date": released.isoformat(),
        "days_ago": (today - released).days,
        "early_access": EARLY_ACCESS_TAG in row.get("data-ds-tagids", "").strip("[]").split(","),
        "final_price": int(final) / 100 if final else None,
        "available": True,
        "original_price": steam._parse_price(original_el.get_text()) if original_el else None,
        "discount_pct": discount,
        "global_review_pct": None,
        "global_review_count": None,
        "url": row["href"].split("?")[0],
        "image": image_el["src"] if image_el else "",
        "_released": released,
    }


def _dedupe(items):
    seen = {}
    for item in items:
        seen.setdefault(item["appid"], item)
    return list(seen.values())


def collect_all(session, days=30, delay=1.0):
    """N 天內上架的全部遊戲（各區共用），已補上全球評價。"""
    items = fetch_recent(session, days, delay=delay)
    _add_reviews(session, items)
    return items


def collect_popular(session, region, all_recent, days=30, delay=1.0):
    """該區熱銷清單中 N 天內上架的遊戲；評價沿用 all_recent 查過的。"""
    popular = fetch_recent(session, days, topsellers=True, delay=delay, cc=region["cc"])
    by_id = {i["appid"]: i for i in all_recent}
    _add_reviews(session, [i for i in popular if i["appid"] not in by_id])
    return [by_id.get(i["appid"], i) for i in popular]


def localize(session, items, region):
    """複製一份並換成該區價格（各區共用同一批遊戲資料，不能直接改）。"""
    info = steam.fetch_store_info(session, [i["appid"] for i in items], region["cc"], region["lang"])
    result = []
    for item in items:
        data = info.get(item["appid"]) or {"final": None, "original": None, "discount": 0, "available": False}
        result.append({**item, "final_price": data["final"], "original_price": data["original"],
                       "discount_pct": data["discount"], "available": data["available"]})
    return result


def _add_reviews(session, items):
    reviews = steam.fetch_global_reviews_batch(session, [i["appid"] for i in items])
    for item in items:
        review = reviews.get(item["appid"])
        if review:
            item["global_review_pct"], item["global_review_count"] = review


def select(popular, all_recent, popular_limit=30, ea_limit=20,
           gem_min_review=90, gem_min_reviews=50, gem_max_reviews=1000, gem_limit=30):
    """回傳 (熱門新作, 新開放 EA, 叫好不叫座)。熱門兩份依全球評論數排序；
    叫好不叫座依好評率、再依評論數排序。"""
    by_count = lambda i: -(i["global_review_count"] or 0)
    hot = sorted((i for i in popular if not i["early_access"]), key=by_count)[:popular_limit]
    ea = sorted((i for i in popular if i["early_access"]), key=by_count)[:ea_limit]

    shown = {i["appid"] for i in hot + ea}
    gems = [
        i for i in all_recent
        if i["appid"] not in shown
        and (i["global_review_pct"] or 0) >= gem_min_review
        and gem_min_reviews <= (i["global_review_count"] or 0) <= gem_max_reviews
    ]
    gems.sort(key=lambda i: (-i["global_review_pct"], -i["global_review_count"]))
    return hot, ea, gems[:gem_limit]


def csv_rows(items):
    return [{k: v for k, v in i.items() if not k.startswith("_")} for i in items]
