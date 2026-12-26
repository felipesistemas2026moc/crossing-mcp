@echo off
setlocal
title Travessia - API local para assistentes
"%~dp0.venv\Scripts\python.exe" -I -B "%~dp0ponte\abrir_api.py" %*
if errorlevel 1 pause
