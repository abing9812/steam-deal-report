# Steam 特價／Epic 免費遊戲整理工具

每天自動整理 **Steam 特價、歷史低價、近期新作** 和 **Epic 免費遊戲**，做成一頁好讀的網頁報告。
原本是為了準備 YouTube 遊戲特價影片的資料而寫的。

> 報告文字是繁體中文。可以選擇看 **繁體中文區（台幣）**、**簡體中文區（人民幣）**、**美區（美金）** 的價格。

## 它能做什麼

- 📋 **網頁報告**：封面卡片、分頁、搜尋、排序、價格篩選，點卡片直接開商店頁
- 💰 **Steam 史低**：找出目前價格是歷史最低價的遊戲，並分成「新史低」和「平史低」
- 🆕 **近期新作**：熱門新作、剛開放搶先體驗（EA）的遊戲、口碑好但玩的人還不多的「叫好不叫座」
- 🎁 **Epic 免費遊戲**：本週和下週可以領的免費遊戲
- ⚙️ **設定頁**：所有門檻用滑桿調整，不用改程式
- ⏰ **自動執行**：每天固定時間自動更新報告

## 需要準備

| 項目 | 必要嗎 | 說明 |
|---|---|---|
| Windows 10／11 | 必要 | 設定頁和自動執行用到 Windows 的功能 |
| [Python 3.10 以上](https://www.python.org/downloads/) | 必要 | 安裝時記得勾選「Add Python to PATH」 |
| IsThereAnyDeal API key | 選用 | 免費。沒有的話報告就沒有「史低」分頁 |

## 快速開始

**1. 下載並安裝套件**

```powershell
git clone https://github.com/abing9812/steam-deal-report.git
cd steam-deal-report
pip install -r requirements.txt
```

**2. 確認 Python 路徑**

`open_settings.bat` 和 `run_daily.ps1` 裡寫的是 `C:\Program Files\Python310\python.exe`。
如果你的 Python 裝在別的地方，把這兩個檔案裡的路徑改成你的（在命令列輸入 `where python` 可以查）。

**3.（選用）設定史低查詢**

1. 到 [IsThereAnyDeal](https://isthereanydeal.com) 註冊帳號並驗證 email
2. 到 [這個頁面](https://isthereanydeal.com/apps/my/) 建立一個 app，複製 API key
3. 在專案資料夾新增 `itad_key.txt`，把 key 貼進去存檔

> ⚠️ API key 是私人的，不要上傳到 GitHub（`itad_key.txt` 不要加進 git）。

**4. 打開設定頁，產生第一份報告**

雙擊 **`open_settings.bat`**，瀏覽器會自動打開設定頁。
按右上角 **「儲存並立即執行」**，等 4～6 分鐘，跑完按 **「開啟最新報告」** 就能看到結果。

之後隨時都可以直接用瀏覽器開 **`output/latest.html`** 看最新報告。

## 報告裡有什麼

| 分頁 | 內容 |
|---|---|
| Epic 免費 | 本週、下週的 Epic 免費遊戲與領取期限 |
| Steam 史低 | 目前價格 ≤ 歷史最低價的熱銷遊戲。**新史低**＝第一次這麼便宜；**平史低**＝以前也出現過這個價格 |
| 熱銷 Top 10 | Steam 熱銷排行中正在特價的前幾名 |
| 好評大折扣 | 折扣大、評價又好的熱銷特價遊戲 |
| 熱門新作 | 最近 30 天上架、賣得好的新遊戲 |
| 新開放 EA | 最近 30 天開放搶先體驗、賣得好的遊戲 |
| 叫好不叫座 | 最近 30 天上架，好評率很高但評論數還很少的遊戲 |

選了多個地區時，報告右上角可以切換。快截止的特價會標紅色。

## 調整設定

所有設定都在設定頁（雙擊 `open_settings.bat`）。改完按「儲存」就會生效，自動執行也會用這份設定。

- **自動執行**：開關、幾點執行、星期幾執行
- **地區**：繁體中文區／簡體中文區／美區，可以複選，每多一區約多 2 分鐘
- **Steam 特價精選**：抓幾頁熱銷特價、Top 幾名、好評大折扣的門檻
- **Steam 史低**：評價門檻
- **近期新作**：看最近幾天、各分頁列幾款、「叫好不叫座」的標準
- **執行選項**：要不要抓近期新作（關掉可省約 3 分鐘）、請求間隔

改錯了可以按欄位下方的「恢復預設」，或右上角的「全部恢復預設」。設定存在 `settings.json`。

**關於地區**：報告文字一律繁體中文，地區只影響價格、熱銷排行、史低，還有「好評大折扣」看哪一群玩家的評價
（繁體中文區看繁中玩家、簡體中文區看簡中玩家、美區看全世界玩家）。時間一律是 UTC+8。

## 每天自動更新

在設定頁最上面打開「自動執行」，選好時間和星期，按「儲存」即可。
它會在 Windows「工作排程器」建立一個叫 `YT_game_daily_deals` 的工作。
如果到時間電腦沒開，會在下次開機後補跑。每次的執行紀錄存在 `logs/`。

## 輸出的檔案

```
output/
├─ latest.html               ← 最新報告（加書籤這個就好）
└─ 2026-12-03/               ← 每天一個資料夾
   ├─ report.html            ← 當天的網頁報告
   └─ tw/  cn/  us/          ← 每個地區一個資料夾
      ├─ report.md           ← 純文字版報告
      ├─ steam_specials.csv  ← Steam 熱銷特價（可用 Excel 開）
      ├─ steam_history_lows.csv
      ├─ epic_free.csv
      └─ new_hot.csv、new_early_access.csv、new_hidden_gems.csv
```

## 進階：用命令列執行

不想開設定頁也可以直接執行，命令列參數會暫時蓋過設定檔：

```powershell
python main.py                              # 用 settings.json 的設定
python main.py --regions tw,us --new-days 7 # 這次只看繁中區和美區、最近 7 天新作
python main.py -h                           # 列出所有參數
```

## 資料來源

| 來源 | 用途 |
|---|---|
| Steam 商店搜尋頁 | 特價清單、價格、熱銷排行、新作清單 |
| Steam 官方 API（`IStoreBrowseService`） | 評價、特價截止時間、各區價格 |
| Epic Games Store | 免費遊戲 |
| [IsThereAnyDeal](https://isthereanydeal.com) API | Steam 歷史最低價 |

## 注意事項

- Steam 搜尋頁不是正式 API，Steam 改版時可能會抓不到資料。如果報告突然變空，請開 issue。
- 抓太快會被 Steam 暫時限流，程式會自動等待重試，所以一次執行要幾分鐘。請不要把請求間隔調得太短。
- 價格以產生報告當下為準，實際請以商店頁面為準。
- 本專案與 Valve、Epic Games、IsThereAnyDeal 沒有任何關係。

## 程式檔案說明（給想修改的人）

| 檔案 | 用途 |
|---|---|
| `main.py` | 主程式：抓資料、產生報告 |
| `settings.py` | 所有可調整的數值與預設值（設定頁、命令列都從這裡讀） |
| `settings_ui.py` | 設定頁（本機網頁伺服器，只開放 127.0.0.1） |
| `scheduler.py` | 操作 Windows 工作排程器 |
| `regions.py` | 地區設定（幣別、語言） |
| `steam.py`、`epic.py`、`itad.py` | 各資料來源 |
| `new_releases.py` | 近期新作 |
| `report.py`、`html_report.py` | 純文字報告、網頁報告 |
