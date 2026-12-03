"""把抓到的資料整理成寫腳本用的 Markdown 報告。region 決定標題與幣別。"""
import itad
from regions import money


def select_steam_picks(items, top_n=10, min_discount=50, min_review=85, min_reviews=200, picks_n=15):
    """回傳 (熱銷前 N 名, 好評大折扣精選)，兩份清單不重複。評價門檻使用該區語言玩家的評論統計。"""
    top = items[:top_n]
    taken = {id(i) for i in top}
    picks = [
        i for i in items
        if id(i) not in taken
        and i["discount_pct"] >= min_discount
        and (i["review_pct"] or 0) >= min_review
        and i["review_count"] >= min_reviews
    ]
    picks.sort(key=lambda i: (-i["discount_pct"], -i["review_count"]))
    return top, picks[:picks_n]


def select_history_lows(items, min_review=50, min_reviews=500):
    """史低（含平史低）且全球好評率 >= min_review、評論數 > min_reviews，不限折扣。
    新史低排前面，再依評論數排序。"""
    picks = [
        i for i in items
        if i["low_type"]
        and (i["global_review_pct"] or 0) >= min_review
        and (i["global_review_count"] or 0) > min_reviews
    ]
    return sorted(picks, key=lambda i: (i["low_type"] != itad.NEW_LOW, -i["global_review_count"]))


def build(date, region, free_games, steam_top, steam_picks, steam_lows, errors, low_limit=30, top_n=10):
    """steam_lows 為 None 表示沒有 ITAD key，未查史低。史低表格列出前 low_limit 款。"""
    lines = [f"# 遊戲特價整理 {date}（{region['label']}）", ""]

    if errors:
        lines += ["> ⚠️ 以下來源抓取失敗：", ""]
        lines += [f"> - {name}：{err}" for name, err in errors]
        lines.append("")

    for status, heading in (("current", "Epic 本週免費"), ("upcoming", "Epic 下週免費")):
        games = [g for g in free_games if g["status"] == status]
        lines += [f"## {heading}", ""]
        if not games:
            lines += ["（無資料）", ""]
            continue
        for g in games:
            lines.append(f"- **[{_md(g['title'])}]({g['url']})**（原價 {money(region, g['original_price'])}）"
                         f"｜{g['start']} ~ {g['end']}")
        lines.append("")

    if steam_lows is None:
        lines += ["## Steam 史低特價", "", "（未設定 ITAD API key，略過史低查詢）", ""]
    else:
        lines += _steam_history_low_table(region, steam_lows, low_limit)

    lines += _steam_table(region, f"Steam 熱銷特價 Top {top_n}", steam_top)
    lines += _steam_table(region, "Steam 好評大折扣精選", steam_picks)
    return "\n".join(lines)


def build_new_releases(region, hot, ea, gems, days):
    """近期新作三個區塊，接在特價報告後面。"""
    lines = [f"# 近期新作（{days} 天內上架）", ""]
    label = region["label"]
    lines += _new_table(region, "熱門新作", hot, f"Steam {label}熱銷清單中的新作（不含搶先體驗），依全球評論數排序。")
    lines += _new_table(region, "新開放搶先體驗（EA）", ea,
                        f"Steam {label}熱銷清單中，近期開放搶先體驗的遊戲，依全球評論數排序。")
    lines += _new_table(region, "叫好不叫座", gems, "近期上架、全球好評率高但評論數少（玩的人還不多）的遊戲。")
    return "\n".join(lines)


def _new_table(region, heading, items, note):
    lines = [f"## {heading}", "", note, ""]
    if not items:
        return lines + ["（無符合條件的遊戲）", ""]
    lines += ["| 上架日 | 遊戲 | 價格 | 全球評價 |", "|---|---|---|---|"]
    for i in items:
        name = f"[{_md(i['name'])}]({i['url']})" + ("（EA）" if i["early_access"] else "")
        review = (f"{i['global_review_pct']}%（{i['global_review_count']:,} 篇）"
                  if i["global_review_count"] else "尚無評價")
        lines.append(f"| {i['release_date']} | {name} | {_new_price(region, i)} | {review} |")
    return lines + [""]


def _new_price(region, item):
    if not item["available"]:
        return "此區未販售"
    if not item["final_price"]:
        return "免費"
    price = money(region, item["final_price"])
    return f"{price}（-{item['discount_pct']}%）" if item["discount_pct"] else price


def _steam_table(region, heading, items):
    lines = [f"## {heading}", ""]
    if not items:
        return lines + ["（無資料）", ""]
    scope = region["review_scope"]
    header = f"評價（{scope} / 全球）" if scope != "全球" else "全球評價"
    lines += [f"| # | 遊戲 | 折扣 | 原價 → 特價 | {header} | 截止 |", "|---|---|---|---|---|---|"]
    for i in items:
        review = f"{i['review_pct']}%（{i['review_count']:,} 篇）" if i["review_pct"] is not None else "—"
        if scope != "全球" and i["global_review_pct"] is not None:
            review += f" / {i['global_review_pct']}%（{i['global_review_count']:,} 篇）"
        lines.append(f"| {i['rank']} | [{_md(i['name'])}]({i['url']}) | -{i['discount_pct']}% "
                     f"| {money(region, i['original_price'])} → {money(region, i['final_price'])} "
                     f"| {review} | {i['sale_end'] or '—'} |")
    return lines + [""]


def _steam_history_low_table(region, items, limit):
    lines = ["## Steam 史低特價（含平史低）", ""]
    if not items:
        return lines + ["（無符合條件的遊戲）", ""]
    new = sum(i["low_type"] == itad.NEW_LOW for i in items)
    summary = f"共 {len(items)} 款（新史低 {new}、平史低 {len(items) - new}）"
    if len(items) > limit:
        summary += f"，以下列出前 {limit} 款，完整清單見 `steam_history_lows.csv`"
    lines += [summary, ""]
    lines += ["| 類型 | 熱銷 # | 遊戲 | 折扣 | 原價 → 特價 | 全球評價 | 截止 |", "|---|---|---|---|---|---|---|"]
    for i in items[:limit]:
        lines.append(f"| {_low_label(i)} | {i['rank']} | [{_md(i['name'])}]({i['url']}) | -{i['discount_pct']}% "
                     f"| {money(region, i['original_price'])} → {money(region, i['final_price'])} "
                     f"| {i['global_review_pct']}%（{i['global_review_count']:,} 篇） | {i['sale_end'] or '—'} |")
    return lines + [""]


def _low_label(item):
    return f"**{item['low_type']}**" if item["low_type"] == itad.NEW_LOW else item["low_type"]


def _md(text):
    return text.replace("|", "\\|").replace("[", "\\[").replace("]", "\\]")
