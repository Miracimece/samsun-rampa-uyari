"""Gizli Tk köküyle video Başlat/Durdur akışını uçtan uca doğrular."""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ["MIN_GUVEN"] = "0.75"
os.environ["API_URL"] = "http://127.0.0.1:8000"
sys.argv = [
    "sofor_masaustu.py", "--video",
    str(Path.home() / "Downloads" / "tekerleklisandalye.mp4"),
]

import customtkinter as ctk  # noqa: E402

from masaustu.sofor_masaustu import SoforUygulamasi  # noqa: E402


def bekle(app: SoforUygulamasi, root: ctk.CTk, saniye: float) -> None:
    bitis = time.monotonic() + saniye
    while time.monotonic() < bitis:
        root.update()
        time.sleep(0.05)


root = ctk.CTk()
root.withdraw()
app = SoforUygulamasi(root)
try:
    # 1) Açılış: video seçili ama otomatik başlamamalı, kare gelmemeli.
    bekle(app, root, 2.0)
    assert app.video_dosyasi is not None, "--video seçili gelmedi"
    assert app.oynatiliyor is False, "Uygulama açılırken video otomatik başladı"
    assert app._kamera_imaj is None, "Açılışta önizlemeye kare geldi"
    print("acilis=OTOMATIK_BASLAMADI")

    # 2) Başlat: YOLO'lu kareler önizlemeye akmalı.
    app._video_baslat()
    baslangic = time.monotonic()
    while time.monotonic() - baslangic < 25:
        root.update()
        if app._kamera_imaj is not None:
            break
        time.sleep(0.05)
    assert app._kamera_imaj is not None, "Başlat sonrası kare gelmedi"
    assert app.oynatiliyor is True
    assert app.btn_video.cget("text") == "Durdur"
    print(f"baslat=KARE_GELDI ({time.monotonic()-baslangic:.1f}s)")

    # 3) Durdur: düğme geri Başlat'a dönmeli, kare kuyruğu boşalmalı.
    app._oynatmayi_durdur("Durduruldu")
    bekle(app, root, 1.0)
    assert app.oynatiliyor is False
    assert app.video_durdur is None
    assert app.btn_video.cget("text") == "Başlat"
    assert app.kamera_kuyrugu.empty(), "Durdur sonrası kuyrukta kare kaldı"
    print("durdur=KARE_AKISI_DURDU")

    # 4) Yeniden Başlat aynı dosyayla çalışmalı.
    app._video_baslat()
    baslangic = time.monotonic()
    while time.monotonic() - baslangic < 25:
        root.update()
        if app._kamera_imaj is not None:
            break
        time.sleep(0.05)
    assert app._kamera_imaj is not None, "Yeniden başlat sonrası kare gelmedi"
    print("yeniden_baslat=OK")
    print("Video Başlat/Durdur akışı doğrulandı.")
finally:
    app.kapat()
