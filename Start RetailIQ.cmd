@echo off
setlocal
title RetailIQ - Keep this window open while using the dashboard
cd /d "%~dp0" || exit /b 1
if not exist ".venv\Scripts\python.exe" goto setup
if not exist ".env" goto setup
if not exist "frontend\dist\index.html" (
    echo Building the RetailIQ dashboard...
    call npm.cmd run build --prefix frontend
    if errorlevel 1 goto failed
)
echo Starting RetailIQ with your existing database...
".venv\Scripts\python.exe" -X utf8 -u "scripts\launch.py" %*
if errorlevel 1 goto failed
exit /b 0

:setup
echo Setup is incomplete. Follow "Start on Windows" in README.md first.
:failed
echo RetailIQ could not start. Please check the message above.
if /i not "%~1"=="--check" pause
exit /b 1
