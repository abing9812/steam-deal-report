# 由 Windows 工作排程器每天執行：抓取特價、產生報告，執行紀錄存到 logs\
Set-Location $PSScriptRoot
New-Item -ItemType Directory -Force logs | Out-Null
$env:PYTHONIOENCODING = "utf-8"
$log = "logs\run_$(Get-Date -Format yyyy-MM-dd).log"
& "C:\Program Files\Python310\python.exe" main.py 2>&1 | Out-File $log -Encoding utf8
exit $LASTEXITCODE
