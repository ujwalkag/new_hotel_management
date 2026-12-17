@echo off
setlocal
cd /d "%~dp0"
py -3 server.py %*
if errorlevel 1 (
    echo.
    echo Emergency database manager stopped with an error.
    pause
)
