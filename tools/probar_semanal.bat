@echo off
chcp 65001 >nul
rem Te manda ya el resumen semanal de las señales a Telegram (no gasta consultas de Gemini).

cd /d "%~dp0"
rem Busca Python: primero donde lo instala python.org, después en el PATH
set "PY="
for /d %%D in ("%LOCALAPPDATA%\Programs\Python\Python3*") do if exist "%%D\python.exe" set "PY=%%D\python.exe"
if not defined PY for %%P in (python.exe) do if not "%%~$PATH:P"=="" set "PY=%%~$PATH:P"
if not defined PY (
  echo No encuentro Python en este ordenador.
  echo Instálalo desde python.org y vuelve a probar.
  pause
  exit /b 1
)

"%PY%" "%~dp0mt5_puente.py" --probar-semanal
echo.
pause
