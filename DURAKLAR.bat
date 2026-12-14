@echo off
cd /d "%~dp0"
set PYTHONIOENCODING=utf-8
set API_URL=http://127.0.0.1:8000/api/tespit
echo Durak listesi backend'den okunuyor...
py -3.12 yolo/kamera_istemci.py --duraklar
pause
