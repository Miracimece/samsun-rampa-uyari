"""Senaryo doğrulama ve YOLO karar zinciriyle aynı eşikler.

Backend'in ``ultralytics``/``cv2`` bağımlılığı yoktur; yalnızca
``yolo/filtreler.py`` içindeki saf fonksiyonlar kullanılır.
"""

from __future__ import annotations

import sys
from pathlib import Path

PROJE_KOKU = Path(__file__).resolve().parents[2]
if str(PROJE_KOKU) not in sys.path:
    sys.path.insert(0, str(PROJE_KOKU))

from yolo.filtreler import (  # noqa: E402
    guven_gecerli_mi,
    sinif_kabul_ediliyor_mi,
)

from .scenarios import Senaryo  # noqa: E402


def skor_normalize(deger: float) -> float:
    """0.92 ve 92.0 aynı şekilde yüzdeye çevrilir; mevcut API kuralı korunur."""
    return round(deger * 100, 2) if deger <= 1.0 else round(deger, 2)


def senaryoyu_coz(senaryo: Senaryo, istek) -> dict:
    """İstekteki override'ları senaryoya uygular ve karar zincirini doğrular."""
    skor = skor_normalize(istek.GuvenSkoru)
    if not guven_gecerli_mi(istek.GuvenSkoru if istek.GuvenSkoru <= 1 else istek.GuvenSkoru / 100):
        raise ValueError(
            f"Güven skoru eşiğin altında (%{skor:.2f}). "
            "Bu tespit sürücüye gönderilmez."
        )
    if not sinif_kabul_ediliyor_mi(senaryo.SinifAdi):
        raise ValueError(
            f"'{senaryo.SinifAdi}' sınıfı YOLO kabul listesinde değil."
        )

    return {
        "SenaryoKodu": senaryo.Kod,
        "SinifAdi": senaryo.SinifAdi,
        "DurakID": int(istek.DurakID or senaryo.DurakID),
        "OtobusID": int(istek.OtobusID or senaryo.OtobusID),
        "GuvenSkoru": skor,
    }
