from datetime import datetime
from pydantic import BaseModel, Field


class TespitIstek(BaseModel):
    Kaynak: int = Field(default=1, strict=True, ge=1, le=4)
    DurakID: int = Field(..., gt=0, le=2147483647, strict=True)
    OtobusID: int = Field(..., gt=0, le=2147483647, strict=True)
    YoloGuvenSkoru: float = Field(..., ge=0.0, le=100.0, strict=True)

    model_config = {
        "json_schema_extra": {
            "example": {"DurakID": 1, "OtobusID": 1, "YoloGuvenSkoru": 0.92}
        }
    }


class TespitCevap(BaseModel):
    basarili: bool
    mesaj: str
    LogID: int


class RampaOnayIstek(BaseModel):
    LogID: int = Field(..., gt=0, le=2147483647, strict=True)
    Onay: bool = Field(strict=True)

    model_config = {
        "json_schema_extra": {"example": {"LogID": 1, "Onay": True}}
    }


class RampaOnayCevap(BaseModel):
    basarili: bool
    mesaj: str
    LogID: int
    OnayDurumu: int


class SonTespit(BaseModel):
    LogID: int
    DurakAdi: str
    Plaka: str
    TespitZamani: datetime
    YoloGuvenSkoru: float
    RampaAktifEdildi: bool
    OnayDurumu: int = 0
    OnayZamani: datetime | None = None
    # 1 kamera, 2 simülasyon, 3 manuel test, 4 video.
    Kaynak: int = 1
    SistemKapatti: bool = False


class DurakBilgi(BaseModel):
    DurakID: int
    DurakAdi: str
    KonumIlce: str | None = None
    Koordinat: str | None = None


class OtobusBilgi(BaseModel):
    OtobusID: int
    Plaka: str
    HatKodu: str | None = None


class GunlukIstatistik(BaseModel):
    Tarih: str
    Toplam: int
    Onaylanan: int


class DurakIstatistik(BaseModel):
    DurakAdi: str
    Toplam: int
    Onaylanan: int


class IstatistikCevap(BaseModel):
    gun: int
    toplamTespit: int
    onaylanan: int
    reddedilen: int
    otomatikKapanan: int = 0
    bekleyen: int
    ortalamaGuven: float
    gunlukSeri: list[GunlukIstatistik]
    durakBazli: list[DurakIstatistik]
    # Varsayılan "tumu" olduğu için mevcut rapor sayıları değişmez.
    kaynak: str = "tumu"
    simulasyonSayisi: int = 0


# ---------------------------------------------------------------------------
# Simülasyon Merkezi
# ---------------------------------------------------------------------------

UYARI_SIMULASYON = "SİMÜLASYON — gerçek donanım kontrol edilmez."


class SimulasyonBaslatIstek(BaseModel):
    SenaryoKodu: str = Field(
        default="tekerleklisandalye_011", min_length=1, max_length=50
    )
    DurakID: int = Field(default=4, gt=0, le=2147483647, strict=True)
    OtobusID: int | None = Field(default=None, gt=0, le=2147483647, strict=True)
    GuvenSkoru: float = Field(default=0.92, ge=0.0, le=100.0, strict=True)
    IdempotencyKey: str | None = Field(default=None, max_length=100)

    model_config = {
        "json_schema_extra": {
            "example": {
                "SenaryoKodu": "tekerleklisandalye_011",
                "DurakID": 4,
                "OtobusID": 1,
                "GuvenSkoru": 0.92,
                "IdempotencyKey": "sunum-001",
            }
        }
    }


class SimulasyonBaslatCevap(BaseModel):
    basarili: bool
    mesaj: str
    SimulasyonID: int
    OturumKodu: str
    Durum: str
    LogID: int
    DurakID: int
    DurakAdi: str
    OtobusID: int
    Plaka: str
    GuvenSkoru: float
    SenaryoKodu: str
    Idempotent: bool = False
    Uyari: str = UYARI_SIMULASYON


class SimulasyonGecis(BaseModel):
    OlayID: int
    OlayTuru: str
    OncekiDurum: str | None = None
    YeniDurum: str | None = None
    Detay: str | None = None
    OlayZamani: datetime


class SimulasyonDurum(BaseModel):
    SimulasyonID: int
    OturumKodu: str
    SenaryoKodu: str
    SinifAdi: str
    Durum: str
    Aktif: bool
    LogID: int | None = None
    DurakID: int
    DurakAdi: str
    OtobusID: int
    Plaka: str
    HatKodu: str | None = None
    GuvenSkoru: float
    OnayDurumu: int | None = None
    RampaDurumu: str
    RampaAktifEdildi: bool
    Kaynak: int | None = None
    Aciklama: str | None = None
    BaslamaZamani: datetime
    SonDegisimZamani: datetime
    TamamlanmaZamani: datetime | None = None
    Gecisler: list[SimulasyonGecis] = []
    Uyari: str = UYARI_SIMULASYON


class SimulasyonGecmisKayit(BaseModel):
    SimulasyonID: int
    OturumKodu: str
    SenaryoKodu: str
    Durum: str
    DurakAdi: str
    Plaka: str
    GuvenSkoru: float
    LogID: int | None = None
    BaslamaZamani: datetime
    TamamlanmaZamani: datetime | None = None
    Aciklama: str | None = None
    Kaynak: int = 2
    Aktif: bool = False


class SimulasyonIstatistik(BaseModel):
    toplam: int
    durumSayilari: dict[str, int]
    onaylanan: int
    reddedilen: int
    otomatikKapanan: int = 0
    iptal: int
    timeout: int
    hata: int
    ortGuven: float
    Uyari: str = UYARI_SIMULASYON


class SimulasyonIptalCevap(BaseModel):
    basarili: bool
    mesaj: str
    SimulasyonID: int
    Durum: str
    LogKapatildi: bool
    Uyari: str = UYARI_SIMULASYON
