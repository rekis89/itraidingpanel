@echo off
chcp 65001 >nul
rem Arranca el puente MT5 -> iTraidingPanel en segundo plano (sin ventana).
rem Puedes hacer doble clic las veces que quieras: si ya está en marcha, no arranca otro.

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

start "" "%PY:python.exe=pythonw.exe%" "%~dp0mt5_puente.py" --bucle
echo Puente MT5 arrancado en segundo plano. Publica cada 5 minutos.
echo Para ver qué hace, abre: %~dp0salida\puente.log
echo Para pararlo, usa parar_puente.bat
timeout /t 6 >nul
