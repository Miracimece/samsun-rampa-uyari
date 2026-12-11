@echo off
cd /d "%~dp0"
set PYTHONIOENCODING=utf-8
set API_URL=http://127.0.0.1:8000/api/tespit
set /p VIDEO=Video dosya yolu: 
set VIDEO=%VIDEO:"=%
if "%VIDEO%"=="" (
  echo Hata: Video dosya yolu gerekli.
  pause
  exit /b 1
)
py -3.12 yolo/kamera_istemci.py --video "%VIDEO%"
pause
