@echo off
rem SOLO CORREO: crea el archivo de la curva de demanda (4 de 4 de ayer) y lo envia por Outlook
cd /d C:\bosnis
echo envio > C:\bosnis\envio-noche.lock
C:\Python34\python.exe demanda.py todo
del C:\bosnis\envio-noche.lock 2>nul
echo.
echo === CORREO TERMINADO ===
pause
