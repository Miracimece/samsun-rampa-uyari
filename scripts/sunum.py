"""Samsun Rampa sunumu. Yalnızca bu çalıştırmanın açtığı sunucuyu kapatır."""
import os
import socket
import subprocess
import sys
import time
import threading
import uvicorn
import webbrowser
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
if not os.getenv("DB_CONNECTION_STRING"):
    os.environ["DB_CONNECTION_STRING"] = (
        r"DRIVER={ODBC Driver 17 for SQL Server};SERVER=lpc:.\SQLEXPRESS;"
        "DATABASE=SamsunRampaOtomasyonDB;Trusted_Connection=yes;"
    )
from database import baglanti_olustur

PORT = 8015
URL = f"http://127.0.0.1:{PORT}"


def durak_sec(cur):
    durak_degeri = os.getenv("DURAK_ID", "").strip()
    if not durak_degeri:
        cur.execute("SELECT DurakID, DurakAdi FROM Duraklar ORDER BY DurakAdi")
        print("\nSunumda kullanılacak durağı seçin:")
        for durak_id, durak_adi in cur.fetchall():
            print(f"{durak_id}: {durak_adi}")
        durak_degeri = input("Durak ID (zorunlu): ").strip()
    try:
        return int(durak_degeri)
    except ValueError as exc:
        raise RuntimeError("Geçerli bir durak ID girilmedi; sunum başlatılmadı.") from exc


def ekran_duzeni_sec():
    print("\nEkran düzeni: 1 = Tam ekran, 2 = Ayarlanabilir pencere (yan yana)")
    while True:
        secim = input("Seçim [1/2, boş = 1]: ").strip()
        if secim in ("", "1"):
            return False
        if secim == "2":
            return True
        print("Lütfen 1 veya 2 girin.")


def hazirla():
    print("SQL Server bağlantısı kontrol ediliyor...", flush=True)
    try:
        conn = baglanti_olustur()
    except Exception as exc:
        raise RuntimeError(f"SQL bağlantısı başarısız. ODBC ayrıntısı: {exc}") from exc
    print("SQL bağlantısı başarılı.")
    try:
        conn.autocommit = True
        cur = conn.cursor()
        cur.execute("SELECT DB_NAME(), OBJECT_ID('dbo.SimulasyonOturumlari'), COL_LENGTH('dbo.TespitLoglari','Kaynak')")
        db, sim, kaynak = cur.fetchone()
        if db != "SamsunRampaOtomasyonDB" or not sim or not kaynak:
            raise RuntimeError("Veritabanı adını ve 001/002 geçişlerini kontrol edin.")
        cur.execute("SELECT COUNT(*) FROM SimulasyonOturumlari WHERE Aktif=1")
        if cur.fetchone()[0]:
            raise RuntimeError("Aktif simülasyon var. Önce mevcut panelden tamamlayın.")
        cur.execute("SELECT definition FROM sys.check_constraints WHERE name='CK_TespitLoglari_Kaynak' AND parent_object_id=OBJECT_ID('dbo.TespitLoglari')")
        row = cur.fetchone()
        if not row:
            raise RuntimeError("Kaynak kısıtı bulunamadı. 002 geçişini kontrol edin.")
        if '4' not in row[0] or '3' not in row[0]:
            if input("Manuel ve video kayıtları için 003 SQL geçişi uygulansın mı? [E/H] ").strip().upper() != 'E':
                raise RuntimeError("Veritabanı değiştirilmedi. Video için 003 gerekiyor.")
            cur.execute((ROOT / 'backend/migrations/003_test_kaynaklari.sql').read_text('utf8'))
            while cur.nextset():
                pass
            print("003 uygulandı.")
        cur.execute("SELECT OtobusID FROM Otobusler WHERE REPLACE(Plaka,' ','')='55SBB011'")
        arac = cur.fetchone()
        if not arac:
            raise RuntimeError("55 SBB 011 bulunamadı.")
        durak = durak_sec(cur)
        cur.execute("SELECT DurakAdi FROM Duraklar WHERE DurakID=?", durak)
        ad = cur.fetchone()
        if not ad:
            raise RuntimeError("Durak bulunamadı.")
        cur.execute("SELECT COUNT(*) FROM TespitLoglari WHERE OtobusID=? AND OnayDurumu=0", arac[0])
        print(f"55 SBB 011 | {ad[0]} | Önceden bekleyen talep: {cur.fetchone()[0]}")
        cur.execute("SELECT ISNULL(MAX(LogID), 0) FROM TespitLoglari")
        son_log_id = int(cur.fetchone()[0])
        print("Sunum ekranı yalnızca bu başlatmadan sonraki talepleri gösterecek; eski kayıtlar korunur.")
        return arac[0], durak, son_log_id
    finally:
        conn.close()


def main():
    os.chdir(ROOT)
    video = Path.home() / "Downloads/tekerleklisandalye.mp4"
    if not video.is_file():
        video = ROOT / "videos/ornek_sandalye.mp4"
    if not video.is_file() or not (ROOT / 'best.pt').is_file():
        raise RuntimeError("Sunum videosu veya best.pt eksik.")
    subprocess.run([sys.executable, "-c", "import uvicorn,cv2,customtkinter,ultralytics"], check=True)
    with socket.socket() as kontrol:
        kontrol.bind(('127.0.0.1', PORT))
    with socket.socket() as kontrol:
        kontrol.settimeout(1)
        if kontrol.connect_ex(("127.0.0.1", 8000)) == 0:
            raise RuntimeError("8000 portu açık. İkinci backend başlatılmadı.")
    arac, durak, son_log_id = hazirla()
    pencere_modu = ekran_duzeni_sec()
    server = uvicorn.Server(uvicorn.Config("main:app", host="127.0.0.1", port=PORT))
    sunucu = threading.Thread(target=server.run, daemon=True)
    sunucu.start()
    try:
        for _ in range(40):
            if not sunucu.is_alive():
                raise RuntimeError("Backend açılamadı.")
            try:
                requests.get(URL + '/api/saglik', timeout=1).raise_for_status()
                break
            except requests.RequestException:
                time.sleep(.5)
        else:
            raise RuntimeError("Backend zaman aşımı.")
        for endpoint in ['/api/tespit-sayisi','/api/son-tespitler?bekleyen=true','/api/istatistikler?kaynak=video']:
            requests.get(URL + endpoint, timeout=10).raise_for_status()
        print("Panel", URL, "Video", video, flush=True)
        webbrowser.open(URL)
        if pencere_modu:
            print("Yan yana: şoför penceresini seçip Windows + Sağ Ok, "
                  "paneli seçip Windows + Sol Ok kullanın.", flush=True)
        env = dict(os.environ, API_URL=URL, MIN_GUVEN='0.75', DURAK_ID=str(durak),
                   SUNUM_OTOBUS_ID=str(arac), SUNUM_BASLANGIC_LOG_ID=str(son_log_id))
        komut = [sys.executable, 'masaustu/sofor_masaustu.py', '--video', str(video)]
        if pencere_modu:
            komut.append('--pencere')
        subprocess.run(komut, env=env, check=True)
        input("Paneli ve raporu inceleyebilirsiniz. Sunucuyu kapatmak için Enter.")
    finally:
        server.should_exit = True
        sunucu.join(timeout=15)


if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        print("Sunum başlatılamadı:", exc)
        sys.exit(1)
