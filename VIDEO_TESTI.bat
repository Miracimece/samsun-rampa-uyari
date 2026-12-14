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
echo Duraklari listelemek icin: py -3.12 yolo/kamera_istemci.py --duraklar
set DURAK_ID=
set /p DURAK_ID=Durak ID (bos = 4 / Canik Belediyesi): 
if "%DURAK_ID%"=="" set DURAK_ID=4
py -3.12 yolo/kamera_istemci.py --video "%VIDEO%" --durak %DURAK_ID%
pause
