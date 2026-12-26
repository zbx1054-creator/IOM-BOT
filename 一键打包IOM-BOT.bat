@echo off
cd /d "%~dp0"
py -3.14 build_iom_bot.py
if errorlevel 1 (
    python build_iom_bot.py
)
pause
