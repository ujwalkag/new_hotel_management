@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>&1
if errorlevel 1 (
    python server.py %*
) else (
    py -3 server.py %*
)
set "exitcode=%errorlevel%"
if not "%exitcode%"=="0" (
    echo.
    echo Emergency database manager stopped with an error.
    pause
)
exit /b %exitcode%
