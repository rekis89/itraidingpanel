@echo off
chcp 65001 >nul
rem Elige la contraseña para ver tus posiciones de FTMO en el panel (cifradas). Se puede repetir para cambiarla.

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

rem El cifrado necesita el paquete «cryptography» (gratis): si no está, lo instala
"%PY%" -c "import cryptography" 2>nul
if errorlevel 1 (
  echo Instalando el paquete de cifrado ^(cryptography^), un momento...
  "%PY%" -m pip install --quiet --disable-pip-version-check cryptography
  echo.
)

"%PY%" "%~dp0mt5_puente.py" --configurar-posiciones
echo.
pause
