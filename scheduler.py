"""Windows 工作排程器裡的每日自動執行（工作名稱 YT_game_daily_deals）：讀取狀態、開關、改時間與星期。

透過 PowerShell 的 ScheduledTasks 指令操作；工作被刪掉的話，開啟時會重新建立。
"""
import base64
import json
import re
import subprocess
from pathlib import Path

TASK_NAME = "YT_game_daily_deals"
ROOT = Path(__file__).resolve().parent
RUN_SCRIPT = ROOT / "run_daily.ps1"
# 0=星期日 … 6=星期六（與 JavaScript Date.getDay() 相同）
DAY_NAMES = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"]
TIME_RE = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")

STATUS_SCRIPT = r"""
$t = Get-ScheduledTask -TaskName '__TASK__' -ErrorAction SilentlyContinue
if (-not $t) { @{ exists = $false } | ConvertTo-Json -Compress; exit }
$i = Get-ScheduledTaskInfo -TaskName '__TASK__'
$tr = $t.Triggers | Select-Object -First 1
$days = @(0..6)
if ($tr -and $tr.CimClass.CimClassName -eq 'MSFT_TaskWeeklyTrigger') {
  $mask = [int]$tr.DaysOfWeek
  $days = @(0..6 | Where-Object { $mask -band (1 -shl $_) })
}
$fmt = { param($d) if ($d -and $d.Year -gt 2000) { $d.ToString('yyyy-MM-dd HH:mm') } else { $null } }
@{
  exists = $true
  enabled = ($t.State -ne 'Disabled')
  time = if ($tr) { ([datetime]$tr.StartBoundary).ToString('HH:mm') } else { $null }
  days = $days
  lastRun = & $fmt $i.LastRunTime
  lastResult = $i.LastTaskResult
  nextRun = & $fmt $i.NextRunTime
} | ConvertTo-Json -Compress
"""

APPLY_SCRIPT = r"""
$ErrorActionPreference = 'Stop'
$at = [datetime]::Today.AddHours(__HOUR__).AddMinutes(__MINUTE__)
$trigger = __TRIGGER__
if (Get-ScheduledTask -TaskName '__TASK__' -ErrorAction SilentlyContinue) {
  Set-ScheduledTask -TaskName '__TASK__' -Trigger $trigger | Out-Null
} else {
  $action = New-ScheduledTaskAction -Execute 'powershell.exe' `
    -Argument '-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "__SCRIPT__"' -WorkingDirectory '__ROOT__'
  $settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
    -ExecutionTimeLimit (New-TimeSpan -Hours 1)
  Register-ScheduledTask -TaskName '__TASK__' -Action $action -Trigger $trigger -Settings $settings | Out-Null
}
if (__ENABLED__) { Enable-ScheduledTask -TaskName '__TASK__' | Out-Null } else { Disable-ScheduledTask -TaskName '__TASK__' | Out-Null }
"""


def status():
    """回傳 {exists, enabled, time 'HH:MM', days [0-6], lastRun, lastResult, nextRun}。"""
    return json.loads(_powershell(STATUS_SCRIPT.replace("__TASK__", TASK_NAME)))


def apply(enabled, time, days):
    """套用設定後回傳最新狀態。days 全選＝每天。參數不合法時丟 ValueError。"""
    match = TIME_RE.match(str(time))
    if not match:
        raise ValueError("時間格式要是 HH:MM，例如 12:00")
    try:
        days = sorted({int(d) for d in days})
    except (TypeError, ValueError):
        raise ValueError("星期設定有誤") from None
    if not days or any(d not in range(7) for d in days):
        raise ValueError("至少要選一天")
    if len(days) == 7:
        trigger = "New-ScheduledTaskTrigger -Daily -At $at"
    else:
        trigger = "New-ScheduledTaskTrigger -Weekly -DaysOfWeek " + ",".join(DAY_NAMES[d] for d in days) + " -At $at"
    script = (APPLY_SCRIPT
              .replace("__TRIGGER__", trigger)
              .replace("__HOUR__", str(int(match[1])))
              .replace("__MINUTE__", str(int(match[2])))
              .replace("__ENABLED__", "$true" if enabled else "$false")
              .replace("__SCRIPT__", str(RUN_SCRIPT))
              .replace("__ROOT__", str(ROOT))
              .replace("__TASK__", TASK_NAME))
    _powershell(script)
    return status()


def _powershell(script):
    # 輸出改 UTF-8，錯誤訊息（中文）才不會亂碼
    script = "[Console]::OutputEncoding = [Text.Encoding]::UTF8\n" + script
    # -EncodedCommand（UTF-16LE base64）：多行腳本與中文路徑都不會被命令列拆壞
    encoded = base64.b64encode(script.encode("utf-16-le")).decode("ascii")
    result = subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-EncodedCommand", encoded],
        capture_output=True, timeout=60,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if result.returncode != 0:
        message = result.stderr.decode("utf-8", errors="replace").strip().splitlines()
        raise RuntimeError(message[0] if message else f"PowerShell 失敗（{result.returncode}）")
    return result.stdout.decode("utf-8", errors="replace").strip()
