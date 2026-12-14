"""Kamera istemcisinin durak/otobüs seçimi regresyon testleri.

Sesli uyarı, tespitin kaydedildiği durağın adını söyler. Bu yüzden istemci
her tespiti sabit bir durakla (Canik Belediyesi) değil, seçilen durakla
göndermelidir.
"""

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from yolo import kamera_istemci as kc  # noqa: E402


def test_komut_satiri_duragi_ve_otobusu_gecer(monkeypatch):
    monkeypatch.setenv("DURAK_ID", "4")
    monkeypatch.setenv("OTOBUS_ID", "1")

    assert kc.durak_otobus_coz(["--durak", "7", "--otobus", "2"]) == (7, 2)


def test_ortam_degiskeni_komut_satiri_yoksa_kullanilir(monkeypatch):
    monkeypatch.setenv("DURAK_ID", "12")
    monkeypatch.setenv("OTOBUS_ID", "3")

    assert kc.durak_otobus_coz([]) == (12, 3)


def test_hicbir_secim_yoksa_varsayilan_canik(monkeypatch):
    monkeypatch.delenv("DURAK_ID", raising=False)
    monkeypatch.delenv("OTOBUS_ID", raising=False)

    assert kc.durak_otobus_coz([]) == (
        kc.VARSAYILAN_DURAK_ID,
        kc.VARSAYILAN_OTOBUS_ID,
    )


def test_durak_degeri_eksikse_anlasilir_hata(monkeypatch):
    monkeypatch.delenv("DURAK_ID", raising=False)
    with pytest.raises(SystemExit) as hata:
        kc.durak_otobus_coz(["--durak"])
    assert "--durak" in str(hata.value)


def test_durak_degeri_sayi_degilse_anlasilir_hata(monkeypatch):
    monkeypatch.delenv("DURAK_ID", raising=False)
    with pytest.raises(SystemExit) as hata:
        kc.durak_otobus_coz(["--durak", "canik"])
    assert "sayı" in str(hata.value)


def test_sifir_durak_reddedilir(monkeypatch):
    monkeypatch.delenv("DURAK_ID", raising=False)
    with pytest.raises(SystemExit):
        kc.durak_otobus_coz(["--durak", "0"])
