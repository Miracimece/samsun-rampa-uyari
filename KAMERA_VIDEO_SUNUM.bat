@echo off
setlocal
cd /d "%~dp0"
set PYTHONIOENCODING=utf-8
set API_URL=http://127.0.0.1:8000/api/tespit
rem Gerekirse MIN_GUVEN veya VIDEO ortam degiskenlerini calistirmadan once ayarlayin.
set VIDEO=%VIDEO:"=%
echo Duraklari listelemek icin: py -3.12 yolo/kamera_istemci.py --duraklar
set DURAK_ID=
set /p DURAK_ID=Durak ID (bos = 4 / Canik Belediyesi): 
if "%DURAK_ID%"=="" set DURAK_ID=4
if "%VIDEO%"=="" (
  echo Uyari: VIDEO ortam degiskeni ayarlanmadigi icin varsayilan kamera modu kullanilacak.
  py -3.12 yolo/kamera_istemci.py --durak %DURAK_ID%
) else (
  if not defined MIN_GUVEN set MIN_GUVEN=0.75
  echo Video: %VIDEO%
  py -3.12 yolo/kamera_istemci.py --video "%VIDEO%" --dongu --durak %DURAK_ID%
)
pause
