"""Entegre filo üretimi: resmi SAMULAŞ hatları + temsili plaka kuralları."""

from pathlib import Path
import sys

BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
sys.path.insert(0, str(BACKEND_DIR))

import filo  # noqa: E402


HATLAR = [
    {"ad": "R14H SOĞUKSU - HACI İSMAİL - GAZİOSMANPAŞA", "id": 654},
    {"text": "E2 SOĞUKSU - BALLICA", "id": 640},
]


def test_hat_adi_canli_ve_snapshot_alanlarini_okur():
    assert filo.hat_adi(HATLAR[0]) == "R14H SOĞUKSU - HACI İSMAİL - GAZİOSMANPAŞA"
    assert filo.hat_adi(HATLAR[1]) == "E2 SOĞUKSU - BALLICA"
    assert filo.hat_adi({}) == ""


def test_hat_kodu_50_karakteri_asmaz():
    uzun = {"ad": "X " * 60}
    assert len(filo.hat_kodu(uzun)) == 50


def test_temsili_plaka_mevcut_ile_cakismaz():
    plaka, sira = filo.temsili_plaka(0, {"55 SBB 100", "55 SBB 101"})
    assert plaka == "55 SBB 102"
    assert sira == 3


def test_filo_satirlari_her_yeni_hat_icin_temsili_arac_uretilir():
    satirlar = filo.filo_satirlari(HATLAR)
    assert satirlar == [
        {
            "Plaka": "55 SBB 100",
            "HatKodu": "R14H SOĞUKSU - HACI İSMAİL - GAZİOSMANPAŞA",
            "Temsili": True,
        },
        {"Plaka": "55 SBB 101", "HatKodu": "E2 SOĞUKSU - BALLICA", "Temsili": True},
    ]


def test_filo_satirlari_varolan_hat_ve_plakayi_tekrar_eklemez():
    satirlar = filo.filo_satirlari(
        HATLAR,
        mevcut_plakalar=["55 SBB 100"],
        mevcut_hat_kodlari=["E2 SOĞUKSU - BALLICA"],
    )
    assert len(satirlar) == 1
    assert satirlar[0]["Plaka"] == "55 SBB 101"
    assert satirlar[0]["HatKodu"].startswith("R14H")


def test_yerel_snapshot_resmi_hat_sayisi():
    hatlar, kaynak = filo.hatlari_yukle(canli=False)
    assert len(hatlar) >= 80
    assert kaynak == "https://samulas.com.tr/otobusler"
    assert all(filo.hat_adi(h) for h in hatlar)


def test_canli_api_json_parse_edilir(monkeypatch):
    class SahteCevap:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return (
                '{"data":{"data":[{"text":"R11 OMÜ - BALLICA","id":991},'
                '{"text":"","id":992}]}}'
            ).encode("utf-8")

    monkeypatch.setattr(filo, "urlopen", lambda istek, timeout=None: SahteCevap())
    hatlar = filo.canli_hatlari_cek()
    assert [filo.hat_adi(h) for h in hatlar] == ["R11 OMÜ - BALLICA"]


def test_canli_api_hatasi_yerel_snapshot_a_duser(monkeypatch):
    def patla(*args, **kwargs):
        raise OSError("ağ kapalı")

    monkeypatch.setattr(filo, "urlopen", patla)
    hatlar, kaynak = filo.hatlari_yukle(canli=True)
    assert len(hatlar) >= 80
    assert "samulas.com.tr" in kaynak
