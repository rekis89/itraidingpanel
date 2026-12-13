@echo off
chcp 65001 >nul
cd /d "%~dp0"
python mt5_puente.py --configurar-telegram
echo.
pause
