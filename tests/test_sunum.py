"""Yerel video ve gerçek modelle prova. SQL Server'a yazmaz."""
import os
from pathlib import Path
from types import SimpleNamespace

import pytest


def test_port_8000_mevcut_rampa_backendini_engeller(monkeypatch):
    from scripts import sunum

    class Soket:
        def __enter__(self): return self
        def __exit__(self, *args): pass
        def settimeout(self, value): pass
        def connect_ex(self, adres): return 0

    monkeypatch.setattr(sunum.socket, "socket", lambda: Soket())
    monkeypatch.setattr(sunum.requests, "get", lambda *a, **k: SimpleNamespace(
        ok=True, json=lambda: {"info": {"title": "Rampa Uyarı Sistemi API"}}
    ))
    with pytest.raises(RuntimeError, match="zaten çalışıyor"):
        sunum.port_8000_kontrol()


def test_port_8000_baska_servis_icin_onay_ister(monkeypatch):
    import tkinter
    from tkinter import messagebox
    from scripts import sunum

    class Soket:
        def __enter__(self): return self
        def __exit__(self, *args): pass
        def settimeout(self, value): pass
        def connect_ex(self, adres): return 0

    class Pencere:
        def withdraw(self): pass
        def destroy(self): pass

    monkeypatch.setattr(sunum.socket, "socket", lambda: Soket())
    monkeypatch.setattr(sunum.requests, "get", lambda *a, **k: SimpleNamespace(ok=False))
    monkeypatch.setattr(tkinter, "Tk", Pencere)
    monkeypatch.setattr(messagebox, "askyesno", lambda *a, **k: True)
    assert sunum.port_8000_kontrol() is None
    monkeypatch.setattr(messagebox, "askyesno", lambda *a, **k: False)
    with pytest.raises(RuntimeError, match="iptal edildi"):
        sunum.port_8000_kontrol()


def test_port_8000_erisilemeyen_servis_icin_guvenli_durur(monkeypatch):
    import requests
    from scripts import sunum

    class Soket:
        def __enter__(self): return self
        def __exit__(self, *args): pass
        def settimeout(self, value): pass
        def connect_ex(self, adres): return 0

    def hatali_istek(*args, **kwargs):
        raise requests.Timeout()

    monkeypatch.setattr(sunum.socket, "socket", lambda: Soket())
    monkeypatch.setattr(sunum.requests, "get", hatali_istek)
    with pytest.raises(RuntimeError, match="güvenle tanımlanamadı"):
        sunum.port_8000_kontrol()


def test_yerel_fontlar_ve_tum_sayfalar(client):
    for yol in ["/", "/sofor", "/rapor", "/simulasyon"]:
        cevap = client.get(yol)
        assert cevap.status_code == 200
        assert "/static/fonts/fonts.css" in cevap.text
        assert "fonts.googleapis.com" not in cevap.text
    for ad in ["fonts.css", "PlusJakartaSans.ttf", "JetBrainsMono.ttf", "MaterialIconsRound.otf"]:
        assert client.get("/static/fonts/" + ad).status_code == 200


def test_ekran_duzeni_secimi(monkeypatch):
    import customtkinter as ctk
    from scripts.sunum import ekran_duzeni_sec

    secim = {"metin": None}
    dugmeler = {}

    class Pencere:
        def title(self, *a): pass
        def geometry(self, *a): pass
        def resizable(self, *a): pass
        def configure(self, *a, **k): pass
        def protocol(self, *a): pass
        def destroy(self): pass
        def mainloop(self):
            if secim["metin"]:
                dugmeler[secim["metin"]]()

    class Eleman:
        def __init__(self, *a, **k):
            if "command" in k:
                dugmeler[k["text"]] = k["command"]
        def pack(self, *a, **k): pass

    monkeypatch.setattr(ctk, "CTk", Pencere)
    monkeypatch.setattr(ctk, "CTkLabel", Eleman)
    monkeypatch.setattr(ctk, "CTkButton", Eleman)
    monkeypatch.setattr(ctk, "set_appearance_mode", lambda *_: None)
    secim["metin"] = "Tam ekran"
    assert ekran_duzeni_sec() is False
    secim["metin"] = "Ayarlanabilir pencere · Yan yana"
    assert ekran_duzeni_sec() is True
    secim["metin"] = None
    assert ekran_duzeni_sec() is None


def test_ortak_durak_secimi_dogrulanir(client):
    assert client.put("/api/secili-durak", json={"DurakID": 1}).json() == {"DurakID": 1}
    assert client.get("/api/secili-durak").json() == {"DurakID": 1}
    assert client.put("/api/secili-durak", json={"DurakID": 999}).status_code == 404
    assert client.get("/api/secili-durak").json() == {"DurakID": 1}
    assert client.put("/api/secili-durak", json={"DurakID": 4}).json() == {"DurakID": 4}
    assert client.get("/api/secili-durak").json() == {"DurakID": 4}


def test_sunum_baglami_arac_secimini_ve_baslangic_sinirini_korur(client, monkeypatch):
    from main import app
    import olay_bus

    olaylar = []
    monkeypatch.setattr(olay_bus, "yayinla", lambda tur, veri: olaylar.append((tur, veri)))
    monkeypatch.setattr(app.state, "sunum_baglami", None, raising=False)
    assert client.get("/api/sunum-baglami").json() is None
    assert client.put("/api/sunum-baglami/arac", json={"OtobusID": 1}).status_code == 409
    app.state.sunum_baglami = {"OtobusID": 1, "BaslangicLogID": 150}
    assert client.put("/api/sunum-baglami/arac", json={"OtobusID": 999}).status_code == 404
    assert client.get("/api/sunum-baglami").json() == {"OtobusID": 1, "BaslangicLogID": 150}
    assert client.put("/api/sunum-baglami/arac", json={"OtobusID": 2}).json() == {
        "OtobusID": 2, "BaslangicLogID": 150
    }
    assert olaylar == [("sunum_baglami", {"OtobusID": 2, "BaslangicLogID": 150})]


@pytest.mark.skipif(not os.getenv("PROVA_VIDEO"), reason="Prova için PROVA_VIDEO belirtin")
def test_sunum_video_onay(client):
    import cv2
    from ultralytics import YOLO
    from yolo import filtreler as fl

    model = YOLO(str(Path(__file__).resolve().parents[1] / "best.pt"))
    kabul = fl.kabul_edilen_sinifler(model.names)
    kati = fl.kati_geometri_sinifler(model.names)
    video = cv2.VideoCapture(os.environ["PROVA_VIDEO"])
    seri = 0
    try:
        assert video.isOpened()
        for kare in range(1, 901):
            ok, x = video.read()
            if not ok:
                break
            h, w = x.shape[:2]
            r = model(x, conf=fl.MODEL_CONF, verbose=False)[0]
            skor = max((float(b.conf[0]) for b in r.boxes if int(b.cls[0]) in kabul
                        and fl.kutu_gecerli_mi(b, w, h, int(b.cls[0]) in kati)[0]), default=0)
            seri = seri + 1 if skor >= 0.75 else 0
            if seri >= fl.ARDISIK_KARE_ESIGI:
                break
        assert seri >= fl.ARDISIK_KARE_ESIGI
    finally:
        video.release()
    print(f"kare={kare} skor={skor:.4f}")
    t = client.post("/api/tespit", json=dict(OtobusID=1, DurakID=4, Kaynak=4, YoloGuvenSkoru=skor))
    t.raise_for_status()
    lid = t.json()["LogID"]
    url = "/api/son-tespitler?bekleyen=true&otobus_id=1"
    assert client.get(url).json()[0]["LogID"] == lid
    client.post("/api/rampa-onay", json=dict(LogID=lid, Onay=True)).raise_for_status()
    assert not client.get(url).json()
    assert client.get("/api/son-tespitler?otobus_id=1").json()[0]["RampaAktifEdildi"]
    assert client.get("/api/istatistikler?kaynak=video").json()["onaylanan"] == 1
