@echo off
setlocal
title Crossing - Conexoes
chcp 65001 >nul
"%SystemRoot%\System32\OpenSSH\ssh.exe" -tt -o BatchMode=yes -o StrictHostKeyChecking=yes -o ConnectTimeout=10 crossing-host sudo -n -u crossing-muse -- /usr/bin/python3 -I -B /opt/crossing-muse/remoto/consentimento.py
if errorlevel 1 echo Nao foi possivel consultar o servidor autorizado. Verifique a rede da empresa.
echo.
pause
endlocal
