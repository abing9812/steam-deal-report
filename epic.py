"""Epic 免費遊戲：官方 freeGamesPromotions 端點（不需金鑰，台幣原價）。"""
from datetime import datetime, timedelta, timezone

FREE_URL = "https://store-site-backend-static.ak.epicgames.com/freeGamesPromotions"
STORE_URL = "https://store.epicgames.com/zh-Hant/p/{slug}"
FREE_PAGE_URL = "https://store.epicgames.com/zh-Hant/free-games"

TAIPEI = timezone(timedelta(hours=8))


def fetch_free_games(session, country="TW", locale="zh-Hant"):
    """本週免費 (current) 與下週免費 (upcoming)，時間為 UTC+8。"""
    resp = session.get(FREE_URL, params={"locale": locale, "country": country}, timeout=30)
    resp.raise_for_status()
    now = datetime.now(timezone.utc)

    games = []
    for el in resp.json()["data"]["Catalog"]["searchStore"]["elements"]:
        promotions = el.get("promotions") or {}
        for status, key in (("current", "promotionalOffers"), ("upcoming", "upcomingPromotionalOffers")):
            for offer in _free_offers(promotions.get(key)):
                start, end = _parse_time(offer["startDate"]), _parse_time(offer["endDate"])
                if status == "current" and not start <= now < end:
                    continue
                price = el["price"]["totalPrice"]
                games.append({
                    "status": status,
                    "title": el["title"],
                    "original_price": price["originalPrice"] / 10 ** price["currencyInfo"]["decimals"],
                    "currency": price["currencyCode"],
                    "start": start.astimezone(TAIPEI).strftime("%Y-%m-%d %H:%M"),
                    "end": end.astimezone(TAIPEI).strftime("%Y-%m-%d %H:%M"),
                    "url": _store_url(el),
                    "image": _image(el),
                    "description": el.get("description", ""),
                })
    games.sort(key=lambda g: (g["status"] != "current", g["start"]))
    return games


def _free_offers(groups):
    for group in groups or []:
        for offer in group.get("promotionalOffers") or []:
            if offer["discountSetting"]["discountPercentage"] == 0:
                yield offer


def _parse_time(text):
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


def _store_url(el):
    slug = (el.get("productSlug") or "").removesuffix("/home")
    if not slug:
        mappings = ((el.get("catalogNs") or {}).get("mappings") or []) + (el.get("offerMappings") or [])
        slug = next((m["pageSlug"] for m in mappings if m.get("pageType") == "productHome"), "")
    return STORE_URL.format(slug=slug) if slug and slug != "[]" else FREE_PAGE_URL


def _image(el):
    images = {img["type"]: img["url"] for img in el.get("keyImages") or []}
    return images.get("OfferImageWide") or images.get("Thumbnail") or ""
