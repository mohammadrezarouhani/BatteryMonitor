@echo off
setlocal
echo ==> Uninstalling BatterMonitor...

where py >nul 2>nul
if %ERRORLEVEL% equ 0 (
    py -3 -m pip uninstall -y battermonitor
) else (
    python -m pip uninstall -y battermonitor
)

if exist "%USERPROFILE%\Desktop\BatterMonitor.lnk" del /q "%USERPROFILE%\Desktop\BatterMonitor.lnk"

echo [OK] BatterMonitor removed. User settings in %%APPDATA%%\BatterMonitor\ were preserved.
endlocal
