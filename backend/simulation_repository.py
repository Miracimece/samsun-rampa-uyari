"""Simülasyon Merkezi'nin tüm SQL'erini tek noktada tutar.

Kural: hiçbir kullanıcı/UI değeri SQL metnine concatenasyon ile girmez;
her değer ``?`` parametresi olarak gönderilir. ``backend/database.py`` ile
aynı adda paket açılmadığı için mevcut ``from database import get_db``
sözleşmesi bozulmaz.
"""

from __future__ import annotations

from typing import Any

KAYNAK_GERCEK = 1
KAYNAK_SIMULASYON = 2

_OTURUM_SUTUNLARI = (
    "SimulasyonID",
    "OturumKodu",
    "SenaryoKodu",
    "SinifAdi",
    "DurakID",
    "DurakAdi",
    "OtobusID",
    "Plaka",
    "HatKodu",
    "GuvenSkoru",
    "Durum",
    "LogID",
    "Aktif",
    "Aciklama",
    "BaslamaZamani",
    "SonDegisimZamani",
    "TamamlanmaZamani",
    "OnayDurumu",
    "RampaAktifEdildi",
    "Kaynak",
    "IdempotencyKey",
)

_OTURUM_SELECT = """
    SELECT S.SimulasyonID, S.OturumKodu, S.SenaryoKodu, S.SinifAdi,
           S.DurakID, D.DurakAdi, S.OtobusID, O.Plaka, O.HatKodu,
           S.GuvenSkoru, S.Durum, S.LogID, S.Aktif, S.Aciklama,
           S.BaslamaZamani, S.SonDegisimZamani, S.TamamlanmaZamani,
           T.OnayDurumu, T.RampaAktifEdildi, T.Kaynak, S.IdempotencyKey
    FROM SimulasyonOturumlari AS S
    INNER JOIN Duraklar AS D ON S.DurakID = D.DurakID
    INNER JOIN Otobusler AS O ON S.OtobusID = O.OtobusID
    LEFT JOIN TespitLoglari AS T ON S.LogID = T.LogID
"""


def _sozluk(satir: Any, anahtarlar: tuple[str, ...]) -> dict[str, Any]:
    """pyodbc.Row (index) ve testlerdeki SimpleNamespace (attribute) desteklenir."""
    try:
        return {anahtar: satir[index] for index, anahtar in enumerate(anahtarlar)}
    except TypeError:
        return {anahtar: getattr(satir, anahtar) for anahtar in anahtarlar}


def durak_var_mi(conn: Any, durak_id: int) -> bool:
    imlec = conn.cursor()
    try:
        imlec.execute(
            "SELECT COUNT(*) FROM Duraklar WHERE DurakID = ?", durak_id
        )
        return int(imlec.fetchone()[0]) > 0
    finally:
        imlec.close()


def otobus_var_mi(conn: Any, otobus_id: int) -> bool:
    imlec = conn.cursor()
    try:
        imlec.execute(
            "SELECT COUNT(*) FROM Otobusler WHERE OtobusID = ?", otobus_id
        )
        return int(imlec.fetchone()[0]) > 0
    finally:
        imlec.close()


def aktif_oturum_var_mi(conn: Any, otobus_id: int) -> bool:
    imlec = conn.cursor()
    try:
        imlec.execute(
            """SELECT COUNT(*) FROM SimulasyonOturumlari
               WHERE OtobusID = ? AND Aktif = 1""",
            otobus_id,
        )
        return int(imlec.fetchone()[0]) > 0
    finally:
        imlec.close()


def log_ekle(
    conn: Any,
    durak_id: int,
    otobus_id: int,
    guven_skoru: float,
    kaynak: int = KAYNAK_SIMULASYON,
) -> int:
    """Gerçek tespit INSERT'iyle aynı şablon; tek fark Kaynak=2."""
    imlec = conn.cursor()
    try:
        imlec.execute(
            """
            INSERT INTO TespitLoglari
                (DurakID, OtobusID, TespitZamani, YoloGuvenSkoru,
                 RampaAktifEdildi, OnayDurumu, Kaynak)
            OUTPUT INSERTED.LogID
            VALUES (?, ?, GETDATE(), ?, 0, 0, ?)
            """,
            durak_id,
            otobus_id,
            guven_skoru,
            kaynak,
        )
        log_id = int(imlec.fetchone()[0])
        conn.commit()
        return log_id
    finally:
        imlec.close()


def log_sil(conn: Any, log_id: int) -> bool:
    """Yalnızca bu isteğin oluşturduğu, oturuma bağlanmamış simülasyon logunu siler."""
    imlec = conn.cursor()
    try:
        imlec.execute(
            """
            DELETE FROM TespitLoglari
            WHERE LogID = ? AND Kaynak = 2
              AND NOT EXISTS (
                  SELECT 1 FROM SimulasyonOturumlari WHERE LogID = ?
              )
            """,
            log_id,
            log_id,
        )
        conn.commit()
        return imlec.rowcount > 0
    finally:
        imlec.close()


def oturum_olustur(
    conn: Any,
    *,
    oturum_kodu: str,
    senaryo_kodu: str,
    sinif_adi: str,
    durak_id: int,
    otobus_id: int,
    guven_skoru: float,
    log_id: int,
    durum: str = "CREATED",
    aciklama: str | None = None,
    idempotency_key: str | None = None,
) -> int:
    imlec = conn.cursor()
    try:
        imlec.execute(
            """
            INSERT INTO SimulasyonOturumlari
                (OturumKodu, SenaryoKodu, SinifAdi, DurakID, OtobusID,
                 GuvenSkoru, Durum, LogID, Aktif, Aciklama, IdempotencyKey)
            OUTPUT INSERTED.SimulasyonID
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?)
            """,
            oturum_kodu,
            senaryo_kodu,
            sinif_adi,
            durak_id,
            otobus_id,
            guven_skoru,
            durum,
            log_id,
            aciklama,
            idempotency_key,
        )
        simulasyon_id = int(imlec.fetchone()[0])
        conn.commit()
        return simulasyon_id
    finally:
        imlec.close()


def olay_kaydet(
    conn: Any,
    simulasyon_id: int,
    olay_turu: str,
    onceki_durum: str | None = None,
    yeni_durum: str | None = None,
    detay: str | None = None,
) -> int:
    """Olay tarihi zorunludur; SSE replay bu OlayID üzerinden yapılır."""
    imlec = conn.cursor()
    try:
        imlec.execute(
            """
            INSERT INTO SimulasyonOlaylari
                (SimulasyonID, OlayTuru, OncekiDurum, YeniDurum, Detay)
            OUTPUT INSERTED.OlayID
            VALUES (?, ?, ?, ?, ?)
            """,
            simulasyon_id,
            olay_turu,
            onceki_durum,
            yeni_durum,
            detay,
        )
        olay_id = int(imlec.fetchone()[0])
        conn.commit()
        return olay_id
    finally:
        imlec.close()


def durum_guncelle(
    conn: Any,
    simulasyon_id: int,
    yeni_durum: str,
    *,
    onceki_durum: str | None = None,
    aktif: bool = True,
    aciklama: str | None = None,
    tamamlandi: bool = False,
) -> bool:
    """Koşullu UPDATE: beklenen durumdan gelmeyen geçiş sessizce reddedilir.

    Aynı geçiş ikinci kez gelirse ``False`` döner; state machine böylece
    çift tıklama/çift onayda tekrar ilerlemez.
    """
    kosul = "WHERE SimulasyonID = ? AND Aktif = 1"
    parametreler: list[Any] = [
        yeni_durum,
        int(aktif),
        aciklama,
        int(tamamlandi),
        simulasyon_id,
    ]
    if onceki_durum is not None:
        kosul += " AND Durum = ?"
        parametreler.append(onceki_durum)

    sorgu = f"""
        UPDATE SimulasyonOturumlari
        SET Durum = ?,
            SonDegisimZamani = SYSDATETIME(),
            Aktif = ?,
            Aciklama = COALESCE(?, Aciklama),
            TamamlanmaZamani = CASE WHEN ? = 1 THEN SYSDATETIME()
                                    ELSE TamamlanmaZamani END
        {kosul}
    """
    imlec = conn.cursor()
    try:
        imlec.execute(sorgu, *parametreler)
        conn.commit()
        return imlec.rowcount > 0
    finally:
        imlec.close()


def _oturum_getir(conn: Any, kosul: str, deger: Any) -> dict[str, Any] | None:
    imlec = conn.cursor()
    try:
        imlec.execute(_OTURUM_SELECT + kosul, deger)
        satir = imlec.fetchone()
        return _sozluk(satir, _OTURUM_SUTUNLARI) if satir is not None else None
    finally:
        imlec.close()


def durum_getir(conn: Any, simulasyon_id: int) -> dict[str, Any] | None:
    return _oturum_getir(conn, "WHERE S.SimulasyonID = ?", simulasyon_id)


def oturum_log_id_ile_getir(conn: Any, log_id: int) -> dict[str, Any] | None:
    return _oturum_getir(conn, "WHERE S.LogID = ?", log_id)


def oturum_idempotency_ile_getir(
    conn: Any, idempotency_key: str
) -> dict[str, Any] | None:
    return _oturum_getir(conn, "WHERE S.IdempotencyKey = ?", idempotency_key)


def olaylari_getir(
    conn: Any,
    simulasyon_id: int,
    son_olay_id: int = 0,
    limit: int = 200,
) -> list[dict[str, Any]]:
    imlec = conn.cursor()
    anahtarlar = (
        "OlayID",
        "SimulasyonID",
        "OlayTuru",
        "OncekiDurum",
        "YeniDurum",
        "Detay",
        "OlayZamani",
    )
    try:
        imlec.execute(
            """
            SELECT TOP (?)
                OlayID, SimulasyonID, OlayTuru, OncekiDurum,
                YeniDurum, Detay, OlayZamani
            FROM SimulasyonOlaylari
            WHERE SimulasyonID = ? AND OlayID > ?
            ORDER BY OlayID ASC
            """,
            limit,
            simulasyon_id,
            son_olay_id,
        )
        return [_sozluk(satir, anahtarlar) for satir in imlec.fetchall()]
    finally:
        imlec.close()


def gecmis_getir(
    conn: Any,
    *,
    otobus_id: int | None = None,
    durum: str | None = None,
    limit: int = 50,
) -> list[dict[str, Any]]:
    anahtarlar = (
        "SimulasyonID",
        "OturumKodu",
        "SenaryoKodu",
        "Durum",
        "DurakAdi",
        "Plaka",
        "GuvenSkoru",
        "LogID",
        "Kaynak",
        "Aktif",
        "BaslamaZamani",
        "TamamlanmaZamani",
        "Aciklama",
    )
    kosullar = ["1 = 1"]
    parametreler: list[Any] = [limit]
    if otobus_id is not None:
        kosullar.append("S.OtobusID = ?")
        parametreler.append(otobus_id)
    if durum:
        kosullar.append("S.Durum = ?")
        parametreler.append(durum.upper())

    sorgu = f"""
        SELECT TOP (?)
            S.SimulasyonID, S.OturumKodu, S.SenaryoKodu, S.Durum,
            D.DurakAdi, O.Plaka, S.GuvenSkoru, S.LogID, T.Kaynak,
            S.Aktif, S.BaslamaZamani, S.TamamlanmaZamani, S.Aciklama
        FROM SimulasyonOturumlari AS S
        INNER JOIN Duraklar AS D ON S.DurakID = D.DurakID
        INNER JOIN Otobusler AS O ON S.OtobusID = O.OtobusID
        LEFT JOIN TespitLoglari AS T ON S.LogID = T.LogID
        WHERE {' AND '.join(kosullar)}
        ORDER BY S.SimulasyonID DESC
    """
    imlec = conn.cursor()
    try:
        imlec.execute(sorgu, *parametreler)
        return [_sozluk(satir, anahtarlar) for satir in imlec.fetchall()]
    finally:
        imlec.close()


def istatistikler_getir(conn: Any) -> dict[str, Any]:
    imlec = conn.cursor()
    try:
        imlec.execute(
            """
            SELECT COUNT(*) AS Toplam,
                SUM(CASE WHEN Durum = 'COMPLETED' THEN 1 ELSE 0 END) AS Tamamlanan,
                SUM(CASE WHEN Durum = 'WAITING_DRIVER' THEN 1 ELSE 0 END) AS Bekleyen,
                SUM(CASE WHEN Durum IN ('APPROVED', 'RAMP_OPENING',
                                        'RAMP_OPEN', 'RAMP_CLOSING')
                         THEN 1 ELSE 0 END) AS Rampada,
                SUM(CASE WHEN Durum = 'REJECTED' THEN 1 ELSE 0 END) AS Reddedilen,
                SUM(CASE WHEN Durum = 'CANCELLED' THEN 1 ELSE 0 END) AS Iptal,
                SUM(CASE WHEN Durum = 'TIMEOUT' THEN 1 ELSE 0 END) AS ZamanAsimi,
                SUM(CASE WHEN Durum = 'HATA' THEN 1 ELSE 0 END) AS Hata,
                COALESCE(AVG(GuvenSkoru), 0) AS OrtalamaGuven
            FROM SimulasyonOturumlari
            """
        )
        s = imlec.fetchone()
        return {
            "toplam": int(s[0]),
            "durumSayilari": {
                "COMPLETED": int(s[1] or 0),
                "WAITING_DRIVER": int(s[2] or 0),
                "RAMP_OPENING": int(s[3] or 0),
                "REJECTED": int(s[4] or 0),
                "CANCELLED": int(s[5] or 0),
                "TIMEOUT": int(s[6] or 0),
                "HATA": int(s[7] or 0),
            },
            "onaylanan": int(s[1] or 0),
            "reddedilen": int(s[4] or 0),
            "iptal": int(s[5] or 0),
            "timeout": int(s[6] or 0),
            "hata": int(s[7] or 0),
            "ortGuven": round(float(s[8]), 2),
        }
    finally:
        imlec.close()


def bekleyen_logu_kapat(conn: Any, log_id: int) -> bool:
    """İptal/timeout'ta şoför ekranını temizler; rampa açılmaz."""
    imlec = conn.cursor()
    try:
        imlec.execute(
            """
            UPDATE TespitLoglari
            SET OnayDurumu = 2, OnayZamani = GETDATE(), RampaAktifEdildi = 0
            WHERE LogID = ? AND OnayDurumu = 0
            """,
            log_id,
        )
        conn.commit()
        return imlec.rowcount > 0
    finally:
        imlec.close()


def log_onay_durumu(conn: Any, log_id: int) -> int | None:
    imlec = conn.cursor()
    try:
        imlec.execute(
            "SELECT OnayDurumu FROM TespitLoglari WHERE LogID = ?", log_id
        )
        satir = imlec.fetchone()
        return int(satir[0]) if satir is not None else None
    finally:
        imlec.close()


def acik_oturumlari_getir(conn: Any) -> list[dict[str, Any]]:
    anahtarlar = ("SimulasyonID", "OturumKodu", "Durum", "LogID", "OtobusID")
    imlec = conn.cursor()
    try:
        imlec.execute(
            """SELECT SimulasyonID, OturumKodu, Durum, LogID, OtobusID
               FROM SimulasyonOturumlari WHERE Aktif = 1"""
        )
        return [_sozluk(satir, anahtarlar) for satir in imlec.fetchall()]
    finally:
        imlec.close()


def tum_aktif_oturumlari_kapat(
    conn: Any, yeni_durum: str = "HATA", aciklama: str | None = None
) -> int:
    """Yeniden başlatmada yarım kalanlar güvenli terminal durumuna çekilir."""
    imlec = conn.cursor()
    try:
        imlec.execute(
            """
            UPDATE SimulasyonOturumlari
            SET Durum = ?, Aktif = 0, Aciklama = ?,
                SonDegisimZamani = SYSDATETIME(),
                TamamlanmaZamani = SYSDATETIME()
            WHERE Aktif = 1
            """,
            yeni_durum,
            aciklama,
        )
        conn.commit()
        return imlec.rowcount
    finally:
        imlec.close()
