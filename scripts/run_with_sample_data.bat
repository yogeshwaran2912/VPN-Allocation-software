@echo off
REM Open V3 on the SAMPLE database (sample_data\), never the real one.
REM Creates the sample data first if it does not exist yet.
setlocal
cd /d "%~dp0\.."
set "VPN_ALLOC_DATA_DIR=%CD%\sample_data"
if not exist "%VPN_ALLOC_DATA_DIR%\vpn_allocation.db" python scripts\seed_sample_data.py || goto :error
python main.py
exit /b 0

:error
echo Could not create the sample data.
pause
exit /b 1
