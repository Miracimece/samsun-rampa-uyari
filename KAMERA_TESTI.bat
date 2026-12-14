@echo off
cd /d "%~dp0"
set PYTHONIOENCODING=utf-8
set API_URL=http://127.0.0.1:8000/api/tespit
rem Gercek kamera icin MIN_GUVEN varsayilan 0.80 kullanilir.
rem Telefon/video testi icin gerekirse: set MIN_GUVEN=0.75
echo Duraklari listelemek icin: py -3.12 yolo/kamera_istemci.py --duraklar
set DURAK_ID=
set /p DURAK_ID=Durak ID (bos = 4 / Canik Belediyesi): 
if "%DURAK_ID%"=="" set DURAK_ID=4
py -3.12 yolo/kamera_istemci.py --durak %DURAK_ID%
pause
