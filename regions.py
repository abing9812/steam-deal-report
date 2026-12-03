"""報告可選的地區。報告文字一律繁體中文，地區只影響價格、熱銷排行、史低與評價語言。"""

REGIONS = {
    "tw": {
        "label": "繁體中文區", "cc": "TW", "lang": "tchinese", "review_scope": "繁中",
        "currency": "NT$", "decimals": 0, "price_steps": [100, 300, 500],
    },
    "cn": {
        "label": "簡體中文區", "cc": "CN", "lang": "schinese", "review_scope": "簡中",
        "currency": "¥", "decimals": 2, "price_steps": [20, 50, 100],
    },
    "us": {
        # 「全球」：美區價格與排行，評價看全語言
        "label": "美區（全球）", "cc": "US", "lang": "english", "review_scope": "全球", "global_reviews": True,
        "currency": "$", "decimals": 2, "price_steps": [5, 10, 20],
    },
}


def get(region_id):
    return {"id": region_id, **REGIONS[region_id]}


def money(region, amount):
    if amount is None:
        return "—"
    return f"{region['currency']} {amount:,.{region['decimals']}f}"
