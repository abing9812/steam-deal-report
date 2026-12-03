"""所有可調整的數值：定義（名稱、範圍、預設）與讀寫 settings.json。

設定頁（settings_ui.py）、main.py 都從這裡讀；每日排程直接跑 main.py，所以也會用 settings.json 的值。
"""
import json
from pathlib import Path

PATH = Path(__file__).with_name("settings.json")

# (群組名稱, 說明, [欄位...])；type: int / float / bool / multi（複選，值為 list）
GROUPS = [
    ("地區", "勾幾區就產生幾份報告，網頁報告上方可切換。每多一區約多 2 分鐘。", [
        {"key": "regions", "label": "要產生的地區", "type": "multi", "default": ["tw"],
         "options": [["tw", "繁體中文區（台幣）"], ["cn", "簡體中文區（人民幣）"], ["us", "美區／全球（美金）"]],
         "help": "評價語言：繁體中文區看繁中玩家、簡體中文區看簡中玩家、美區看全球玩家。報告文字一律繁體中文。"},
    ]),
    ("Steam 特價精選", "熱銷特價排行與「好評大折扣」分頁。", [
        {"key": "steam_pages", "label": "熱銷特價抓幾頁", "type": "int", "default": 2, "min": 1, "max": 10,
         "unit": "頁", "help": "每頁 100 款，史低也是從這些遊戲裡找。頁數越多越慢。"},
        {"key": "top_n", "label": "熱銷 Top 幾名", "type": "int", "default": 10, "min": 1, "max": 50, "unit": "名"},
        {"key": "min_discount", "label": "好評大折扣：最低折扣", "type": "int", "default": 50, "min": 0, "max": 95,
         "step": 5, "unit": "%"},
        {"key": "min_review", "label": "好評大折扣：最低當地好評率", "type": "int", "default": 85, "min": 0,
         "max": 100, "unit": "%"},
        {"key": "min_reviews", "label": "好評大折扣：最少當地評論數", "type": "int", "default": 200, "min": 0,
         "max": 10000, "step": 50, "unit": "篇"},
        {"key": "picks_limit", "label": "好評大折扣：列出幾款", "type": "int", "default": 15, "min": 1, "max": 100,
         "unit": "款"},
    ]),
    ("Steam 史低", "目前價格 ≤ 該區 Steam 歷史最低價的遊戲（需 ITAD key）。", [
        {"key": "low_min_review", "label": "最低全球好評率", "type": "int", "default": 50, "min": 0, "max": 100,
         "unit": "%"},
        {"key": "low_min_reviews", "label": "全球評論數需大於", "type": "int", "default": 500, "min": 0,
         "max": 50000, "step": 100, "unit": "篇"},
        {"key": "low_limit", "label": "純文字報告列出幾款", "type": "int", "default": 30, "min": 1, "max": 200,
         "unit": "款", "help": "只影響 report.md；網頁報告和 CSV 一律列出全部。"},
    ]),
    ("近期新作", "熱門新作、新開放 EA、叫好不叫座三個分頁。", [
        {"key": "new_days", "label": "幾天內上架", "type": "int", "default": 30, "min": 1, "max": 90, "unit": "天",
         "help": "一天約 150 款新遊戲，天數越多越慢（30 天約 3 分鐘）。"},
        {"key": "new_hot_limit", "label": "熱門新作：列出幾款", "type": "int", "default": 30, "min": 1, "max": 100,
         "unit": "款"},
        {"key": "new_ea_limit", "label": "新開放 EA：列出幾款", "type": "int", "default": 20, "min": 1, "max": 100,
         "unit": "款"},
        {"key": "gem_min_review", "label": "叫好不叫座：最低全球好評率", "type": "int", "default": 90, "min": 50,
         "max": 100, "unit": "%"},
        {"key": "gem_min_reviews", "label": "叫好不叫座：最少評論數", "type": "int", "default": 50, "min": 0,
         "max": 5000, "step": 10, "unit": "篇", "help": "太少的話 10 篇 100% 的也會上榜，比較不可靠。"},
        {"key": "gem_max_reviews", "label": "叫好不叫座：最多評論數", "type": "int", "default": 1000, "min": 10,
         "max": 20000, "step": 50, "unit": "篇", "help": "超過這個數就算「有人在玩」，不算不叫座。"},
        {"key": "gem_limit", "label": "叫好不叫座：列出幾款", "type": "int", "default": 30, "min": 1, "max": 100,
         "unit": "款"},
    ]),
    ("執行選項", "", [
        {"key": "fetch_new", "label": "抓近期新作", "type": "bool", "default": True,
         "help": "關掉可省約 3 分鐘，三個新作分頁會是空的。"},
        {"key": "delay", "label": "Steam 請求間隔", "type": "float", "default": 1.0, "min": 0.5, "max": 5,
         "step": 0.5, "unit": "秒", "help": "太短容易被 Steam 限流。"},
    ]),
]

FIELDS = {f["key"]: f for _, _, fields in GROUPS for f in fields}
DEFAULTS = {k: f["default"] for k, f in FIELDS.items()}


def coerce(values):
    """轉型並限制在範圍內；未知欄位忽略，缺的用預設。回傳 (設定, 錯誤訊息列表)。"""
    result, errors = dict(DEFAULTS), []
    for key, raw in (values or {}).items():
        field = FIELDS.get(key)
        if field is None:
            continue
        try:
            if field["type"] == "multi":
                allowed = [o[0] for o in field["options"]]
                picked = [raw] if isinstance(raw, str) else list(raw)
                value = [v for v in allowed if v in picked]  # 依固定順序、去掉不認得的
                if not value:
                    errors.append(f"{field['label']}至少要選一個")
                    value = list(field["default"])
            elif field["type"] == "bool":
                value = raw if isinstance(raw, bool) else str(raw).lower() in ("1", "true", "on", "yes")
            else:
                value = (int if field["type"] == "int" else float)(float(raw))
                if not field["min"] <= value <= field["max"]:
                    errors.append(f"{field['label']} 要在 {field['min']}～{field['max']} 之間")
                    value = min(max(value, field["min"]), field["max"])
        except (TypeError, ValueError):
            errors.append(f"{field['label']} 不是有效的數字")
            continue
        result[key] = value
    if result["gem_min_reviews"] > result["gem_max_reviews"]:
        errors.append("叫好不叫座的最少評論數不能大於最多評論數")
    return result, errors


def load():
    """讀 settings.json；檔案不存在或壞掉就用預設值。"""
    try:
        data = json.loads(PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    return coerce(data)[0]


def save(values):
    """驗證後寫入，回傳 (設定, 錯誤)。有錯誤時不寫入。"""
    result, errors = coerce(values)
    if not errors:
        PATH.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return result, errors
