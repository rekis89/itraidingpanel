@echo off
chcp 65001 >nul
rem Para el puente MT5 -> iTraidingPanel (no toca MetaTrader ni tus robots).

powershell -NoProfile -Command "$p = Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like '*mt5_puente.py*--bucle*' }; if ($p) { $p | ForEach-Object { Stop-Process -Id $_.ProcessId; 'Puente parado (proceso ' + $_.ProcessId + ').' } } else { 'El puente no estaba en marcha.' }"
timeout /t 6 >nul
