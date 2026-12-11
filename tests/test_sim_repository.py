"""Aşama 1: simülasyon SQL'inin sözleşmesi (SQL Server'a dokunmadan)."""

from simulation_repository import (
    KAYNAK_GERCEK,
    KAYNAK_SIMULASYON,
    acik_oturumlari_getir,
    aktif_oturum_var_mi,
    bekleyen_logu_kapat,
    durum_getir,
    durum_guncelle,
    gecmis_getir,
    istatistikler_getir,
    log_ekle,
    olay_kaydet,
    olaylari_getir,
    oturum_idempotency_ile_getir,
    oturum_log_id_ile_getir,
    oturum_olustur,
    tum_aktif_oturumlari_kapat,
)


def _oturum_ac(conn, **ek):
    log_id = log_ekle(conn, 4, 1, 92.0)
    parametreler = {
        "oturum_kodu": "11111111-2222-3333-4444-555555555555",
        "senaryo_kodu": "tekerleklisandalye_011",
        "sinif_adi": "tekerleklisandalye",
        "durak_id": 4,
        "otobus_id": 1,
        "guven_skoru": 92.0,
        "log_id": log_id,
    }
    parametreler.update(ek)
    return oturum_olustur(conn, **parametreler), log_id


def test_simulasyon_logu_gercekten_ayrir(conn):
    log_id = log_ekle(conn, 4, 1, 92.0)
    assert conn.kayitlar[log_id]["Kaynak"] == KAYNAK_SIMULASYON
    assert KAYNAK_GERCEK == 1 and KAYNAK_SIMULASYON == 2

    sql, _ = conn.sorgular[0]
    assert "VALUES (?, ?, GETDATE(), ?, 0, 0, ?)" in sql


def test_durum_ve_olay_kaydi_olay_tarihiyle_tutulur(conn):
    sim_id, log_id = _oturum_ac(conn, idempotency_key="sunum-001")
    olay_id = olay_kaydet(
        conn,
        sim_id,
        "STATE_CHANGE",
        "CREATED",
        "WAITING_DRIVER",
        '{"adim":2}',
    )

    durum = durum_getir(conn, sim_id)
    assert durum["Durum"] == "CREATED"
    assert durum["Plaka"] == "55 SBB 011"
    assert durum["DurakAdi"] == "Canik Belediyesi"
    assert durum["LogID"] == log_id
    assert durum["IdempotencyKey"] == "sunum-001"
    assert oturum_log_id_ile_getir(conn, log_id)["SimulasyonID"] == sim_id
    assert oturum_idempotency_ile_getir(conn, "sunum-001")["SimulasyonID"] == sim_id

    olaylar = olaylari_getir(conn, sim_id)
    assert olaylar[0]["OlayID"] == olay_id
    assert olaylar[0]["OlayZamani"] is not None
    assert olaylari_getir(conn, sim_id, son_olay_id=olay_id) == []


def test_gecis_beklenen_durumda_bir_kez_uygulanir(conn):
    sim_id, _ = _oturum_ac(conn)
    assert durum_guncelle(
        conn, sim_id, "WAITING_DRIVER", onceki_durum="CREATED"
    ) is True
    # Aynı geçiş ikinci kez gelirse DB koşulu reddeder.
    assert durum_guncelle(
        conn, sim_id, "WAITING_DRIVER", onceki_durum="CREATED"
    ) is False
    assert durum_getir(conn, sim_id)["Durum"] == "WAITING_DRIVER"


def test_iptal_bekleyen_logu_kapatir_ve_oturumu_terminale_tasir(conn):
    sim_id, log_id = _oturum_ac(conn)
    durum_guncelle(conn, sim_id, "WAITING_DRIVER", onceki_durum="CREATED")

    assert bekleyen_logu_kapat(conn, log_id) is True
    assert bekleyen_logu_kapat(conn, log_id) is False
    assert conn.kayitlar[log_id]["OnayDurumu"] == 2
    assert conn.kayitlar[log_id]["RampaAktifEdildi"] == 0

    durum_guncelle(
        conn,
        sim_id,
        "CANCELLED",
        onceki_durum="WAITING_DRIVER",
        aktif=False,
        tamamlandi=True,
        aciklama="Operatör iptal etti",
    )
    son = durum_getir(conn, sim_id)
    assert son["Durum"] == "CANCELLED"
    assert son["Aktif"] is False
    assert son["TamamlanmaZamani"] is not None
    assert aktif_oturum_var_mi(conn, 1) is False


def test_gecmis_ve_istatistikler_sadece_simulasyonu_sayar(conn):
    sim_id, _ = _oturum_ac(conn)
    durum_guncelle(conn, sim_id, "COMPLETED", onceki_durum="CREATED", aktif=False)

    gecmis = gecmis_getir(conn, otobus_id=1, durum="COMPLETED", limit=10)
    assert len(gecmis) == 1
    assert gecmis[0]["SimulasyonID"] == sim_id
    assert gecmis[0]["Kaynak"] == 2
    assert gecmis[0]["Aktif"] is False

    istatistik = istatistikler_getir(conn)
    assert istatistik["toplam"] == 1
    assert istatistik["onaylanan"] == 1
    assert istatistik["ortGuven"] == 92.0

    # Gerçek tespit eklemek simülasyon istatistiğini bozmaz.
    log_ekle(conn, 4, 1, 88.0, kaynak=1)
    assert istatistikler_getir(conn)["toplam"] == 1


def test_startup_ve_shutdown_tum_aktifleri_kapatir(conn):
    birinci, _ = _oturum_ac(conn)
    ikinci, _ = _oturum_ac(conn)
    assert len(acik_oturumlari_getir(conn)) == 2

    assert tum_aktif_oturumlari_kapat(conn, "HATA", "Sunucu yeniden başlatıldı") == 2
    assert acik_oturumlari_getir(conn) == []
    assert durum_getir(conn, birinci)["Durum"] == "HATA"
    assert durum_getir(conn, ikinci)["TamamlanmaZamani"] is not None
