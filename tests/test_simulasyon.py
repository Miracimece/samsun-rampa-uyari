"""Aşama 2-3: durum makinesi, motor ve Simülasyon Merkezi API'si (fake DB)."""

import time

import pytest

from simulation.engine import Ayarlar
from simulation.manager import yonetici
from simulation.state_machine import gecis_gecerli_mi, terminal_mi


@pytest.fixture
def sim_client(client):
    """Hızlı fazlarla uçtan uca akışı test eder; gerçek SQL Server'a dokunmaz."""
    yonetici.ayarlar = Ayarlar(
        tespit_gecikmesi=0.01,
        dogrulama_gecikmesi=0.01,
        bekleme_saniyesi=10.0,
        rampa_acilis_saniyesi=0.01,
        rampa_acik_saniyesi=0.01,
        rampa_kapanis_saniyesi=0.01,
    )
    return client


def _baslat(client, **ek):
    govde = {
        "SenaryoKodu": "tekerleklisandalye_011",
        "DurakID": 4,
        "OtobusID": 1,
        "GuvenSkoru": 0.92,
    }
    govde.update(ek)
    return client.post("/api/simulasyon/baslat", json=govde)


def _durum_bekle(client, sim_id, hedefler, timeout=3.0):
    bitis = time.time() + timeout
    son = None
    while time.time() < bitis:
        cevap = client.get(f"/api/simulasyon/durum/{sim_id}")
        assert cevap.status_code == 200
        son = cevap.json()
        if son["Durum"] in hedefler:
            return son
        time.sleep(0.02)
    raise AssertionError(f"{timeout}s içinde {hedefler} durumuna ulaşılmadı: {son}")


# ------------------------------------------------------------ durum makinesi
def test_durum_makinesi_gecisleri_ve_terminalleri():
    assert gecis_gecerli_mi("CREATED", "DETECTING")
    assert gecis_gecerli_mi("WAITING_DRIVER", "APPROVED")
    assert gecis_gecerli_mi("WAITING_DRIVER", "REJECTED")
    assert gecis_gecerli_mi("WAITING_DRIVER", "TIMEOUT")
    assert not gecis_gecerli_mi("CREATED", "COMPLETED")
    assert not gecis_gecerli_mi("COMPLETED", "APPROVED")

    for terminal in ("COMPLETED", "TIMEOUT", "CANCELLED", "HATA"):
        assert terminal_mi(terminal)
    assert not terminal_mi("WAITING_DRIVER")


# ------------------------------------------------------------------ başlatma
def test_baslat_gercek_donanim_uyarisiyla_doner(sim_client):
    cevap = _baslat(sim_client, IdempotencyKey="sunum-baslat")

    assert cevap.status_code == 201
    veri = cevap.json()
    assert veri["basarili"] is True
    assert veri["Plaka"] == "55 SBB 011"
    assert veri["DurakAdi"] == "Canik Belediyesi"
    assert veri["LogID"] > 0
    assert veri["Idempotent"] is False
    assert veri["GuvenSkoru"] == 0.92  # DB'de 0-1 ölçeği (decimal(5,4))
    assert "SİMÜLASYON" in veri["Uyari"]


def test_idempotency_ayni_oturumu_dondurur(sim_client):
    birinci = _baslat(sim_client, IdempotencyKey="sunum-ayni").json()

    ikinci_cevap = _baslat(sim_client, IdempotencyKey="sunum-ayni")

    assert ikinci_cevap.status_code == 200
    ikinci = ikinci_cevap.json()
    assert ikinci["SimulasyonID"] == birinci["SimulasyonID"]
    assert ikinci["Idempotent"] is True


def test_ayni_otobuse_ikinci_oturum_409(sim_client):
    _baslat(sim_client, IdempotencyKey="ilk-oturum")

    ikinci = _baslat(sim_client, IdempotencyKey="ikinci-oturum")

    assert ikinci.status_code == 409
    assert "aktif" in ikinci.json()["detail"].lower()


def test_bilinmeyen_senaryo_422(sim_client):
    cevap = _baslat(sim_client, SenaryoKodu="olmayan-senaryo")
    assert cevap.status_code == 422


def test_simulasyon_tespit_olayi_durak_adini_tasir(sim_client, monkeypatch):
    import olay_bus

    olaylar = []

    async def sahte_yayinla(tur, veri):
        olaylar.append((tur, veri))

    monkeypatch.setattr(olay_bus, "_yayinla", sahte_yayinla)

    baslat = _baslat(sim_client, DurakID=1, IdempotencyKey="durak-1")
    assert baslat.status_code == 201
    sim_id = baslat.json()["SimulasyonID"]

    _durum_bekle(sim_client, sim_id, {"WAITING_DRIVER"})

    tespitler = [veri for tur, veri in olaylar if tur == "tespit"]
    assert tespitler, "tespit olayı yayınlanmadı"
    assert tespitler[-1]["DurakID"] == 1
    assert tespitler[-1]["DurakAdi"] == "Atatürk Caddesi"
    assert tespitler[-1]["Plaka"] == "55 SBB 011"


def test_dusuk_guven_skoru_422(sim_client):
    cevap = _baslat(sim_client, GuvenSkoru=0.5)
    assert cevap.status_code == 422
    assert "eşi" in cevap.json()["detail"].lower()


# ---------------------------------------------------------------- şoför kararı
def test_sofor_onayi_rampa_fazlarini_simule_eder(sim_client):
    baslat = _baslat(sim_client).json()
    sim_id, log_id = baslat["SimulasyonID"], baslat["LogID"]

    _durum_bekle(sim_client, sim_id, {"WAITING_DRIVER"})

    onay = sim_client.post("/api/rampa-onay", json={"LogID": log_id, "Onay": True})
    assert onay.status_code == 200

    son = _durum_bekle(sim_client, sim_id, {"COMPLETED"})
    assert son["Aktif"] is False
    assert son["RampaDurumu"] == "Tamamlandı"
    durumlar = [g["YeniDurum"] for g in son["Gecisler"]]
    assert "RAMP_OPEN" in durumlar
    assert durumlar[-1] == "COMPLETED"


def test_sofor_retri_rampayi_acmaz(sim_client):
    baslat = _baslat(sim_client).json()
    sim_id, log_id = baslat["SimulasyonID"], baslat["LogID"]

    _durum_bekle(sim_client, sim_id, {"WAITING_DRIVER"})

    sim_client.post("/api/rampa-onay", json={"LogID": log_id, "Onay": False})

    son = _durum_bekle(sim_client, sim_id, {"COMPLETED"})
    durumlar = [g["YeniDurum"] for g in son["Gecisler"]]
    assert "REJECTED" in durumlar
    assert "RAMP_OPEN" not in durumlar


# --------------------------------------------------------------------- iptal
def test_iptal_bekleyen_oturumu_durdurur(sim_client):
    baslat = _baslat(sim_client).json()
    sim_id = baslat["SimulasyonID"]

    _durum_bekle(sim_client, sim_id, {"WAITING_DRIVER"})

    iptal = sim_client.post(f"/api/simulasyon/iptal/{sim_id}")
    assert iptal.status_code == 200
    govde = iptal.json()
    assert govde["Durum"] == "CANCELLED"
    assert govde["LogKapatildi"] is True

    tekrar = sim_client.post(f"/api/simulasyon/iptal/{sim_id}")
    assert tekrar.status_code == 409


# --------------------------------------------------------------- geçmiş/özet
def test_gecmis_ve_istatistikler_simulasyonu_listeler(sim_client):
    baslat = _baslat(sim_client).json()
    sim_id, log_id = baslat["SimulasyonID"], baslat["LogID"]

    _durum_bekle(sim_client, sim_id, {"WAITING_DRIVER"})
    sim_client.post("/api/rampa-onay", json={"LogID": log_id, "Onay": True})
    _durum_bekle(sim_client, sim_id, {"COMPLETED"})

    gecmis = sim_client.get("/api/simulasyon/gecmis?otobus_id=1&limit=10")
    assert gecmis.status_code == 200
    kayitlar = gecmis.json()
    assert any(k["SimulasyonID"] == sim_id for k in kayitlar)
    assert all(k["Kaynak"] == 2 for k in kayitlar)

    istatistik = sim_client.get("/api/simulasyon/istatistikler")
    assert istatistik.status_code == 200
    ozet = istatistik.json()
    assert ozet["toplam"] >= 1
    assert ozet["onaylanan"] >= 1
    assert "SİMÜLASYON" in ozet["Uyari"]


def test_olaylar_bilinmeyen_oturum_404(sim_client):
    cevap = sim_client.get("/api/simulasyon/olaylar/999999")
    assert cevap.status_code == 404


def test_zaman_asimi_ret_sayilmaz(sim_client):
    from dataclasses import replace
    yonetici.ayarlar = replace(yonetici.ayarlar, bekleme_saniyesi=0.05)
    sid = _baslat(sim_client).json()["SimulasyonID"]
    durum = _durum_bekle(sim_client, sid, {"TIMEOUT"})
    assert "0.05 saniye" in durum["Aciklama"]
    rapor = sim_client.get("/api/istatistikler").json()
    assert rapor["otomatikKapanan"] == 1
    assert rapor["reddedilen"] == 0
