"""Simülasyon oturumunun tek doğruluk kaynağı olan durum makinesi."""

from __future__ import annotations

BASLANGIC_DURUMU = "CREATED"

DURUMLAR: tuple[str, ...] = (
    "CREATED",
    "DETECTING",
    "DETECTED",
    "WAITING_DRIVER",
    "APPROVED",
    "REJECTED",
    "RAMP_OPENING",
    "RAMP_OPEN",
    "RAMP_CLOSING",
    "COMPLETED",
    "TIMEOUT",
    "CANCELLED",
    "HATA",
)

TERMINAL_DURUMLAR = frozenset({"COMPLETED", "TIMEOUT", "CANCELLED", "HATA"})

# Her geçiş açıkça listelenir; listede olmayan istek reddedilir.
GECISLER: dict[str, frozenset[str]] = {
    "CREATED": frozenset({"DETECTING", "CANCELLED", "HATA"}),
    "DETECTING": frozenset({"DETECTED", "CANCELLED", "HATA"}),
    "DETECTED": frozenset({"WAITING_DRIVER", "CANCELLED", "HATA"}),
    "WAITING_DRIVER": frozenset(
        {"APPROVED", "REJECTED", "TIMEOUT", "CANCELLED", "HATA"}
    ),
    "APPROVED": frozenset({"RAMP_OPENING", "CANCELLED", "HATA"}),
    "REJECTED": frozenset({"COMPLETED", "HATA"}),
    "RAMP_OPENING": frozenset({"RAMP_OPEN", "CANCELLED", "HATA"}),
    "RAMP_OPEN": frozenset({"RAMP_CLOSING", "CANCELLED", "HATA"}),
    "RAMP_CLOSING": frozenset({"COMPLETED", "CANCELLED", "HATA"}),
    "COMPLETED": frozenset(),
    "TIMEOUT": frozenset(),
    "CANCELLED": frozenset(),
    "HATA": frozenset(),
}


def gecis_gecerli_mi(onceki: str, yeni: str) -> bool:
    return yeni in GECISLER.get(onceki, frozenset())


def terminal_mi(durum: str) -> bool:
    return durum in TERMINAL_DURUMLAR


def aktif_mi(durum: str) -> bool:
    return durum in DURUMLAR and not terminal_mi(durum)


def dogrula_gecis(onceki: str, yeni: str) -> None:
    if onceki not in GECISLER:
        raise ValueError(f"Bilinmeyen kaynak durum: {onceki}")
    if yeni not in DURUMLAR:
        raise ValueError(f"Bilinmeyen hedef durum: {yeni}")
    if not gecis_gecerli_mi(onceki, yeni):
        raise ValueError(f"Geçersiz geçiş: {onceki} -> {yeni}")
