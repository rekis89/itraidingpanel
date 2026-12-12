@echo off
chcp 65001 >nul
rem Arranca el puente MT5 -> iTraidingPanel en segundo plano (sin ventana).
rem Puedes hacer doble clic las veces que quieras: si ya está en marcha, no arranca otro.

cd /d "%~dp0"
where pythonw >nul 2>nul
if errorlevel 1 (
  echo No encuentro Python en este ordenador.
  echo Instálalo desde python.org marcando "Add python.exe to PATH" y vuelve a probar.
  pause
  exit /b 1
)

start "" pythonw "%~dp0mt5_puente.py" --bucle
echo Puente MT5 arrancado en segundo plano. Publica cada 5 minutos.
echo Para ver qué hace, abre: %~dp0salida\puente.log
echo Para pararlo, usa parar_puente.bat
timeout /t 6 >nul
