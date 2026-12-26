@echo off
setlocal
title Travessia - Central de filmes
"%~dp0.venv\Scripts\python.exe" -I -B "%~dp0ponte\central.py"
if errorlevel 1 pause
