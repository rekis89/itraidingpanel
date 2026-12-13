@echo off
chcp 65001 >nul
rem Lee una vez las velas de tu MT5 y enseña un resumen, sin publicar nada.
rem Sirve para comprobar que todo está bien instalado (por ejemplo, en un ordenador nuevo).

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

"%PY%" "%~dp0mt5_puente.py" --prueba
pause
