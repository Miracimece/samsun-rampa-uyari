@echo off
cd /d "%~dp0"
set PYTHONIOENCODING=utf-8
set API_URL=http://127.0.0.1:8000
echo Masaustu sofor kiosk baslatiliyor.
echo Ust cubuktan ses ac/kapat kullanilabilir.
py -3.12 masaustu/sofor_masaustu.py
pause
