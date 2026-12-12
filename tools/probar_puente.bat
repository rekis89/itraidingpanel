@echo off
chcp 65001 >nul
rem Lee una vez las velas de tu MT5 y enseña un resumen, sin publicar nada.
rem Sirve para comprobar que todo está bien instalado (por ejemplo, en un ordenador nuevo).

cd /d "%~dp0"
python "%~dp0mt5_puente.py" --prueba
pause
