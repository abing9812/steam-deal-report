@echo off
rem Open the report settings page in the browser. Close this window to stop it.
cd /d "%~dp0"
"C:\Program Files\Python310\python.exe" settings_ui.py
pause
