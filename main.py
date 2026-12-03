"""抓取 Steam 特價、Epic 免費遊戲與近期新作，輸出到 output/<日期>/<地區>/，網頁報告可切換地區。

用法：python main.py [--regions tw,cn,us] [--steam-pages 2] …（python main.py -h 看全部）
數值預設讀 settings.json（用 open_settings.bat 開設定頁調整），命令列參數會蓋過設定檔。
Steam 史低查詢需要 ITAD API key（環境變數 ITAD_API_KEY 或 itad_key.txt），沒有則略過。
"""
import argparse
import csv
from datetime import datetime
from pathlib import Path

import requests

import epic
import html_report
import itad
import new_releases
import regions
import report
import settings
import steam

USER_AGENT = "YT-game-deals/0.1 (personal project)"


def main():
    args = _parse_args()
    session = requests.Session()
    session.headers["User-Agent"] = USER_AGENT

    date = datetime.now().strftime("%Y-%m-%d")
    out_root = Path(args.out)
    itad_key = itad.load_key()
    if not itad_key:
        print("未設定 ITAD API key，略過史低查詢（設定方式見 README）")

    # 全部新作的清單各區相同，只抓一次
    all_recent = None
    shared_errors = []
    if args.fetch_new:
        print(f"抓取近 {args.new_days} 天上架的全部新作（各區共用）…")
        all_recent = _run("近期新作", shared_errors, new_releases.collect_all, session, args.new_days, args.delay)
        print(f"  共 {len(all_recent)} 款")

    results = []
    for region_id in args.regions:
        region = regions.get(region_id)
        print(f"\n===== {region['label']} =====")
        result = _run_region(session, region, args, itad_key, all_recent, list(shared_errors))
        _write_region(out_root / date / region_id, date, region, result, args)
        results.append(result)

    page = html_report.build(date, datetime.now().strftime("%Y-%m-%d %H:%M"), results, vars(args))
    (out_root / date / "report.html").write_text(page, encoding="utf-8")
    # 固定檔名的最新版，方便加書籤
    (out_root / "latest.html").write_text(page, encoding="utf-8")

    print()
    for r in results:
        line = f"{r['region']['label']}：Steam 特價 {len(r['steam_items'])} 筆、Epic 免費 {len(r['free_games'])} 筆"
        if r["lows"] is not None:
            line += f"、史低 {len(r['lows'])} 款"
        if r["new_hot"] is not None:
            line += f"、熱門新作 {len(r['new_hot'])}、新開放 EA {len(r['new_ea'])}、叫好不叫座 {len(r['new_gems'])} 款"
        print(line)
    print(f"輸出位置：{(out_root / date).resolve()}")
    print(f"網頁報告：{(out_root / 'latest.html').resolve()}")


def _run_region(session, region, args, itad_key, all_recent, errors):
    print("抓取 Epic 免費遊戲…")
    free_games = _run("Epic 免費遊戲", errors, epic.fetch_free_games, session, country=region["cc"])

    print("抓取 Steam 熱銷特價…")
    steam_items = _run("Steam 特價", errors, steam.fetch_specials, session,
                       pages=args.steam_pages, cc=region["cc"], delay=args.delay)
    print("補充評價與特價截止日…")
    _run("Steam 評價與截止日", errors, steam.add_store_info, session, steam_items, region)

    top, picks = report.select_steam_picks(
        steam_items, top_n=args.top_n, min_discount=args.min_discount, min_review=args.min_review,
        min_reviews=args.min_reviews, picks_n=args.picks_limit)

    lows = None
    if itad_key:
        print("查詢 Steam 史低…")
        client = itad.Client(session, itad_key, country=region["cc"], delay=0.5)
        lows = _run("Steam 史低", errors, _steam_history_lows, client, steam_items, args)

    new_hot = new_ea = new_gems = None
    if all_recent is not None:
        print(f"抓取{region['label']}熱銷清單中的新作…")
        new = _run("近期新作", errors, _new_releases, session, region, all_recent, args)
        if new:
            new_hot, new_ea, new_gems = new

    return {"region": region, "errors": errors, "free_games": free_games, "steam_items": steam_items,
            "top": top, "picks": picks, "lows": lows, "new_hot": new_hot, "new_ea": new_ea, "new_gems": new_gems}


def _write_region(out_dir, date, region, r, args):
    out_dir.mkdir(parents=True, exist_ok=True)
    _write_csv(out_dir / "steam_specials.csv", r["steam_items"])
    _write_csv(out_dir / "epic_free.csv", r["free_games"])
    _write_csv(out_dir / "steam_history_lows.csv", r["lows"] or [])
    for name, key in (("new_hot", "new_hot"), ("new_early_access", "new_ea"), ("new_hidden_gems", "new_gems")):
        _write_csv(out_dir / f"{name}.csv", new_releases.csv_rows(r[key] or []))
    md = report.build(date, region, r["free_games"], r["top"], r["picks"], r["lows"], r["errors"],
                      low_limit=args.low_limit, top_n=args.top_n)
    if r["new_hot"] is not None:
        md += "\n" + report.build_new_releases(region, r["new_hot"], r["new_ea"], r["new_gems"], args.new_days)
    (out_dir / "report.md").write_text(md, encoding="utf-8")


# 開關類設定在命令列用「--no-xxx」關掉
BOOL_FLAGS = {"fetch_new": "--no-new"}


def _parse_args():
    """命令列參數由 settings.GROUPS 產生，預設值讀 settings.json。"""
    saved = settings.load()
    parser = argparse.ArgumentParser(description="抓取 Steam 特價、Epic 免費遊戲與近期新作")
    for group_name, _, fields in settings.GROUPS:
        group = parser.add_argument_group(group_name)
        for f in fields:
            if f["type"] == "multi":
                choices = [o[0] for o in f["options"]]
                group.add_argument("--" + f["key"].replace("_", "-"), dest=f["key"], default=saved[f["key"]],
                                   type=lambda s: [x.strip().lower() for x in s.split(",") if x.strip()],
                                   help=f"{f['label']}，逗號分隔：" + "、".join(f"{v}={l}" for v, l in f["options"])
                                   + f"（目前 {','.join(saved[f['key']])}）")
            elif f["type"] == "bool":
                group.add_argument(BOOL_FLAGS[f["key"]], dest=f["key"], action="store_false",
                                   default=saved[f["key"]], help=f"不要{f['label']}")
            else:
                group.add_argument("--" + f["key"].replace("_", "-"), dest=f["key"],
                                   type=int if f["type"] == "int" else float, default=saved[f["key"]],
                                   help=f"{f['label']}（{f.get('unit', '')}，目前 {saved[f['key']]}）".replace("%", "%%"))
    parser.add_argument("--out", default="output", help="輸出資料夾（預設 output）")
    args = parser.parse_args()
    _, errors = settings.coerce({k: getattr(args, k) for k in settings.FIELDS})
    if errors:
        parser.error("；".join(errors))
    return args


def _new_releases(session, region, all_recent, args):
    popular = new_releases.collect_popular(session, region, all_recent, args.new_days, args.delay)
    print(f"  熱銷清單中的新作 {len(popular)} 款")
    hot, ea, gems = new_releases.select(
        popular, all_recent, popular_limit=args.new_hot_limit, ea_limit=args.new_ea_limit,
        gem_min_review=args.gem_min_review, gem_min_reviews=args.gem_min_reviews,
        gem_max_reviews=args.gem_max_reviews, gem_limit=args.gem_limit)
    return [new_releases.localize(session, items, region) for items in (hot, ea, gems)]


def _steam_history_lows(client, items, args):
    lows = client.steam_lows([i["appid"] for i in items if i["type"] == "app" and i["appid"]])
    for item in items:
        low = lows.get(item["appid"])
        if low:
            item["store_low"] = low["store_low"]
            item["low_type"] = itad.classify_low(item["final_price"], low["store_low"],
                                                 low["low_since"], low["deal_since"])
    return report.select_history_lows(items, args.low_min_review, args.low_min_reviews)


def _run(name, errors, func, *args, **kwargs):
    """單一來源失敗時記錄錯誤並繼續，不讓整份報告中斷。"""
    try:
        return func(*args, **kwargs)
    except (requests.RequestException, ValueError, KeyError) as e:
        print(f"  {name} 失敗：{e}")
        errors.append((name, str(e)))
        return []


def _write_csv(path, rows):
    if not rows:
        return
    # utf-8-sig 讓 Excel 直接開啟中文不亂碼
    with path.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    main()
