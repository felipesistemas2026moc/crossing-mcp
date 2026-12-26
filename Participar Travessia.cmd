@echo off
setlocal
title Travessia - Compartilhar processamento 3D
set OPENBLAS_NUM_THREADS=1
set OMP_NUM_THREADS=1
"%~dp0.venv\Scripts\python.exe" -I -B "%~dp0ponte\distribuir.py"
if errorlevel 1 pause
