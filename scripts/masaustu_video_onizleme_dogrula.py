"""Gizli Tk köküyle masaüstü video+YOLO önizlemesini uçtan uca doğrular."""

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
import numpy as np  # noqa: E402

from masaustu.sofor_masaustu import SoforUygulamasi  # noqa: E402

root = ctk.CTk()
root.withdraw()
app = SoforUygulamasi(root)
baslangic = time.monotonic()
try:
    while time.monotonic() - baslangic < 20:
        root.update()
        if app._kamera_imaj is not None:
            break
        time.sleep(0.05)
    if app._kamera_imaj is None:
        raise SystemExit("Önizlemeye hiç kare gelmedi.")

    goruntu = np.asarray(app._kamera_imaj._light_image.convert("RGB"))
    yesil = np.count_nonzero(
        (goruntu[:, :, 1] > 180) & (goruntu[:, :, 0] < 100) & (goruntu[:, :, 2] < 100)
    )
    sure = time.monotonic() - baslangic
    print(f"ilk_kare={sure:.1f}s boyut={goruntu.shape[1]}x{goruntu.shape[0]} yesil_piksel={yesil}")
    if yesil < 10:
        raise SystemExit("Önizlemede yeşil YOLO kutusu bulunamadı.")
    print("Masaüstü video+YOLO önizlemesi doğrulandı.")
finally:
    app.kapat()
