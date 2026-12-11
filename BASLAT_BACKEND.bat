@echo off
cd /d "%~dp0"
set PYTHONIOENCODING=utf-8
echo Backend baslatiliyor: http://127.0.0.1:8000
py -3.12 -m uvicorn main:app --app-dir backend --host 127.0.0.1 --port 8000
pause
