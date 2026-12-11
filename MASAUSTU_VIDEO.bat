@echo off
cd /d "%~dp0"
set PYTHONIOENCODING=utf-8
set API_URL=http://127.0.0.1:8000
echo Video secili gelir; otomatik baslamaz.
echo Baslat'a bastiktan sonra 5 ardisik kare dogrulanirsa onay talebi olusur.
set /p VIDEO=Video dosya yolu (bos birakilabilir): 
set VIDEO=%VIDEO:"=%
if "%VIDEO%"=="" (
  echo Uyari: Video yolu verilmedi. Kiosk video secmeden acilacak.
  py -3.12 masaustu/sofor_masaustu.py
) else (
  py -3.12 masaustu/sofor_masaustu.py --video "%VIDEO%"
)
pause
