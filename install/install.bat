@echo off
setlocal enabledelayedexpansion

echo ==> Installing BatterMonitor on Windows...

set "SCRIPT_DIR=%~dp0"
for %%I in ("%SCRIPT_DIR%..") do set "PROJECT_ROOT=%%~fI"

where py >nul 2>nul
if %ERRORLEVEL% equ 0 (
    set "PY_CMD=py -3"
) else (
    where python >nul 2>nul
    if %ERRORLEVEL% neq 0 (
        echo ERROR: Python 3.9+ is required. Install it from https://www.python.org/downloads/
        exit /b 1
    )
    set "PY_CMD=python"
)

%PY_CMD% -c "import tkinter" >nul 2>nul
if %ERRORLEVEL% neq 0 (
    echo ERROR: Tkinter is missing. Re-run the Python installer and enable "tcl/tk and IDLE".
    exit /b 1
)

echo ==> Installing package via pip...
%PY_CMD% -m pip install --upgrade pip >nul 2>nul
%PY_CMD% -m pip install "%PROJECT_ROOT%"
if %ERRORLEVEL% neq 0 (
    echo ERROR: pip install failed.
    exit /b 1
)

echo ==> Creating Desktop shortcut...
for /f "delims=" %%S in ('%PY_CMD% -c "import shutil; print(shutil.which('battermonitor-gui') or shutil.which('battermonitor') or '')"') do set "EXE_PATH=%%S"
if "%EXE_PATH%"=="" set "EXE_PATH=%PY_CMD%"

powershell -NoProfile -Command "$ws = New-Object -ComObject WScript.Shell; $s = $ws.CreateShortcut([Environment]::GetFolderPath('Desktop') + '\BatterMonitor.lnk'); $s.TargetPath = '%EXE_PATH%'; if ('%EXE_PATH%' -like '*python*') { $s.Arguments = '-m battermonitor' }; $s.Description = 'BatterMonitor — Battery Optimization & Diagnostics'; $s.Save()"

echo.
echo [OK] BatterMonitor installed successfully!
echo   - Launch from Desktop shortcut: BatterMonitor
echo   - Run from terminal: battermonitor
echo   - Demo mode: battermonitor --demo
endlocal
