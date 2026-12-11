"""SAMULAŞ resmi hatlarından entegre filo listesi üretir.

SAMULAŞ'ın herkese açık API'si hat, güzergâh ve sefer saatlerini verir;
plaka yayımlamaz. Bu yüzden resmi hat adları korunur, plakalar mevcut filo
formatına yakın (55 SBB 1xx) ve açıkça TEMSİLİ olarak üretilir. Gerçek
olduğu iddia edilen bir plaka üretilmez.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Iterable, Sequence
from urllib.request import Request, urlopen

SAMULAS_API = "https://samulas.com.tr/api/v1/lines/list_v2?page=1&limit=500"
HATLAR_JSON = Path(__file__).resolve().parent / "veriler" / "samulas_hatlar.json"
PLAKA_ON_EK = "55 SBB "
TEMSILI_BASLANGIC = 100
KAYNAK_ACIKLAMA = "SAMULAŞ resmi hatları; plakalar temsili (55 SBB 1xx)"


def hat_adi(hat: dict[str, Any]) -> str:
    """Canlı API (text) ve yerel snapshot (ad) alanlarını birleştirir."""
    return str(hat.get("ad") or hat.get("text") or "").strip()


def hat_kodu(hat: dict[str, Any]) -> str:
    """HatKodu sütunu 50 karakter olduğu için güvenli kırpma yapar."""
    return hat_adi(hat)[:50]


def canli_hatlari_cek(
    url: str = SAMULAS_API, timeout: int = 15
) -> list[dict[str, Any]]:
    """SAMULAŞ resmi hat listesini API'den okur."""
    istek = Request(url, headers={"User-Agent": "SamsunRampaOtomasyon/1.4"})
    with urlopen(istek, timeout=timeout) as cevap:
        govde = json.loads(cevap.read().decode("utf-8"))
    satirlar = govde.get("data", {}).get("data", [])
    if not isinstance(satirlar, list):
        raise ValueError("SAMULAŞ API beklenen hat listesini döndürmedi.")
    return [s for s in satirlar if isinstance(s, dict) and hat_adi(s)]


def hatlari_yukle(
    canli: bool = True, url: str = SAMULAS_API
) -> tuple[list[dict[str, Any]], str]:
    """Önce canlı API'yi dener; erişilemezse yerel resmi snapshot'a düşer."""
    if canli:
        try:
            return canli_hatlari_cek(url), url
        except (OSError, ValueError, json.JSONDecodeError):
            pass
    if not HATLAR_JSON.exists():
        raise FileNotFoundError(f"SAMULAŞ hat snapshot'ı bulunamadı: {HATLAR_JSON}")
    veri = json.loads(HATLAR_JSON.read_text(encoding="utf-8"))
    return list(veri.get("hatlar", [])), str(
        veri.get("kaynak", "yerel SAMULAŞ snapshot'ı")
    )


def temsili_plaka(sira: int, kullanilan: set[str]) -> tuple[str, int]:
    """Mevcut plakalarla çakışmayan bir temsili plaka ve sonraki sıra döner."""
    while True:
        plaka = f"{PLAKA_ON_EK}{TEMSILI_BASLANGIC + sira:03d}"
        if plaka not in kullanilan:
            return plaka, sira + 1
        sira += 1


def filo_satirlari(
    hatlar: Iterable[dict[str, Any]],
    mevcut_plakalar: Sequence[str] = (),
    mevcut_hat_kodlari: Sequence[str] = (),
) -> list[dict[str, Any]]:
    """Her yeni resmi hat için bir entegre araç satırı üretir (idempotent)."""
    kullanilan = {str(p).strip() for p in mevcut_plakalar}
    bilinen_kodlar = {str(k).strip()[:50] for k in mevcut_hat_kodlari}
    satirlar: list[dict[str, Any]] = []
    sira = 0

    for hat in hatlar:
        kod = hat_kodu(hat)
        if not kod or kod in bilinen_kodlar:
            continue
        bilinen_kodlar.add(kod)
        plaka, sira = temsili_plaka(sira, kullanilan)
        kullanilan.add(plaka)
        satirlar.append({"Plaka": plaka, "HatKodu": kod, "Temsili": True})

    return satirlar
