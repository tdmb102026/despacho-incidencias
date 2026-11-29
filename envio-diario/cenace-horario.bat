@echo off
rem GESTION EMPRESAS (nube CENACE): llena cada hora la desconexion de E.E.AMBATO con |R - Ref| de DemandaMaxima
cd /d C:\bosnis
C:\Python34\python.exe cenace_horario.py %*
pause
