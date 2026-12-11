@echo off
cd /d "%~dp0"
set PYTHONIOENCODING=utf-8
set API_URL=http://127.0.0.1:8000/api/tespit
rem Gerekirse MIN_GUVEN veya VIDEO ortam degiskenlerini calistirmadan once ayarlayin.
set VIDEO=%VIDEO:"=%
if "%VIDEO%"=="" (
  echo Uyari: VIDEO ortam degiskeni ayarlanmadigi icin varsayilan kamera modu kullanilacak.
  py -3.12 yolo/kamera_istemci.py
) else (
  echo Video: %VIDEO%
  py -3.12 yolo/kamera_istemci.py --video "%VIDEO%" --dongu
)
pause
