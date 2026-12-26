@echo off
setlocal
cd /d "%~dp0"
py -3.12 -V >nul 2>&1
if errorlevel 1 (
  python -I -B instalacao\instalar.py %*
) else (
  py -3.12 -I -B instalacao\instalar.py %*
)
set "codigo=%errorlevel%"
if "%~1"=="" pause
exit /b %codigo%
