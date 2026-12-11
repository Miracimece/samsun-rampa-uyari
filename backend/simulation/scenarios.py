"""Sunum için hazır, gerçek donanıma dokunmayan simülasyon senaryoları."""

from __future__ import annotations

from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class Senaryo:
    Kod: str
    Ad: str
    SinifAdi: str
    OtobusID: int
    DurakID: int
    GuvenSkoru: float
    Aciklama: str

    def sozluk(self) -> dict:
        return asdict(self)


SENARYOLAR: dict[str, Senaryo] = {
    "tekerleklisandalye_011": Senaryo(
        Kod="tekerleklisandalye_011",
        Ad="Tekerlekli sandalye — 55 SBB 011",
        SinifAdi="tekerleklisandalye",
        OtobusID=1,
        DurakID=4,
        GuvenSkoru=0.92,
        Aciklama=(
            "R11 (Omü–Ballıca) hattındaki 55 SBB 011 aracı için "
            "yazılımsal tespit; fiziksel rampa veya kamera kullanılmaz."
        ),
    )
}


def senaryo_bul(kod: str) -> Senaryo | None:
    return SENARYOLAR.get(str(kod).strip())


def senaryo_listesi() -> list[dict]:
    return [senaryo.sozluk() for senaryo in SENARYOLAR.values()]
