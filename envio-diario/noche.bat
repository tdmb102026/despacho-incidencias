@echo off
rem NOCHE COMPLETO: curva en otra ventana + a la 01:30 TPL, Bosnis, curva y correo de demanda, captura TPL
rem Al final muestra un RESUMEN con lo que salio bien y lo que fallo.
cd /d C:\bosnis
start "CURVA EN VIVO" cmd /c curva-noche.bat
C:\Python34\python.exe esperar.py 01:30
echo noche > C:\bosnis\envio-noche.lock
set R_TPL=OK
set R_BOSNIS=OK
set R_CORREO=OK
set R_CAPTURA=OK
C:\Python34\python.exe tpl.py enviar
if errorlevel 1 set R_TPL=FALLO
C:\Python34\python.exe bosnis.py
if errorlevel 1 set R_BOSNIS=FALLO
C:\Python34\python.exe demanda.py todo
if errorlevel 1 set R_CORREO=FALLO
if "%R_TPL%"=="FALLO" set R_CAPTURA=NO SE HIZO (fallo el TPL)
if "%R_TPL%"=="FALLO" goto resumen
C:\Python34\python.exe tpl.py capturar
if errorlevel 1 set R_CAPTURA=FALLO
:resumen
del C:\bosnis\envio-noche.lock 2>nul
echo.
echo ==================== RESUMEN DE LA NOCHE ====================
echo   TPL (bajar y subir a SIMEC) ...... %R_TPL%
echo   Bosnis (CENACE + captura) ........ %R_BOSNIS%
echo   Curva de demanda y correo ........ %R_CORREO%
echo   Captura TPL ...................... %R_CAPTURA%
echo -------------------------------------------------------------
C:\Python34\python.exe resumen.py
echo =============================================================
if "%R_TPL%"=="FALLO" echo   TPL fallo: abre enviar-tpl.bat
if "%R_BOSNIS%"=="FALLO" echo   Bosnis fallo: abre enviar-bosnis.bat
if "%R_CORREO%"=="FALLO" echo   Correo fallo: abre enviar-correo.bat (o crear-curva-demanda.bat si el archivo salio mal)
if "%R_CAPTURA%"=="FALLO" if "%R_TPL%"=="OK" echo   Captura fallo: abre enviar-tpl.bat
echo   El detalle de cada error esta en C:\bosnis\registros
echo.
pause
