@echo off
REM Build VPN Allocation Software into a Windows executable.
REM   scripts\build_exe.bat           -> onedir build  (dist\VPN Allocation Software\)
REM   scripts\build_exe.bat onefile   -> also a single-file EXE (dist_onefile\)
setlocal
cd /d "%~dp0\.."

REM PyInstaller works in %TEMP%; the result is then copied here with retries.
REM OneDrive briefly locks files it is syncing, which breaks building in place
REM when the project is on a OneDrive Desktop.
set "WORK=%TEMP%\vpn_allocation_build"

echo === Installing dependencies ===
python -m pip install -r requirements.txt || goto :error

echo === Running tests ===
python -m pytest -q || goto :error

echo === Building onedir executable ===
python -m PyInstaller --noconfirm --clean --windowed ^
    --name "VPN Allocation Software" ^
    --workpath "%WORK%\work_onedir" --distpath "%WORK%\dist" --specpath "%WORK%" ^
    --exclude-module pytest --exclude-module tests ^
    --add-data "%CD%\logo.png;." ^
    --add-data "%CD%\Documents;Documents" ^
    --hidden-import libsql ^
    main.py || goto :error
robocopy "%WORK%\dist\VPN Allocation Software" "dist\VPN Allocation Software" /MIR /R:10 /W:3 /NFL /NDL /NJH /NJS /NP
if errorlevel 8 goto :error

if /I "%~1"=="onefile" (
    echo === Building onefile executable ===
    python -m PyInstaller --noconfirm --clean --windowed --onefile ^
        --name "VPN Allocation Software" ^
        --workpath "%WORK%\work_onefile" --distpath "%WORK%\dist_onefile" --specpath "%WORK%" ^
        --exclude-module pytest --exclude-module tests ^
    --add-data "%CD%\logo.png;." ^
    --add-data "%CD%\Documents;Documents" ^
    --hidden-import libsql ^
        main.py || goto :error
    robocopy "%WORK%\dist_onefile" "dist_onefile" "VPN Allocation Software.exe" /R:10 /W:3 /NFL /NDL /NJH /NJS /NP
    if errorlevel 8 goto :error
)

echo.
echo Build complete.
echo   Onedir: dist\VPN Allocation Software\VPN Allocation Software.exe
if /I "%~1"=="onefile" echo   Onefile: dist_onefile\VPN Allocation Software.exe
exit /b 0

:error
echo.
echo BUILD FAILED.
exit /b 1
