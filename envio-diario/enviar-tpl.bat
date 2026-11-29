@echo off
rem SOLO TPL: baja los 26 medidores, los sube a SIMEC y saca la captura
cd /d C:\bosnis
echo envio > C:\bosnis\envio-noche.lock
C:\Python34\python.exe tpl.py enviar
C:\Python34\python.exe tpl.py capturar
del C:\bosnis\envio-noche.lock 2>nul
echo.
echo === TPL TERMINADO ===
pause
