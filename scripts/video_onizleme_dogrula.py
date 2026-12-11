"""Gerçek video + gerçek modelle masaüstü önizleme çizimini doğrular.

Kiosk açmadan çalışır; işaretli bir örnek kare logs/ altına yazar.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("MIN_GUVEN", "0.75")

import cv2  # noqa: E402
from ultralytics import YOLO  # noqa: E402

from masaustu.sofor_masaustu import video_kare_isaretle  # noqa: E402
from yolo import kamera_istemci as kc  # noqa: E402

VIDEO = Path(os.environ.get("VIDEO_DOSYASI", str(Path.home() / "Downloads" / "tekerleklisandalye.mp4")))
KARE_SAYISI = 60


def main() -> None:
    if not VIDEO.is_file():
        raise SystemExit(f"Video bulunamadı: {VIDEO}")
    if not Path(kc.MODEL_YOLU).is_file():
        raise SystemExit(f"Model bulunamadı: {kc.MODEL_YOLU}")

    model = YOLO(kc.MODEL_YOLU)
    kabul = kc.kabul_edilen_sinifler(model.names)
    kati = kc.kati_geometri_sinifler(model.names)
    capture = cv2.VideoCapture(str(VIDEO))
    if not capture.isOpened():
        raise SystemExit(f"Video açılamadı: {VIDEO}")

    kutulu_kare = 0
    en_yuksek = 0.0
    ornek = None
    try:
        for _ in range(KARE_SAYISI):
            ok, kare = capture.read()
            if not ok:
                break
            sonuc = model(kare, conf=kc.MODEL_CONF, verbose=False)[0]
            isaretli, guvenler = video_kare_isaretle(
                kare, sonuc.boxes, model.names, kabul, kati, kc.MIN_GUVEN
            )
            if guvenler:
                kutulu_kare += 1
                en_yuksek = max(en_yuksek, max(guvenler))
                if ornek is None:
                    ornek = isaretli
    finally:
        capture.release()

    print(
        f"video={VIDEO.name} model={Path(kc.MODEL_YOLU).name} "
        f"esik=%{kc.MIN_GUVEN*100:.0f} kare={KARE_SAYISI} "
        f"kutulu_kare={kutulu_kare} en_yuksek_guven=%{en_yuksek*100:.1f}"
    )
    if ornek is None:
        raise SystemExit("Hiç kutu çizilmedi; önizleme doğrulanamadı.")
    cikti = ROOT / "logs" / "ornek_yolo_onizleme.jpg"
    cv2.imwrite(str(cikti), ornek)
    print(f"ornek_kare={cikti}")


if __name__ == "__main__":
    main()
