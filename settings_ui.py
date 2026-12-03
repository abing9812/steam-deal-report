"""本機設定頁：用滑桿／輸入框調整 settings.json、設定每日自動執行，並可立即執行 main.py 產生報告。

啟動：雙擊 open_settings.bat（或 python settings_ui.py），會自動開瀏覽器。關掉黑色視窗就停止。
只聽 127.0.0.1，其他電腦連不到。
"""
import json
import os
import subprocess
import sys
import threading
import time
import webbrowser
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import scheduler
import settings

ROOT = Path(__file__).resolve().parent
LATEST_REPORT = ROOT / "output" / "latest.html"
PORT = 8765
LOG_TAIL_LINES = 40


class Runner:
    """同一時間只跑一個 main.py，輸出寫到 logs/ui_run_<時間>.log。"""

    def __init__(self):
        self.lock = threading.Lock()
        self.proc = None
        self.log_path = None
        self.started = None
        self.finished = None

    def start(self):
        with self.lock:
            if self.proc and self.proc.poll() is None:
                return False
            (ROOT / "logs").mkdir(exist_ok=True)
            self.log_path = ROOT / "logs" / f"ui_run_{datetime.now():%Y-%m-%d_%H%M%S}.log"
            log = self.log_path.open("w", encoding="utf-8")
            self.proc = subprocess.Popen(
                # -u：不緩衝，進度才會即時寫進紀錄
                [sys.executable, "-u", "main.py"], cwd=ROOT, stdout=log, stderr=subprocess.STDOUT,
                env={**os.environ, "PYTHONIOENCODING": "utf-8"},
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            log.close()
            self.started, self.finished = time.time(), None
            threading.Thread(target=self._wait, args=(self.proc,), daemon=True).start()
            return True

    def _wait(self, proc):
        proc.wait()
        with self.lock:
            if proc is self.proc:
                self.finished = time.time()

    def status(self):
        with self.lock:
            proc = self.proc
            running = bool(proc and proc.poll() is None)
            return {
                "running": running,
                "returncode": None if proc is None or running else proc.returncode,
                "started": _fmt(self.started),
                "elapsed": round((self.finished or time.time()) - self.started) if self.started else None,
                "log": _tail(self.log_path),
                "logFile": str(self.log_path.relative_to(ROOT)) if self.log_path else "",
            }


def _fmt(ts):
    return datetime.fromtimestamp(ts).strftime("%H:%M:%S") if ts else None


def _tail(path):
    if not path or not path.exists():
        return ""
    # 進度列用 \r 覆寫同一行，只留每行最後的狀態
    text = path.read_text(encoding="utf-8", errors="replace")
    lines = [line.split("\r")[-1] for line in text.split("\n")]
    return "\n".join([line for line in lines if line.strip()][-LOG_TAIL_LINES:])


RUNNER = Runner()


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if not self._host_ok():
            return
        if self.path in ("/", "/index.html"):
            self._send(200, PAGE.replace("__SPEC__", _json(settings.GROUPS).replace("</", "<\\/")),
                       "text/html; charset=utf-8")
        elif self.path == "/api/settings":
            self._json(200, {"values": settings.load(), "defaults": settings.DEFAULTS})
        elif self.path == "/api/run":
            self._json(200, {**RUNNER.status(), "report": _report_info()})
        elif self.path == "/api/schedule":
            try:
                self._json(200, scheduler.status())
            except (RuntimeError, OSError, ValueError, subprocess.TimeoutExpired) as e:
                self._json(500, {"error": f"讀不到工作排程器：{e}"})
        elif self.path == "/report":
            if LATEST_REPORT.exists():
                self._send(200, LATEST_REPORT.read_text(encoding="utf-8"), "text/html; charset=utf-8")
            else:
                self._send(404, "還沒有報告，先按「立即執行」。", "text/plain; charset=utf-8")
        else:
            self._send(404, "not found", "text/plain; charset=utf-8")

    def do_POST(self):
        # 只接受 JSON：其他網站的表單無法偷偷送出請求
        if not self._host_ok():
            return
        if self.headers.get("Content-Type", "").split(";")[0] != "application/json":
            return self._json(415, {"error": "需要 JSON"})
        length = int(self.headers.get("Content-Length") or 0)
        try:
            body = json.loads(self.rfile.read(length) or b"{}")
        except ValueError:
            return self._json(400, {"error": "JSON 格式錯誤"})
        if self.path == "/api/settings":
            values, errors = settings.save(body.get("values"))
            self._json(400 if errors else 200, {"values": values, "errors": errors})
        elif self.path == "/api/schedule":
            try:
                self._json(200, scheduler.apply(bool(body.get("enabled")), body.get("time"), body.get("days") or []))
            except ValueError as e:
                self._json(400, {"error": str(e)})
            except (RuntimeError, OSError, subprocess.TimeoutExpired) as e:
                self._json(500, {"error": f"排程設定失敗：{e}"})
        elif self.path == "/api/run":
            started = RUNNER.start()
            self._json(200 if started else 409, {**RUNNER.status(), "error": "" if started else "已經在執行中"})
        else:
            self._json(404, {"error": "not found"})

    def _host_ok(self):
        host = (self.headers.get("Host") or "").rsplit(":", 1)[0]
        if host in ("127.0.0.1", "localhost"):
            return True
        self._send(403, "forbidden", "text/plain; charset=utf-8")
        return False

    def _json(self, code, data):
        self._send(code, _json(data), "application/json; charset=utf-8")

    def _send(self, code, text, content_type):
        body = text.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


def _json(data):
    return json.dumps(data, ensure_ascii=False)


def _report_info():
    if not LATEST_REPORT.exists():
        return None
    return datetime.fromtimestamp(LATEST_REPORT.stat().st_mtime).strftime("%Y-%m-%d %H:%M")


def main():
    try:
        server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    except OSError:
        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)  # 8765 被占用就隨便找一個
    url = f"http://127.0.0.1:{server.server_address[1]}/"
    print(f"設定頁：{url}")
    print("關掉這個視窗就會停止設定頁（不影響每日排程）。")
    if "--no-browser" not in sys.argv:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


PAGE = r"""<!doctype html>
<html lang="zh-Hant">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>報告設定</title>
<style>
:root {
  --bg: #f4f5f7; --surface: #ffffff; --surface-2: #eef0f3; --text: #16181d; --muted: #5f6672;
  --border: #dde1e7; --accent: #2f6fde; --accent-text: #ffffff; --ok: #1f9d55; --err: #d92d3a; --warn: #b7791f;
  --shadow: 0 1px 2px rgba(16,24,40,.06), 0 4px 12px rgba(16,24,40,.06);
}
@media (prefers-color-scheme: dark) {
  :root {
    --bg: #0f1115; --surface: #181b21; --surface-2: #22262e; --text: #eceef2; --muted: #9aa3b2;
    --border: #2b3039; --accent: #6ea0ff; --accent-text: #0f1115; --ok: #3ccf7a; --err: #ff5c66; --warn: #f0b44c;
    --shadow: 0 1px 2px rgba(0,0,0,.4), 0 6px 16px rgba(0,0,0,.25);
  }
}
* { box-sizing: border-box; }
body {
  margin: 0; background: var(--bg); color: var(--text); line-height: 1.5;
  font-family: "Noto Sans TC", "Microsoft JhengHei", "PingFang TC", system-ui, sans-serif;
}
.wrap { max-width: 980px; margin: 0 auto; padding: 0 16px 48px; }
.bar {
  position: sticky; top: 0; z-index: 5; background: var(--bg); border-bottom: 1px solid var(--border);
  padding: 14px 0; margin-bottom: 20px;
}
.bar .wrap { display: flex; flex-wrap: wrap; align-items: center; gap: 10px; padding-bottom: 0; }
h1 { margin: 0 auto 0 0; font-size: 22px; }
.state { font-size: 13px; color: var(--muted); }
.state.dirty { color: var(--warn); font-weight: 700; }
.state.err { color: var(--err); font-weight: 700; }
button, .btn {
  font: inherit; font-size: 14px; font-weight: 600; border-radius: 8px; padding: 8px 14px; cursor: pointer;
  border: 1px solid var(--border); background: var(--surface); color: var(--text); text-decoration: none;
}
button.primary { background: var(--accent); border-color: var(--accent); color: var(--accent-text); }
button:disabled { opacity: .5; cursor: not-allowed; }
.card {
  background: var(--surface); border: 1px solid var(--border); border-radius: 12px; box-shadow: var(--shadow);
  padding: 18px 20px; margin-bottom: 16px;
}
.card h2 { margin: 0; font-size: 17px; }
.card > p { margin: 2px 0 12px; color: var(--muted); font-size: 13px; }
.field {
  display: grid; grid-template-columns: minmax(180px, 1fr) minmax(160px, 1.3fr) 128px; gap: 6px 16px;
  align-items: center; padding: 10px 0; border-top: 1px solid var(--border);
}
.field:first-of-type { border-top: 0; }
.field label { font-weight: 600; font-size: 14px; }
.field .help { grid-column: 1 / -1; color: var(--muted); font-size: 12.5px; margin-top: -4px; }
.field.changed > label::after { content: "●"; color: var(--warn); font-size: 10px; margin-left: 6px; vertical-align: 2px; }
input[type=range] { width: 100%; accent-color: var(--accent); }
.num { display: flex; align-items: center; gap: 6px; }
.num input {
  width: 84px; font: inherit; font-size: 14px; padding: 5px 8px; border-radius: 6px; text-align: right;
  border: 1px solid var(--border); background: var(--surface-2); color: var(--text); font-variant-numeric: tabular-nums;
}
.num input:invalid { border-color: var(--err); }
.num .unit { color: var(--muted); font-size: 13px; min-width: 22px; }
.reset { grid-column: 1 / -1; justify-self: start; font-size: 12px; padding: 0; border: 0; background: none; color: var(--accent); margin-top: -4px; }
.switch { position: relative; width: 44px; height: 24px; justify-self: end; grid-column: 3; }
.switch input { opacity: 0; width: 0; height: 0; }
.switch span { position: absolute; inset: 0; background: var(--border); border-radius: 999px; transition: .15s; cursor: pointer; }
.switch span::before { content: ""; position: absolute; width: 18px; height: 18px; left: 3px; top: 3px; background: #fff; border-radius: 50%; transition: .15s; }
.switch input:checked + span { background: var(--accent); }
.switch input:checked + span::before { transform: translateX(20px); }
.switch input:focus-visible + span { outline: 2px solid var(--accent); outline-offset: 2px; }
.chips { grid-column: 2 / -1; display: flex; flex-wrap: wrap; gap: 8px; min-width: 0; }
.field > * { min-width: 0; }
.chip { display: inline-flex; align-items: center; gap: 6px; border: 1px solid var(--border); border-radius: 999px;
  padding: 6px 12px; cursor: pointer; font-size: 14px; background: var(--surface-2); user-select: none; }
.chip:has(input:checked) { border-color: var(--accent); background: color-mix(in srgb, var(--accent) 14%, var(--surface)); font-weight: 600; }
.chip input { accent-color: var(--accent); margin: 0; }
.time-input {
  grid-column: 3; justify-self: end; font: inherit; font-size: 15px; padding: 5px 8px; border-radius: 6px;
  border: 1px solid var(--border); background: var(--surface-2); color: var(--text); color-scheme: light dark;
}
.sched-status { margin: 10px 0 0; font-size: 13.5px; color: var(--muted); }
.sched-status b { color: var(--text); }
.sched-status .ok { color: var(--ok); font-weight: 700; }
.sched-status .err { color: var(--err); font-weight: 700; }
#schedCard.off .field:not(:first-of-type) { opacity: .55; }
.errors { color: var(--err); font-size: 14px; margin: 0 0 12px; }
.run-head { display: flex; flex-wrap: wrap; gap: 10px; align-items: center; }
.run-head .msg { font-size: 14px; margin-right: auto; }
.run-head .msg.ok { color: var(--ok); font-weight: 700; }
.run-head .msg.err { color: var(--err); font-weight: 700; }
pre {
  background: var(--surface-2); border-radius: 8px; padding: 12px; font-size: 12.5px; max-height: 320px; overflow: auto;
  white-space: pre-wrap; margin: 12px 0 0; font-family: Consolas, "Cascadia Mono", monospace;
}
pre:empty { display: none; }
@media (max-width: 640px) {
  .field { grid-template-columns: 1fr 128px; }
  .field input[type=range] { grid-column: 1 / -1; grid-row: 2; }
  .switch { grid-column: 2; }
}
</style>
</head>
<body>
<div class="bar"><div class="wrap">
  <h1>報告設定</h1>
  <span class="state" id="state"></span>
  <button type="button" id="resetAll">全部恢復預設</button>
  <button type="button" id="save">儲存</button>
  <button type="button" class="primary" id="saveRun">儲存並立即執行</button>
</div></div>

<div class="wrap">
  <p class="errors" id="errors" hidden></p>
  <section class="card" id="schedCard">
    <h2>自動執行</h2>
    <p>用 Windows 工作排程器定時產生報告（使用下面的設定）。到時間電腦沒開，會在下次開機後補跑。</p>
    <div class="field" data-sched="enabled">
      <label for="schedEnabled">開啟自動執行</label><span></span>
      <label class="switch"><input type="checkbox" id="schedEnabled"><span></span></label>
    </div>
    <div class="field" data-sched="time">
      <label for="schedTime">執行時間</label><span></span>
      <input type="time" id="schedTime" class="time-input" step="60" required>
    </div>
    <div class="field" data-sched="days">
      <label>星期</label>
      <div class="chips" id="schedDays" role="group" aria-label="星期"></div>
    </div>
    <p class="sched-status" id="schedStatus">讀取排程中…</p>
  </section>

  <form id="form" onsubmit="return false"></form>

  <section class="card">
    <div class="run-head">
      <span class="msg" id="runMsg">尚未從這裡執行過</span>
      <a class="btn" href="/report" target="_blank" rel="noopener" id="reportLink">開啟最新報告</a>
    </div>
    <pre id="log"></pre>
  </section>
  <p class="state">設定存在 settings.json，自動執行也會用這份設定。執行一次：一區約 4 分鐘，每多一區約多 2 分鐘。</p>
</div>

<script>
const GROUPS = __SPEC__;
const FIELDS = Object.fromEntries(GROUPS.flatMap(g => g[2]).map(f => [f.key, f]));
const $ = id => document.getElementById(id);
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
let saved = {}, defaults = {}, current = {}, polling = null;

function fieldHtml(f) {
  const id = "f_" + f.key;
  const help = f.help ? `<div class="help">${esc(f.help)}</div>` : "";
  if (f.type === "multi") {
    const chips = f.options.map(([v, l]) =>
      `<label class="chip"><input type="checkbox" data-key="${f.key}" data-option="${v}">${esc(l)}</label>`).join("");
    return `<div class="field" data-key="${f.key}">
      <label>${esc(f.label)}</label><div class="chips" role="group" aria-label="${esc(f.label)}">${chips}</div>
      ${help}<button type="button" class="reset" data-reset="${f.key}" hidden></button></div>`;
  }
  if (f.type === "bool") {
    return `<div class="field" data-key="${f.key}">
      <label for="${id}">${esc(f.label)}</label><span></span>
      <label class="switch"><input type="checkbox" id="${id}" data-key="${f.key}"><span></span></label>
      ${help}<button type="button" class="reset" data-reset="${f.key}" hidden></button></div>`;
  }
  const step = f.step ?? (f.type === "float" ? 0.1 : 1);
  return `<div class="field" data-key="${f.key}">
    <label for="${id}">${esc(f.label)}</label>
    <input type="range" min="${f.min}" max="${f.max}" step="${step}" data-key="${f.key}" aria-label="${esc(f.label)}">
    <span class="num"><input type="number" id="${id}" min="${f.min}" max="${f.max}" step="${f.type === "float" ? step : 1}" data-key="${f.key}" required><span class="unit">${esc(f.unit || "")}</span></span>
    ${help}<button type="button" class="reset" data-reset="${f.key}" hidden></button></div>`;
}

$("form").innerHTML = GROUPS.map(([name, desc, fields]) =>
  `<section class="card"><h2>${esc(name)}</h2>${desc ? `<p>${esc(desc)}</p>` : "<p></p>"}${fields.map(fieldHtml).join("")}</section>`
).join("");

const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);
const isDirty = () => Object.keys(FIELDS).some(k => !same(current[k], saved[k])) || schedDirty();

// ---- 自動執行（工作排程器）
const DAY_LABELS = ["日", "一", "二", "三", "四", "五", "六"];
let schedSaved = null, schedCurrent = null, schedInfo = null;
$("schedDays").innerHTML = [1, 2, 3, 4, 5, 6, 0].map(d =>
  `<label class="chip"><input type="checkbox" data-day="${d}">週${DAY_LABELS[d]}</label>`).join("");
const schedDirty = () => !!schedCurrent && !same(schedCurrent, schedSaved);
const schedFrom = s => ({ enabled: !!(s.exists && s.enabled), time: s.time || "12:00", days: (s.days || [0, 1, 2, 3, 4, 5, 6]).slice().sort() });

function daysText(days) {
  if (days.length === 7) return "每天";
  if (same(days, [1, 2, 3, 4, 5])) return "週一到週五";
  if (same(days, [0, 6])) return "週末";
  return [1, 2, 3, 4, 5, 6, 0].filter(d => days.includes(d)).map(d => "週" + DAY_LABELS[d]).join("、");
}
function resultText(code) {
  if (code === 0) return `<span class="ok">成功</span>`;
  if (code === 267009) return "執行中";
  if (code === 267011) return "還沒執行過";
  return `<span class="err">失敗（代碼 ${code}）</span>`;
}

function showSched() {
  if (!schedCurrent) return;
  const c = schedCurrent;
  $("schedEnabled").checked = c.enabled;
  if (document.activeElement !== $("schedTime")) $("schedTime").value = c.time;
  document.querySelectorAll("[data-day]").forEach(el => el.checked = c.days.includes(Number(el.dataset.day)));
  for (const key of ["enabled", "time", "days"])
    document.querySelector(`[data-sched="${key}"]`).classList.toggle("changed", !same(c[key], schedSaved[key]));
  $("schedCard").classList.toggle("off", !c.enabled);
  const s = schedInfo;
  let text;
  if (schedDirty()) text = c.enabled ? `按「儲存」後改成：${daysText(c.days)} ${c.time} 自動執行。` : "按「儲存」後暫停自動執行。";
  else if (!s.exists) text = "目前沒有排程。開啟後按「儲存」就會建立。";
  else if (!s.enabled) text = `<b>已暫停</b>，不會自動執行（原本設定：${daysText(c.days)} ${c.time}）。`;
  else text = `<b>${daysText(c.days)} ${c.time}</b> 自動執行。下次：${s.nextRun || "—"}`;
  if (!schedDirty() && s.exists && s.lastRun) text += `｜上次：${s.lastRun}（${resultText(s.lastResult)}）`;
  $("schedStatus").innerHTML = text;
}

$("schedCard").addEventListener("input", e => {
  if (!schedCurrent) return;
  if (e.target.id === "schedEnabled") schedCurrent.enabled = e.target.checked;
  if (e.target.id === "schedTime" && e.target.value) schedCurrent.time = e.target.value;
  if (e.target.dataset.day) {
    const days = [...document.querySelectorAll("[data-day]")].filter(el => el.checked).map(el => Number(el.dataset.day)).sort();
    if (!days.length) { e.target.checked = true; return; }  // 至少留一天
    schedCurrent.days = days;
  }
  show();
});

async function loadSched() {
  const resp = await fetch("/api/schedule");
  const data = await resp.json();
  if (!resp.ok) {
    $("schedStatus").innerHTML = `<span class="err">${esc(data.error)}</span>`;
    $("schedCard").querySelectorAll("input").forEach(el => el.disabled = true);
    return;
  }
  schedInfo = data;
  schedSaved = schedFrom(data);
  schedCurrent = structuredClone(schedSaved);
  show();
}

async function saveSched() {
  if (!schedDirty()) return true;
  const resp = await fetch("/api/schedule", {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(schedCurrent),
  });
  const data = await resp.json();
  if (!resp.ok) {
    $("errors").hidden = false;
    $("errors").textContent = data.error;
    return false;
  }
  schedInfo = data;
  schedSaved = schedFrom(data);
  schedCurrent = structuredClone(schedSaved);
  return true;
}
function defaultText(f, v) {
  if (f.type === "bool") return v ? "開" : "關";
  if (f.type === "multi") return f.options.filter(o => v.includes(o[0])).map(o => o[1].replace(/（.*）/, "")).join("、");
  return `${v} ${f.unit || ""}`.trim();
}

function show() {
  showSched();
  for (const [key, f] of Object.entries(FIELDS)) {
    const v = current[key];
    document.querySelectorAll(`[data-key="${key}"]`).forEach(el => {
      if (el.dataset.option) el.checked = v.includes(el.dataset.option);
      else if (el.type === "checkbox") el.checked = v;
      else if (el.tagName === "INPUT" && document.activeElement !== el) el.value = v;
    });
    const row = document.querySelector(`.field[data-key="${key}"]`);
    row.classList.toggle("changed", !same(v, saved[key]));
    const reset = row.querySelector(".reset");
    reset.hidden = same(v, defaults[key]);
    reset.textContent = `恢復預設（${defaultText(f, defaults[key])}）`;
  }
  const dirty = isDirty();
  $("state").textContent = dirty ? "有變更尚未儲存" : "已儲存";
  $("state").className = "state" + (dirty ? " dirty" : "");
}

function setValue(key, raw) {
  const f = FIELDS[key];
  if (f.type === "bool" || f.type === "multi") current[key] = raw;
  else {
    const n = f.type === "int" ? Math.round(Number(raw)) : Number(raw);
    if (raw === "" || isNaN(n)) return;
    current[key] = n;
  }
  show();
}

$("form").addEventListener("input", e => {
  const key = e.target.dataset.key;
  if (!key) return;
  if (e.target.dataset.option) {
    // 依選項固定順序組成清單；至少留一區，取消最後一個時擋下來
    const picked = FIELDS[key].options.map(o => o[0]).filter(v =>
      document.querySelector(`[data-key="${key}"][data-option="${v}"]`).checked);
    if (!picked.length) { e.target.checked = true; return; }
    return setValue(key, picked);
  }
  setValue(key, e.target.type === "checkbox" ? e.target.checked : e.target.value);
});
$("form").addEventListener("change", e => {
  // 數字框離開時拉回範圍內
  const key = e.target.dataset.key;
  const f = FIELDS[key];
  if (!f || f.type === "bool" || f.type === "multi") return;
  current[key] = Math.min(Math.max(current[key], f.min), f.max);
  e.target.value = current[key];
  show();
});
$("form").addEventListener("click", e => {
  const key = e.target.dataset.reset;
  if (key) { current[key] = defaults[key]; show(); }
});
$("resetAll").addEventListener("click", () => { current = structuredClone(defaults); show(); });

async function save() {
  const resp = await fetch("/api/settings", {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ values: current }),
  });
  const data = await resp.json();
  $("errors").hidden = !data.errors.length;
  $("errors").textContent = data.errors.join("；");
  if (data.errors.length) {
    $("state").textContent = "沒有儲存：數值有誤";
    $("state").className = "state err";
    return false;
  }
  saved = { ...data.values };
  current = { ...data.values };
  const schedOk = await saveSched();
  show();
  if (!schedOk) {
    $("state").textContent = "設定已儲存，但排程沒有套用";
    $("state").className = "state err";
  }
  return schedOk;
}

async function run() {
  const resp = await fetch("/api/run", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" });
  renderRun(await resp.json());
  startPolling();
}

function renderRun(s) {
  const msg = $("runMsg");
  const busy = s.running;
  $("saveRun").disabled = busy;
  $("saveRun").textContent = busy ? "執行中…" : "儲存並立即執行";
  if (busy) {
    msg.textContent = `執行中…已經 ${fmtSecs(s.elapsed)}（${s.started} 開始）`;
    msg.className = "msg";
  } else if (s.returncode === 0) {
    msg.textContent = `完成，花了 ${fmtSecs(s.elapsed)}。報告已更新（${s.report}）`;
    msg.className = "msg ok";
  } else if (s.returncode != null) {
    msg.textContent = `執行失敗（代碼 ${s.returncode}），看下面的紀錄`;
    msg.className = "msg err";
  } else {
    msg.textContent = s.report ? `最新報告：${s.report}` : "還沒有報告";
    msg.className = "msg";
  }
  $("log").textContent = s.log;
  $("log").scrollTop = $("log").scrollHeight;
}

function fmtSecs(n) {
  if (n == null) return "";
  return n >= 60 ? `${Math.floor(n / 60)} 分 ${n % 60} 秒` : `${n} 秒`;
}

async function poll() {
  const s = await (await fetch("/api/run")).json();
  renderRun(s);
  if (!s.running && polling) { clearInterval(polling); polling = null; }
  return s;
}
function startPolling() { if (!polling) polling = setInterval(poll, 2000); }

$("save").addEventListener("click", save);
$("saveRun").addEventListener("click", async () => { if (await save()) run(); });
window.addEventListener("beforeunload", e => {
  if (isDirty()) e.preventDefault();
});

(async () => {
  const data = await (await fetch("/api/settings")).json();
  saved = { ...data.values }; current = { ...data.values }; defaults = data.defaults;
  show();
  loadSched();
  if ((await poll()).running) startPolling();
})();
</script>
</body>
</html>
"""


if __name__ == "__main__":
    main()
