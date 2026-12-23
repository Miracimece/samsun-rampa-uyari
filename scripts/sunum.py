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


def port_8000_kontrol():
    """Mevcut rampa backend'ini engelle; bilinmeyen servisi kapatma veya varsayma."""
    with socket.socket() as kontrol:
        kontrol.settimeout(1)
        if kontrol.connect_ex(("127.0.0.1", 8000)) != 0:
            return
    try:
        spec = requests.get("http://127.0.0.1:8000/openapi.json", timeout=2)
        if spec.ok and spec.json().get("info", {}).get("title") == "Rampa Uyarı Sistemi API":
            raise RuntimeError("8000 portunda Rampa backend'i zaten çalışıyor. "
                               "Aynı veritabanına ikinci backend başlatılmadı.")
        kayitlar = requests.get("http://127.0.0.1:8000/api/son-tespitler", timeout=2)
        if kayitlar.ok and isinstance(kayitlar.json(), list):
            raise RuntimeError("8000 portunda olası bir Rampa backend'i var. "
                               "İkinci backend başlatılmadı.")
    except (requests.RequestException, ValueError) as exc:
        raise RuntimeError("8000 portundaki servis güvenle tanımlanamadı; "
                           "ikinci backend başlatılmadı.") from exc

    from tkinter import Tk, messagebox
    root = Tk()
    root.withdraw()
    try:
        devam = messagebox.askyesno(
            "8000 portu kullanılıyor",
            "8000 portunda başka bir uygulama var. Bu uygulama kapatılmayacak.\n\n"
            "Bu servisin başka bir Rampa backend'i olmadığından emin misiniz?\n"
            "Eminseniz sunumu 8015 portunda başlatabilirsiniz.",
            parent=root,
        )
    finally:
        root.destroy()
    if not devam:
        raise RuntimeError("Sunum iptal edildi; diğer uygulamaya dokunulmadı.")


def ekran_duzeni_sec():
    import customtkinter as ctk

    ctk.set_appearance_mode("light")
    pencere = ctk.CTk()
    pencere.title("Samsun Ulaşım — Ekran düzeni")
    pencere.geometry("520x300")
    pencere.resizable(False, False)
    pencere.configure(fg_color="#f4f6fa")
    sonuc = [None]

    def sec(pencere_modu):
        sonuc[0] = pencere_modu
        pencere.destroy()

    ctk.CTkLabel(pencere, text="Sunum ekranını seçin",
                 font=("Segoe UI", 22, "bold"), text_color="#0f172a").pack(pady=(28, 6))
    ctk.CTkLabel(pencere, text="Sergide kullanacağınız düzene göre seçebilirsiniz.",
                 font=("Segoe UI", 13), text_color="#64748b").pack(pady=(0, 22))
    ctk.CTkButton(pencere, text="Tam ekran", width=320, height=42,
                  fg_color="#0284c7", hover_color="#0369a1",
                  command=lambda: sec(False)).pack(pady=(0, 10))
    ctk.CTkButton(pencere, text="Ayarlanabilir pencere · Yan yana", width=320, height=42,
                  fg_color="#ffffff", hover_color="#e2e8f0", text_color="#0f172a",
                  border_width=1, border_color="#cbd5e1",
                  command=lambda: sec(True)).pack()
    ctk.CTkLabel(pencere, text="Kapatırsanız sunum başlamaz.",
                 font=("Segoe UI", 11), text_color="#64748b").pack(pady=(16, 0))
    pencere.protocol("WM_DELETE_WINDOW", pencere.destroy)
    pencere.mainloop()
    return sonuc[0]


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
        cur.execute("SELECT COUNT(*) FROM TespitLoglari WHERE OtobusID=? AND OnayDurumu=0", arac[0])
        print(f"55 SBB 011 | Önceden bekleyen talep: {cur.fetchone()[0]}")
        cur.execute("SELECT ISNULL(MAX(LogID), 0) FROM TespitLoglari")
        son_log_id = int(cur.fetchone()[0])
        print("Sunum ekranı yalnızca bu başlatmadan sonraki talepleri gösterecek; eski kayıtlar korunur.")
        return arac[0], son_log_id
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
    port_8000_kontrol()
    arac, son_log_id = hazirla()
    pencere_modu = ekran_duzeni_sec()
    if pencere_modu is None:
        print("Sunum iptal edildi.")
        return
    from main import app
    app.state.sunum_baglami = {"OtobusID": arac, "BaslangicLogID": son_log_id}
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=PORT))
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
        env = dict(os.environ, API_URL=URL, MIN_GUVEN='0.75',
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
