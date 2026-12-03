"""產生瀏覽器直接開啟的 HTML 報告：卡片、分頁、排序、搜尋。資料內嵌在頁面裡，離線也能看。"""
import json

import itad
import settings

STEAM_HEADER_URL = "https://shared.fastly.steamstatic.com/store_item_assets/steam/apps/{appid}/header.jpg"


def build(date, generated_at, results, rules=None):
    """results：每區一份 main._run_region 的結果，網頁上可切換。rules 為這次使用的設定值（顯示在說明文字）。"""
    rules = {k: (rules or {}).get(k, v) for k, v in settings.DEFAULTS.items()}
    data = [_region_data(date, generated_at, r, rules) for r in results]
    # 避免遊戲名稱裡的 </script> 之類字串提早結束 script 區塊
    payload = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    return TEMPLATE.replace("__DATA__", payload).replace("__DATE__", date)


def _region_data(date, generated_at, r, rules):
    region = r["region"]
    steam = lambda i: _steam(i, region)
    return {
        "region": region["id"],
        "regionLabel": region["label"],
        "currency": region["currency"],
        "decimals": region["decimals"],
        "priceSteps": region["price_steps"],
        "reviewScope": region["review_scope"],
        "date": date,
        "generatedAt": generated_at,
        "lowsEnabled": r["lows"] is not None,
        "epic": [_epic(g) for g in r["free_games"]],
        "lows": [steam(i) for i in r["lows"] or []],
        "top": [steam(i) for i in r["top"]],
        "picks": [steam(i) for i in r["picks"]],
        "newEnabled": r["new_hot"] is not None,
        "rules": rules,
        "newHot": [_new(i) for i in r["new_hot"] or []],
        "newEa": [_new(i) for i in r["new_ea"] or []],
        "gems": [_new(i) for i in r["new_gems"] or []],
    }


def _steam(i, region):
    if i["global_review_pct"] is not None:
        review_pct, review_count, review_scope = i["global_review_pct"], i["global_review_count"], "全球"
    else:
        review_pct, review_count, review_scope = i["review_pct"], i["review_count"], region["review_scope"]
    return {
        "name": i["name"],
        "url": i["url"],
        "image": STEAM_HEADER_URL.format(appid=i["appid"]) if i["appid"] else i["image"],
        "fallbackImage": i["image"],
        "rank": i["rank"],
        "discount": i["discount_pct"],
        "original": i["original_price"],
        "final": i["final_price"],
        "reviewPct": review_pct,
        "reviewCount": review_count,
        "reviewScope": review_scope,
        "lowType": i["low_type"],
        "isNewLow": i["low_type"] == itad.NEW_LOW,
        "saleEnd": i["sale_end"],
        "saleEndAt": i["sale_end_at"],
    }


def _new(i):
    return {
        "name": i["name"],
        "url": i["url"],
        "image": STEAM_HEADER_URL.format(appid=i["appid"]),
        "fallbackImage": i["image"],
        "discount": i["discount_pct"],
        "original": i["original_price"] if i["discount_pct"] else None,
        "final": i["final_price"] or 0,
        "available": i["available"],
        "reviewPct": i["global_review_pct"],
        "reviewCount": i["global_review_count"],
        "reviewScope": "全球",
        "released": i["release_date"],
        "daysAgo": i["days_ago"],
        "earlyAccess": i["early_access"],
    }


def _epic(g):
    return {
        "name": g["title"],
        "url": g["url"],
        "image": g["image"],
        "status": g["status"],
        "original": g["original_price"],
        "start": g["start"],
        "end": g["end"],
        "startAt": g["start"].replace(" ", "T") + "+08:00",
        "endAt": g["end"].replace(" ", "T") + "+08:00",
    }


TEMPLATE = r"""<!doctype html>
<html lang="zh-Hant">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>遊戲特價整理 __DATE__</title>
<style>
:root {
  --bg: #f4f5f7; --surface: #ffffff; --surface-2: #eef0f3; --text: #16181d; --muted: #5f6672;
  --border: #dde1e7; --accent: #2f6fde; --discount-bg: #4c6b22; --discount-text: #d8f36a;
  --new-low: #e8590c; --new-low-text: #ffffff; --equal-low: #6b7280; --urgent: #d92d3a;
  --free: #1f9d55; --shadow: 0 1px 2px rgba(16,24,40,.06), 0 4px 12px rgba(16,24,40,.06);
}
@media (prefers-color-scheme: dark) {
  :root:not([data-theme="light"]) {
    --bg: #0f1115; --surface: #181b21; --surface-2: #22262e; --text: #eceef2; --muted: #9aa3b2;
    --border: #2b3039; --accent: #6ea0ff; --equal-low: #8b93a1; --urgent: #ff5c66;
    --shadow: 0 1px 2px rgba(0,0,0,.4), 0 6px 16px rgba(0,0,0,.25);
  }
}
:root[data-theme="dark"] {
  --bg: #0f1115; --surface: #181b21; --surface-2: #22262e; --text: #eceef2; --muted: #9aa3b2;
  --border: #2b3039; --accent: #6ea0ff; --equal-low: #8b93a1; --urgent: #ff5c66;
  --shadow: 0 1px 2px rgba(0,0,0,.4), 0 6px 16px rgba(0,0,0,.25);
}
* { box-sizing: border-box; }
body {
  margin: 0; background: var(--bg); color: var(--text);
  font-family: "Noto Sans TC", "Microsoft JhengHei", "PingFang TC", system-ui, sans-serif;
  line-height: 1.5;
}
a { color: inherit; text-decoration: none; }
.wrap { max-width: 1280px; margin: 0 auto; padding: 24px 16px 48px; }
header { display: flex; flex-wrap: wrap; align-items: flex-end; justify-content: space-between; gap: 12px; }
h1 { margin: 0; font-size: 28px; letter-spacing: .02em; }
.sub { color: var(--muted); font-size: 14px; }
.head-actions { display: flex; flex-wrap: wrap; gap: 10px; align-items: center; }
.region-seg { display: inline-flex; border: 1px solid var(--border); border-radius: 999px; overflow: hidden; background: var(--surface); }
.region-seg button {
  border: 0; background: none; color: var(--muted); font: inherit; font-size: 14px; font-weight: 600;
  padding: 6px 14px; cursor: pointer;
}
.region-seg button[aria-pressed="true"] { background: var(--accent); color: #fff; }
.theme-btn {
  border: 1px solid var(--border); background: var(--surface); color: var(--text);
  border-radius: 999px; padding: 6px 14px; cursor: pointer; font: inherit; font-size: 14px;
}
.stats { display: grid; grid-template-columns: repeat(auto-fit, minmax(160px, 1fr)); gap: 12px; margin: 20px 0; }
.stat { background: var(--surface); border: 1px solid var(--border); border-radius: 12px; padding: 14px 16px; box-shadow: var(--shadow); }
.stat .num { font-size: 26px; font-weight: 700; font-variant-numeric: tabular-nums; }
.stat .label { color: var(--muted); font-size: 13px; }
.tabs { display: flex; gap: 4px; border-bottom: 1px solid var(--border); overflow-x: auto; }
.tab {
  border: 0; background: none; color: var(--muted); font: inherit; font-size: 15px; font-weight: 600;
  padding: 10px 16px; cursor: pointer; border-bottom: 3px solid transparent; white-space: nowrap;
}
.tab[aria-selected="true"] { color: var(--text); border-bottom-color: var(--accent); }
.tab .count { font-weight: 400; color: var(--muted); margin-left: 4px; }
.controls { display: flex; flex-wrap: wrap; gap: 10px; align-items: center; margin: 16px 0; }
.controls input, .controls select {
  font: inherit; font-size: 14px; padding: 7px 10px; border-radius: 8px;
  border: 1px solid var(--border); background: var(--surface); color: var(--text);
}
.controls input { flex: 1 1 220px; min-width: 0; }
.seg { display: inline-flex; border: 1px solid var(--border); border-radius: 8px; overflow: hidden; }
.seg button {
  border: 0; background: var(--surface); color: var(--muted); font: inherit; font-size: 14px;
  padding: 7px 12px; cursor: pointer;
}
.seg button[aria-pressed="true"] { background: var(--accent); color: #fff; }
.shown { color: var(--muted); font-size: 13px; margin-left: auto; }
.note { color: var(--muted); font-size: 13px; margin: -4px 0 16px; }
.grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(260px, 1fr)); gap: 16px; }
.card {
  background: var(--surface); border: 1px solid var(--border); border-radius: 12px; overflow: hidden;
  box-shadow: var(--shadow); display: flex; flex-direction: column; transition: transform .12s ease;
}
.card:hover { transform: translateY(-2px); }
.thumb { position: relative; aspect-ratio: 460 / 215; background: var(--surface-2); }
.thumb img { width: 100%; height: 100%; object-fit: cover; display: block; }
.thumb .ph { position: absolute; inset: 0; display: grid; place-items: center; padding: 12px; color: var(--muted); text-align: center; font-size: 14px; }
.badges { position: absolute; top: 8px; left: 8px; display: flex; gap: 6px; }
.badge { font-size: 12px; font-weight: 700; padding: 3px 8px; border-radius: 6px; }
.badge.new { background: var(--new-low); color: var(--new-low-text); }
.badge.equal { background: rgba(0,0,0,.65); color: #fff; }
.badge.rank { background: rgba(0,0,0,.65); color: #fff; }
.badge.free { background: var(--free); color: #fff; }
.badge.soon { background: rgba(0,0,0,.65); color: #fff; }
.badge.ea { background: #7c3aed; color: #fff; }
.badge.fresh { background: var(--accent); color: #fff; }
.discount {
  position: absolute; right: 8px; bottom: 8px; background: var(--discount-bg); color: var(--discount-text);
  font-weight: 800; font-size: 18px; padding: 2px 8px; border-radius: 6px; font-variant-numeric: tabular-nums;
}
.body { padding: 12px 14px 14px; display: flex; flex-direction: column; gap: 6px; flex: 1; }
.name { font-weight: 700; font-size: 16px; line-height: 1.35; display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }
.price { display: flex; align-items: baseline; gap: 8px; font-variant-numeric: tabular-nums; }
.price .orig { color: var(--muted); text-decoration: line-through; font-size: 14px; }
.price .final { font-size: 22px; font-weight: 800; }
.price .final.free { color: var(--free); }
.price .final.unavailable { color: var(--muted); font-size: 16px; }
.meta { display: flex; flex-wrap: wrap; justify-content: space-between; gap: 4px 12px; color: var(--muted); font-size: 13px; margin-top: auto; }
.meta .urgent { color: var(--urgent); font-weight: 700; }
.good { color: var(--free); }
.empty { color: var(--muted); padding: 40px 0; text-align: center; }
footer { color: var(--muted); font-size: 13px; margin-top: 40px; border-top: 1px solid var(--border); padding-top: 16px; }
footer p { margin: 4px 0; }
@media (max-width: 520px) {
  h1 { font-size: 22px; }
  .grid { grid-template-columns: 1fr; }
  .shown { margin-left: 0; width: 100%; }
}
</style>
</head>
<body>
<div class="wrap">
  <header>
    <div>
      <h1>遊戲特價整理</h1>
      <div class="sub" id="sub"></div>
    </div>
    <div class="head-actions">
      <div class="region-seg" id="regionSeg" role="group" aria-label="地區"></div>
      <button class="theme-btn" id="themeBtn" type="button">切換深淺色</button>
    </div>
  </header>

  <section class="stats" id="stats"></section>

  <nav class="tabs" role="tablist" id="tabs"></nav>
  <section id="controls" class="controls"></section>
  <p class="note" id="note"></p>
  <main class="grid" id="grid"></main>

  <footer>
    <p><b>新史低</b>：比過去更低，或這個價格是本次特價第一次出現。<b>平史低</b>：這個最低價在本次特價之前就出現過。</p>
    <p id="lowRule"></p>
    <p>近期新作：Steam 依上架日排序的遊戲本體；評價為全球（全語言）統計。搶先體驗遊戲的上架日是開放搶先體驗的日期。</p>
    <p>資料來源：Steam 商店、Epic Games Store、IsThereAnyDeal。價格以產生報告當下為準。</p>
  </footer>
</div>

<script>
const REGIONS = __DATA__;
let DATA = REGIONS[0];
try {
  const savedRegion = localStorage.getItem("deals-region");
  DATA = REGIONS.find(r => r.region === savedRegion) || DATA;
} catch (e) {}

const TABS = [
  { id: "epic", label: "Epic 免費" },
  { id: "lows", label: "Steam 史低" },
  { id: "top", label: `熱銷 Top ${DATA.rules.top_n}` },
  { id: "picks", label: "好評大折扣" },
  { id: "newHot", label: "熱門新作" },
  { id: "newEa", label: "新開放 EA" },
  { id: "gems", label: "叫好不叫座" },
];
const NEW_TABS = ["newHot", "newEa", "gems"];
const SORTS = {
  default: { label: "預設排序", fn: null },
  discount: { label: "折扣高 → 低", fn: (a, b) => b.discount - a.discount },
  price: { label: "特價低 → 高", fn: (a, b) => a.final - b.final },
  reviews: { label: "評論數多 → 少", fn: (a, b) => (b.reviewCount || 0) - (a.reviewCount || 0) },
  rating: { label: "好評率高 → 低", fn: (a, b) => (b.reviewPct || 0) - (a.reviewPct || 0) },
  ending: { label: "快截止的優先", fn: (a, b) => endTime(a) - endTime(b) },
  released: { label: "最新上架", fn: (a, b) => (a.daysAgo ?? 1e9) - (b.daysAgo ?? 1e9) },
};
function notes() {
  const r = DATA.rules, area = DATA.regionLabel, scope = DATA.reviewScope === "全球" ? "全球" : DATA.reviewScope + "玩家";
  return {
    epic: `Epic 每週四 23:00（UTC+8）更換免費遊戲，領取後永久保留。原價為${area}價格。`,
    lows: `${area}價格 ≤ ${area}歷史最低價。新史低排在前面，再依評論數排序。`,
    top: `Steam ${area}熱銷排行中正在特價的前 ${r.top_n} 名。`,
    picks: `折扣 ≥ ${r.min_discount}%、${scope}好評率 ≥ ${r.min_review}%、評論 ≥ ${r.min_reviews.toLocaleString()} 篇的${area}熱銷特價遊戲，依折扣排前 ${r.picks_limit} 款。`,
    newHot: `近 ${r.new_days} 天上架、在 Steam ${area}熱銷清單中的新作（不含搶先體驗），依全球評論數排序。`,
    newEa: `近 ${r.new_days} 天開放搶先體驗、在 Steam ${area}熱銷清單中的遊戲，依全球評論數排序。`,
    gems: `近 ${r.new_days} 天上架，全球好評率 ≥ ${r.gem_min_review}% 但評論數只有 ${r.gem_min_reviews.toLocaleString()}～${r.gem_max_reviews.toLocaleString()} 篇：口碑好、玩的人還不多。`,
  };
}

const state = { tab: "epic", query: "", sort: "default", lowFilter: "all", maxPrice: 0 };
try {
  const saved = localStorage.getItem("deals-tab");
  if (TABS.some(t => t.id === saved)) state.tab = saved;
} catch (e) {}
if (location.hash && TABS.some(t => "#" + t.id === location.hash)) state.tab = location.hash.slice(1);

const $ = id => document.getElementById(id);
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const money = n => n == null ? "" : DATA.currency + " " + n.toLocaleString("zh-TW", { minimumFractionDigits: DATA.decimals, maximumFractionDigits: DATA.decimals });
const endTime = g => g.saleEndAt ? Date.parse(g.saleEndAt) : Infinity;

function compact(n) {
  if (n == null) return "";
  if (n >= 10000) return (n / 10000).toFixed(n >= 100000 ? 0 : 1).replace(/\.0$/, "") + " 萬";
  return n.toLocaleString("zh-TW");
}

function remaining(iso) {
  const ms = Date.parse(iso) - Date.now();
  if (isNaN(ms)) return null;
  if (ms <= 0) return { text: "已結束", urgent: true };
  const hours = ms / 36e5;
  if (hours < 24) return { text: `剩 ${Math.max(1, Math.floor(hours))} 小時`, urgent: true };
  const days = Math.floor(hours / 24);
  return { text: `剩 ${days} 天`, urgent: days < 2 };
}

function renderHeader() {
  $("sub").textContent = `${DATA.regionLabel}｜${DATA.date}｜產生時間 ${DATA.generatedAt}`;
  document.title = `遊戲特價整理 ${DATA.date}（${DATA.regionLabel}）`;
  $("regionSeg").hidden = REGIONS.length < 2;
  $("regionSeg").innerHTML = REGIONS.map(r =>
    `<button type="button" data-region="${r.region}" aria-pressed="${r === DATA}">${esc(r.regionLabel)}</button>`).join("");
  $("lowRule").textContent = `史低條件：該區價格 ≤ 該區歷史最低價，全球好評率 ≥ ${DATA.rules.low_min_review}% 且評論數 > ${DATA.rules.low_min_reviews.toLocaleString()}，不限折扣。`;
  const newLows = DATA.lows.filter(g => g.isNewLow).length;
  const freeNow = DATA.epic.filter(g => g.status === "current").length;
  const stats = [
    [freeNow, "Epic 本週免費"],
    [DATA.lowsEnabled ? DATA.lows.length : "—", "Steam 史低"],
    [DATA.lowsEnabled ? newLows : "—", "其中新史低"],
    [DATA.top.length + DATA.picks.length, "熱銷 + 精選"],
    [DATA.newEnabled ? DATA.newHot.length + DATA.newEa.length : "—", "熱門新作 + EA"],
    [DATA.newEnabled ? DATA.gems.length : "—", "叫好不叫座"],
  ];
  $("stats").innerHTML = stats.map(([n, l]) => `<div class="stat"><div class="num">${n}</div><div class="label">${l}</div></div>`).join("");
}

function renderTabs() {
  $("tabs").innerHTML = TABS.map(t =>
    `<button class="tab" role="tab" data-tab="${t.id}" aria-selected="${t.id === state.tab}">${t.label}<span class="count">${DATA[t.id].length}</span></button>`
  ).join("");
}

function renderControls() {
  if (state.tab === "epic") { $("controls").innerHTML = ""; return; }
  const sortOptions = Object.entries(SORTS).map(([k, v]) =>
    `<option value="${k}" ${k === state.sort ? "selected" : ""}>${v.label}</option>`).join("");
  const priceOptions = [[0, "價格不限"], ...DATA.priceSteps.map(v => [v, `${DATA.currency} ${v} 以下`])]
    .map(([v, l]) => `<option value="${v}" ${v === state.maxPrice ? "selected" : ""}>${l}</option>`).join("");
  const lowSeg = state.tab === "lows" ? `<div class="seg" id="lowSeg">${
    [["all", "全部"], ["new", "只看新史低"], ["equal", "只看平史低"]].map(([v, l]) =>
      `<button type="button" data-low="${v}" aria-pressed="${v === state.lowFilter}">${l}</button>`).join("")
  }</div>` : "";
  $("controls").innerHTML = `
    <input id="search" type="search" placeholder="搜尋遊戲名稱…" value="${esc(state.query)}">
    <select id="sort">${sortOptions}</select>
    <select id="maxPrice">${priceOptions}</select>
    ${lowSeg}
    <span class="shown" id="shown"></span>`;
}

function steamCard(g) {
  const end = g.saleEndAt ? remaining(g.saleEndAt) : null;
  const badges = [
    g.lowType ? `<span class="badge ${g.isNewLow ? "new" : "equal"}">${g.isNewLow ? "★ " : ""}${esc(g.lowType)}</span>` : "",
    g.rank ? `<span class="badge rank">熱銷 #${g.rank}</span>` : "",
    g.earlyAccess ? `<span class="badge ea">搶先體驗</span>` : "",
    g.released ? `<span class="badge fresh">${g.daysAgo === 0 ? "今天上架" : g.daysAgo + " 天前上架"}</span>` : "",
  ].join("");
  const endText = g.saleEnd
    ? `<span class="${end && end.urgent ? "urgent" : ""}">⏰ ${esc(g.saleEnd)} 截止${end ? "（" + end.text + "）" : ""}</span>`
    : "";
  const released = g.released ? `<span>📅 ${esc(g.released)}</span>` : "";
  const review = g.reviewPct != null
    ? `<span><span class="${g.reviewPct >= 80 ? "good" : ""}">好評 ${g.reviewPct}%</span> · ${compact(g.reviewCount)} 篇${g.reviewScope !== "全球" ? "（" + esc(g.reviewScope) + "）" : ""}</span>`
    : "";
  return `<a class="card" href="${esc(g.url)}" target="_blank" rel="noopener">
    <div class="thumb">
      <img src="${esc(g.image)}" data-fallback="${esc(g.fallbackImage)}" alt="" loading="lazy">
      <div class="badges">${badges}</div>
      ${g.discount ? `<span class="discount">-${g.discount}%</span>` : ""}
    </div>
    <div class="body">
      <div class="name">${esc(g.name)}</div>
      <div class="price">${g.original ? `<span class="orig">${money(g.original)}</span>` : ""}${g.available === false ? `<span class="final unavailable">此區未販售</span>` : `<span class="final ${g.final ? "" : "free"}">${g.final ? money(g.final) : "免費"}</span>`}</div>
      <div class="meta">${review || (g.released ? "<span>尚無評價</span>" : "")}${endText}${released}</div>
    </div>
  </a>`;
}

function epicCard(g) {
  const current = g.status === "current";
  const end = remaining(current ? g.endAt : g.startAt);
  const timing = current
    ? `<span class="${end && end.urgent ? "urgent" : ""}">領取期限 ${esc(g.end)}${end ? "（" + end.text + "）" : ""}</span>`
    : `<span>${esc(g.start)} 開放領取</span>`;
  return `<a class="card" href="${esc(g.url)}" target="_blank" rel="noopener">
    <div class="thumb">
      <img src="${esc(g.image)}" alt="" loading="lazy">
      <div class="badges"><span class="badge ${current ? "free" : "soon"}">${current ? "本週免費" : "下週免費"}</span></div>
    </div>
    <div class="body">
      <div class="name">${esc(g.name)}</div>
      <div class="price"><span class="orig">${money(g.original)}</span><span class="final free">${current ? "免費" : "即將免費"}</span></div>
      <div class="meta">${timing}</div>
    </div>
  </a>`;
}

function renderGrid() {
  $("note").textContent = notes()[state.tab];
  if (state.tab === "epic") {
    $("grid").innerHTML = DATA.epic.length ? DATA.epic.map(epicCard).join("") : `<div class="empty">目前沒有資料</div>`;
    return wireImages();
  }
  if (NEW_TABS.includes(state.tab) && !DATA.newEnabled) {
    $("grid").innerHTML = `<div class="empty">這次執行沒有抓近期新作（--no-new）</div>`;
    return;
  }
  if (state.tab === "lows" && !DATA.lowsEnabled) {
    $("grid").innerHTML = `<div class="empty">未設定 ITAD API key，沒有查詢史低</div>`;
    return;
  }
  const q = state.query.trim().toLowerCase();
  let list = DATA[state.tab].filter(g =>
    (!q || g.name.toLowerCase().includes(q)) &&
    (!state.maxPrice || (g.available !== false && g.final <= state.maxPrice)) &&
    (state.tab !== "lows" || state.lowFilter === "all" || (state.lowFilter === "new") === g.isNewLow));
  const sort = SORTS[state.sort].fn;
  if (sort) list = [...list].sort(sort);
  $("shown").textContent = `顯示 ${list.length} / ${DATA[state.tab].length} 款`;
  $("grid").innerHTML = list.length ? list.map(steamCard).join("") : `<div class="empty">沒有符合條件的遊戲</div>`;
  wireImages();
}

function wireImages() {
  document.querySelectorAll(".thumb img").forEach(img => {
    img.onerror = () => {
      const fb = img.dataset.fallback;
      if (fb && img.src !== fb) { img.src = fb; return; }
      const name = img.closest(".card").querySelector(".name").textContent;
      img.replaceWith(Object.assign(document.createElement("div"), { className: "ph", textContent: name }));
    };
  });
}

function render() { renderTabs(); renderControls(); renderGrid(); }

$("tabs").addEventListener("click", e => {
  const btn = e.target.closest("[data-tab]");
  if (!btn) return;
  state.tab = btn.dataset.tab;
  state.lowFilter = "all";
  history.replaceState(null, "", "#" + state.tab);
  try { localStorage.setItem("deals-tab", state.tab); } catch (e) {}
  render();
});
$("controls").addEventListener("input", e => {
  if (e.target.id === "search") state.query = e.target.value;
  if (e.target.id === "sort") state.sort = e.target.value;
  if (e.target.id === "maxPrice") state.maxPrice = Number(e.target.value);
  renderGrid();
});
$("controls").addEventListener("click", e => {
  const btn = e.target.closest("[data-low]");
  if (!btn) return;
  state.lowFilter = btn.dataset.low;
  renderControls();
  renderGrid();
});
$("regionSeg").addEventListener("click", e => {
  const btn = e.target.closest("[data-region]");
  if (!btn) return;
  DATA = REGIONS.find(r => r.region === btn.dataset.region);
  state.maxPrice = 0;  // 幣別不同，價格篩選歸零
  try { localStorage.setItem("deals-region", DATA.region); } catch (e) {}
  renderHeader();
  render();
});
$("themeBtn").addEventListener("click", () => {
  const root = document.documentElement;
  const dark = root.dataset.theme ? root.dataset.theme === "dark" : matchMedia("(prefers-color-scheme: dark)").matches;
  root.dataset.theme = dark ? "light" : "dark";
  try { localStorage.setItem("deals-theme", root.dataset.theme); } catch (e) {}
});
try {
  const theme = localStorage.getItem("deals-theme");
  if (theme) document.documentElement.dataset.theme = theme;
} catch (e) {}

renderHeader();
render();
</script>
</body>
</html>
"""
