"""Video -> YOLO -> API -> SSE -> onay -> rampa akışını başsız doğrular."""

from __future__ import annotations

import logging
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
import requests  # noqa: E402

from masaustu.sofor_masaustu import API_URL, SoforUygulamasi  # noqa: E402


class Sayac(logging.Handler):
    def __init__(self) -> None:
        super().__init__()
        self.tclerror = 0

    def emit(self, record: logging.LogRecord) -> None:
        if "eski Tk görseli" in record.getMessage() or "TclError" in record.getMessage():
            self.tclerror += 1


sayac = Sayac()
logging.getLogger("sofor_masaustu").addHandler(sayac)


def bekle(app: SoforUygulamasi, root: ctk.CTk, saniye: float, kosul) -> bool:
    bitis = time.monotonic() + saniye
    while time.monotonic() < bitis:
        root.update()
        if kosul():
            return True
        time.sleep(0.05)
    return False


root = ctk.CTk()
root.withdraw()
app = SoforUygulamasi(root)
try:
    onceki_id = max(
        int(log["LogID"]) for log in requests.get(API_URL + "/api/son-tespitler", timeout=5).json()
    )
    bekle(app, root, 2.0, lambda: False)
    assert app.oynatiliyor is False
    assert app._onizleme_imaj is None
    assert sayac.tclerror == 0, f"Açılışta {sayac.tclerror} Tk hatası"
    print("acilis=TEMIZ (kare yok, Tk hatasi yok)")

    app._video_baslat()
    kare = bekle(app, root, 30, lambda: app._kamera_imaj is not None)
    assert kare, "Önizlemeye kare gelmedi"
    print(f"onizleme=KARE_GELDI ({app._kamera_imaj._size})")

    talep = bekle(app, root, 30, lambda: app.aktif_log is not None)
    assert talep, "SSE ile onay talebi gelmedi"
    log_id = int(app.aktif_log["LogID"])
    assert log_id > onceki_id, "Yeni tespit kaydı oluşmadı"
    print(f"sse=ONAY_TALEBI LogID={log_id}")

    app.onay_gonder(True)
    onaylandi = bekle(app, root, 15, lambda: app.durum == "acildi")
    assert onaylandi, f"Onay sonucu gelmedi (durum={app.durum})"

    logs = requests.get(API_URL + "/api/son-tespitler", timeout=5).json()
    kayit = next(log for log in logs if int(log["LogID"]) == log_id)
    assert int(kayit["OnayDurumu"]) == 1, kayit
    assert kayit["RampaAktifEdildi"] is True, kayit
    print(
        f"rampa=ACILDI LogID={log_id} OnayDurumu={kayit['OnayDurumu']} "
        f"RampaAktifEdildi={kayit['RampaAktifEdildi']}"
    )
    print(f"tk_hatalari={sayac.tclerror}")
    assert sayac.tclerror == 0, f"{sayac.tclerror} Tk hatası oluştu"
    print("Uçtan uca rampa akışı doğrulandı.")
finally:
    app.kapat()
