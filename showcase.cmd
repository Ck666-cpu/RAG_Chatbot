@echo off
rem Double-click to start the showcase; pass -Stop to stop it.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0showcase.ps1" %*
echo.
pause
