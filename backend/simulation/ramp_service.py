"""Rampa fazlarının yazılımsal karşılığı.

Bu modül hiçbir donanım sürücüsü çağırmaz; yalnızca durumları ve
kullanıcıya gösterilecek metinleri üretir. "Rampa açıldı" ifadesi her
zaman simülasyon olduğu belirtilerek gösterilir.
"""

from __future__ import annotations

RAMPADA_DURUMLARI = frozenset(
    {"APPROVED", "RAMP_OPENING", "RAMP_OPEN", "RAMP_CLOSING"}
)

_RAMPA_METINLERI = {
    "CREATED": "Hazırlanıyor",
    "DETECTING": "Tespit işleniyor",
    "DETECTED": "Tespit doğrulandı",
    "WAITING_DRIVER": "Şoför onayı bekleniyor",
    "APPROVED": "Onay alındı",
    "REJECTED": "Şoför reddetti",
    "RAMP_OPENING": "Rampa açılıyor (simülasyon)",
    "RAMP_OPEN": "Rampa açık (simülasyon)",
    "RAMP_CLOSING": "Rampa kapanıyor (simülasyon)",
    "COMPLETED": "Tamamlandı",
    "TIMEOUT": "Zaman aşımı",
    "CANCELLED": "İptal edildi",
    "HATA": "Hata",
}


def rampa_durumu(durum: str) -> str:
    return _RAMPA_METINLERI.get(durum, "Bilinmiyor")


def rampa_hareketli_mi(durum: str) -> bool:
    return durum in RAMPADA_DURUMLARI
