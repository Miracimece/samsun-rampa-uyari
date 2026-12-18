@echo off
setlocal
cd /d "%~dp0"
set PYTHONUTF8=1
set "PY=python"
python -c "import sys; assert sys.version_info >= (3, 10); import pyodbc,uvicorn" >nul 2>&1
if errorlevel 1 set "PY=py -3.12"
%PY% scripts\sunum.py
if errorlevel 1 pause
