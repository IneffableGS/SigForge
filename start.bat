@echo off
setlocal EnableExtensions
chcp 65001 >nul 2>&1
cd /d "%~dp0"

set "PS_EXE=%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe"
if not exist "%PS_EXE%" set "PS_EXE=powershell.exe"

if "%~1"=="" (
    echo [SigForge] Foreground mode: closing this window or pressing Ctrl+C will stop the server.
    "%PS_EXE%" -NoProfile -ExecutionPolicy Bypass -File "%~dp0start.ps1"
) else (
    "%PS_EXE%" -NoProfile -ExecutionPolicy Bypass -File "%~dp0start.ps1" %*
)
set "EXIT_CODE=%ERRORLEVEL%"

if not "%EXIT_CODE%"=="0" (
    echo.
    echo [SigForge] Failed to start ^(exit code %EXIT_CODE%^). Check the error details above.
    pause
)
exit /b %EXIT_CODE%
