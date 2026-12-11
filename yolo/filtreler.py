"""YOLO karar zincirinin bağımlılıksız (cv2/ultralytics içermeyen) çekirdeği.

Bu modül yalnızca saf fonksiyonlar ve eşikler tutar. Hem canlı kamera
istemcisi hem de backend simülasyon servisi aynı kuralları kullanır; böylece
"simülasyonda kabul edilen ama gerçek tespitte reddedilen" bir sınıf oluşmaz.
"""

from __future__ import annotations

import os
import re
from collections.abc import Mapping, Sequence
from typing import Any

MIN_GUVEN = float(os.getenv("MIN_GUVEN", "0.80"))
MODEL_CONF = 0.25
MIN_ALAN_ORANI = 0.005
MAX_ALAN_ORANI = 0.85
MIN_EN_BOY = 0.55
MAX_EN_BOY = 3.5
DIGER_MIN_EN_BOY = 0.15
DIGER_MAX_EN_BOY = 5.0
ARDISIK_KARE_ESIGI = 5
BEKLEME_SANIYE = float(os.getenv("BEKLEME_SANIYE", "10"))

# Sınıf kimliklerine güvenilmez; model yeniden eğitildiğinde sıra değişebilir.
KABUL_EDILEN_ADLAR = {
    "tekerleklisandalye",
    "tekerlekli sandalye",
    "wheelchair",
    "powered wheelchair",
    "electric wheelchair",
    "mobility scooter",
    "scooter",
    "engelli araci",
    "yurutec",
    "walker",
    "rollator",
}
RED_EDILEN_ADLAR = {
    "insan",
    "person",
    "bebek arabasi",
    "baby stroller",
    "stroller",
    "market arabasi",
    "shopping cart",
    "shopping trolley",
    "trolley",
}
KATI_GEOMETRI_ADLAR = {
    "tekerleklisandalye",
    "tekerlekli sandalye",
    "wheelchair",
    "powered wheelchair",
    "electric wheelchair",
}


def sinif_adi_normal(ad: str) -> str:
    """Sınıf adını Türkçe karakterlere duyarsız, karşılaştırılabilir biçime getirir."""
    normal = str(ad).replace("İ", "I").replace("ı", "I").casefold()
    for kaynak, hedef in (("ğ", "g"), ("ü", "u"), ("ş", "s"), ("ö", "o"), ("ç", "c")):
        normal = normal.replace(kaynak, hedef)
    return " ".join(re.sub(r"[^a-z0-9]+", " ", normal).split())


def _sinif_ciftleri(
    siniflar: Mapping[int, str] | Sequence[str],
) -> list[tuple[int, str]]:
    if isinstance(siniflar, Mapping):
        return [(int(kimlik), str(ad)) for kimlik, ad in siniflar.items()]
    return [(kimlik, str(ad)) for kimlik, ad in enumerate(siniflar)]


def kabul_edilen_sinifler(
    siniflar: Mapping[int, str] | Sequence[str],
) -> set[int]:
    """Modeldeki kabul edilen engelli araç sınıflarının kimliklerini döndürür."""
    return {
        kimlik
        for kimlik, ad in _sinif_ciftleri(siniflar)
        if sinif_adi_normal(ad) in KABUL_EDILEN_ADLAR
    }


def red_edilen_sinifler(
    siniflar: Mapping[int, str] | Sequence[str],
) -> set[int]:
    """Modeldeki açıkça reddedilen sınıfların kimliklerini döndürür."""
    return {
        kimlik
        for kimlik, ad in _sinif_ciftleri(siniflar)
        if sinif_adi_normal(ad) in RED_EDILEN_ADLAR
    }


def kati_geometri_sinifler(
    siniflar: Mapping[int, str] | Sequence[str],
) -> set[int]:
    """İnsan silueti filtresinin uygulanacağı sandalye benzeri sınıflar."""
    return {
        kimlik
        for kimlik, ad in _sinif_ciftleri(siniflar)
        if sinif_adi_normal(ad) in KATI_GEOMETRI_ADLAR
    }


def guven_gecerli_mi(guven: float) -> bool:
    """Güven kararını tek noktadan verir; kamera ve simülasyon aynı eşiği kullanır."""
    return guven >= MIN_GUVEN


def kutu_cizilecek_mi(guven: float, gecerli: bool) -> bool:
    """Kare yalnızca doğrulanmış engelli aracına çizilir."""
    return guven_gecerli_mi(guven) and gecerli


def kutu_gecerli_mi(
    box: Any, frame_w: int, frame_h: int, kati_geometri: bool = True
) -> tuple[bool, str]:
    """Kutu boyutunu ve oranını kontrol edip (sonuç, gerekçe) döndürür."""
    x1, y1, x2, y2 = box.xyxy[0].tolist()
    kutu_w = x2 - x1
    kutu_h = y2 - y1
    kutu_alan = kutu_w * kutu_h
    frame_alan = frame_w * frame_h

    alan_orani = kutu_alan / frame_alan
    if alan_orani < MIN_ALAN_ORANI:
        return False, "Cok kucuk"
    if alan_orani > MAX_ALAN_ORANI:
        return False, "Cok buyuk"

    min_en_boy = MIN_EN_BOY if kati_geometri else DIGER_MIN_EN_BOY
    max_en_boy = MAX_EN_BOY if kati_geometri else DIGER_MAX_EN_BOY
    en_boy = kutu_w / max(kutu_h, 1)
    if en_boy < min_en_boy:
        return False, f"Dikey siluet (en/boy: {en_boy:.2f} < {min_en_boy})"
    if en_boy > max_en_boy:
        return False, f"Asiri yatay (en/boy: {en_boy:.2f} > {max_en_boy})"

    return True, "Gecerli"


def sinif_kabul_ediliyor_mi(ad: str) -> bool:
    """Senaryodaki sınıf adının kabul edilip edilmeyeceğini tek noktadan sorar."""
    return sinif_adi_normal(ad) in KABUL_EDILEN_ADLAR
