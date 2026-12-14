@echo off
setlocal
cd /d "%~dp0\..\.."
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "morphix-app\scripts\setup.ps1" -DesktopShortcut -StartMenuShortcut %*
if %errorlevel% neq 0 pause
