@echo off
rem SOLO BOSNIS: reporte de DemandaMaxima, carga en CENACE y captura
cd /d C:\bosnis
echo envio > C:\bosnis\envio-noche.lock
C:\Python34\python.exe bosnis.py
del C:\bosnis\envio-noche.lock 2>nul
echo.
echo === BOSNIS TERMINADO ===
pause
