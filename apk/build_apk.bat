@echo off
REM Double-click to build VPN-Allocation.apk again (after changing the screens or the VPN documents).
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0build_apk.ps1"
pause
