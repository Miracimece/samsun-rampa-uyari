"""Pytest fixtures: a fake pyodbc connection so tests never touch SQL Server."""

import sys
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

import pytest

BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
sys.path.insert(0, str(BACKEND_DIR))

from database import get_db  # noqa: E402
from main import app  # noqa: E402


class FakeCursor:
    def __init__(self, conn: "FakeConn") -> None:
        self.conn = conn
        self.rowcount = 0
        self._tek = None
        self._tum = []

    def _sim_satir(self, ot: dict):
        """Simülasyon oturumunu repository'nin 20 kolonlu satırına çevirir."""
        log = self.conn.kayitlar.get(ot.get("LogID"), {})
        return SimpleNamespace(
            SimulasyonID=ot["SimulasyonID"],
            OturumKodu=ot["OturumKodu"],
            SenaryoKodu=ot["SenaryoKodu"],
            SinifAdi=ot["SinifAdi"],
            DurakID=ot["DurakID"],
            DurakAdi=(
                "Canik Belediyesi" if ot["DurakID"] == 4 else "Atatürk Caddesi"
            ),
            OtobusID=ot["OtobusID"],
            Plaka="55 SBB 011" if ot["OtobusID"] == 1 else "55 SBB 002",
            HatKodu="R11 (Omü–Ballıca)" if ot["OtobusID"] == 1 else "R02",
            GuvenSkoru=ot["GuvenSkoru"],
            Durum=ot["Durum"],
            LogID=ot.get("LogID"),
            Aktif=ot["Aktif"],
            Aciklama=ot.get("Aciklama"),
            BaslamaZamani=ot["BaslamaZamani"],
            SonDegisimZamani=ot["SonDegisimZamani"],
            TamamlanmaZamani=ot.get("TamamlanmaZamani"),
            OnayDurumu=log.get("OnayDurumu", 0) if ot.get("LogID") else None,
            RampaAktifEdildi=(
                bool(log.get("RampaAktifEdildi", 0)) if ot.get("LogID") else None
            ),
            Kaynak=log.get("Kaynak", 1) if ot.get("LogID") else None,
            IdempotencyKey=ot.get("IdempotencyKey"),
        )

    def execute(self, sql, *params):
        self.conn.sorgular.append((" ".join(sql.split()), params))
        s = " ".join(sql.split()).upper()
        self.rowcount = 0
        self._tek = None
        self._tum = []

        if s.startswith("INSERT INTO TESPITLOGLARI"):
            self.conn.next_id += 1
            log_id = self.conn.next_id
            self.conn.kayitlar[log_id] = {
                "DurakID": params[0],
                "OtobusID": params[1],
                "YoloGuvenSkoru": params[2],
                "RampaAktifEdildi": 0,
                "OnayDurumu": 0,
                "OnayZamani": None,
                "Kaynak": params[3] if len(params) > 3 else 1,
            }
            self._tek = (log_id,)
            self.rowcount = 1

        elif s.startswith("UPDATE TESPITLOGLARI"):
            if len(params) == 1:  # bekleyen logu iptal/timeout ile kapat
                kayit = self.conn.kayitlar.get(params[0])
                if kayit is not None and kayit["OnayDurumu"] == 0:
                    kayit["OnayDurumu"] = 2
                    kayit["RampaAktifEdildi"] = 0
                    kayit["OnayZamani"] = datetime(2026, 1, 1, 12, 0, 0)
                    self.rowcount = 1
            else:  # mevcut şoför onayı sözleşmesi (3 parametre) korunur
                kayit = self.conn.kayitlar.get(params[2])
                if kayit is not None and kayit["OnayDurumu"] == 0:
                    kayit["OnayDurumu"] = params[0]
                    kayit["RampaAktifEdildi"] = params[1]
                    kayit["OnayZamani"] = datetime(2026, 1, 1, 12, 0, 0)
                    self.rowcount = 1

        elif s.startswith("DELETE FROM TESPITLOGLARI"):
            kayit = self.conn.kayitlar.get(params[0])
            bagli = any(
                o.get("LogID") == params[1]
                for o in self.conn.sim_oturumlar.values()
            )
            if kayit is not None and kayit.get("Kaynak") == 2 and not bagli:
                del self.conn.kayitlar[params[0]]
                self.rowcount = 1

        elif s.startswith("SELECT ONAYDURUMU FROM TESPITLOGLARI"):
            kayit = self.conn.kayitlar.get(params[0])
            if kayit is not None:
                self._tek = (kayit["OnayDurumu"],)

        elif s.startswith("SELECT D.DURAKADI, O.PLAKA FROM DURAKLAR"):
            self._tek = (
                "Canik Belediyesi" if params[0] == 4 else "Atatürk Caddesi",
                "55 SBB 011" if params[1] == 1 else "55 SBB 002",
            )

        elif s.startswith("SELECT COUNT_BIG(*) FROM TESPITLOGLARI"):
            self._tek = (len(self.conn.kayitlar),)

        elif s.startswith(("SELECT TOP 10", "SELECT T.LOGID,")):
            self._tum = [
                SimpleNamespace(
                    LogID=log_id,
                    DurakAdi="Atatürk Caddesi",
                    Plaka="06 ABC 123",
                    TespitZamani=datetime(2026, 1, 1, 12, 0, 0),
                    YoloGuvenSkoru=k["YoloGuvenSkoru"],
                    RampaAktifEdildi=bool(k["RampaAktifEdildi"]),
                    OnayDurumu=k["OnayDurumu"],
                    OnayZamani=k["OnayZamani"],
                    Kaynak=k.get("Kaynak", 1),
                )
                for log_id, k in sorted(
                    self.conn.kayitlar.items(), reverse=True
                )
                if ("T.KAYNAK = ?" not in s or k["Kaynak"] == params[0])
                and ("T.OTOBUSID = ?" not in s or k["OtobusID"] == params[-1])
                and ("T.ONAYDURUMU = 0" not in s or k["OnayDurumu"] == 0)
            ][:10 if "TOP 10" in s else None]

        elif s.startswith("SELECT COUNT(*) FROM DURAKLAR"):
            self._tek = (1 if params[0] in self.conn.sim_duraklar else 0,)

        elif s.startswith("SELECT COUNT(*) FROM OTOBUSLER"):
            self._tek = (1 if params[0] in self.conn.sim_otobusler else 0,)

        elif s.startswith("SELECT COUNT(*) FROM SIMULASYONOTURUMLARI"):
            self._tek = (
                sum(
                    1
                    for ot in self.conn.sim_oturumlar.values()
                    if ot["OtobusID"] == params[0] and ot["Aktif"]
                ),
            )

        elif s.startswith("INSERT INTO SIMULASYONOTURUMLARI"):
            self.conn.next_sim_id += 1
            sim_id = self.conn.next_sim_id
            self.conn.sim_oturumlar[sim_id] = {
                "SimulasyonID": sim_id,
                "OturumKodu": params[0],
                "SenaryoKodu": params[1],
                "SinifAdi": params[2],
                "DurakID": params[3],
                "OtobusID": params[4],
                "GuvenSkoru": params[5],
                "Durum": params[6],
                "LogID": params[7],
                "Aktif": True,
                "Aciklama": params[8] if len(params) > 8 else None,
                "IdempotencyKey": params[9] if len(params) > 9 else None,
                "BaslamaZamani": datetime(2026, 1, 1, 12, 0, 0),
                "SonDegisimZamani": datetime(2026, 1, 1, 12, 0, 0),
                "TamamlanmaZamani": None,
            }
            self._tek = (sim_id,)
            self.rowcount = 1

        elif s.startswith("INSERT INTO SIMULASYONOLAYLARI"):
            self.conn.next_olay_id += 1
            olay_id = self.conn.next_olay_id
            self.conn.sim_olaylar[olay_id] = {
                "OlayID": olay_id,
                "SimulasyonID": params[0],
                "OlayTuru": params[1],
                "OncekiDurum": params[2],
                "YeniDurum": params[3],
                "Detay": params[4],
                "OlayZamani": datetime(2026, 1, 1, 12, 0, 0),
            }
            self._tek = (olay_id,)
            self.rowcount = 1

        elif s.startswith("UPDATE SIMULASYONOTURUMLARI"):
            if len(params) >= 5:  # durum_guncelle
                ot = self.conn.sim_oturumlar.get(params[4])
                beklenen = params[5] if len(params) > 5 else None
                if (
                    ot is not None
                    and ot["Aktif"]
                    and (beklenen is None or ot["Durum"] == beklenen)
                ):
                    ot["Durum"] = params[0]
                    ot["Aktif"] = bool(params[1])
                    if params[2] is not None:
                        ot["Aciklama"] = params[2]
                    if params[3]:
                        ot["TamamlanmaZamani"] = datetime(2026, 1, 1, 12, 0, 1)
                    ot["SonDegisimZamani"] = datetime(2026, 1, 1, 12, 0, 1)
                    self.rowcount = 1
            else:  # tum_aktif_oturumlari_kapat
                for ot in self.conn.sim_oturumlar.values():
                    if ot["Aktif"]:
                        ot["Durum"] = params[0]
                        ot["Aktif"] = False
                        ot["Aciklama"] = params[1]
                        ot["TamamlanmaZamani"] = datetime(2026, 1, 1, 12, 0, 1)
                        self.rowcount += 1

        elif s.startswith("SELECT S.SIMULASYONID"):
            if "WHERE S.LOGID = ?" in s:
                ot = next(
                    (
                        o
                        for o in self.conn.sim_oturumlar.values()
                        if o.get("LogID") == params[0]
                    ),
                    None,
                )
            elif "WHERE S.IDEMPOTENCYKEY = ?" in s:
                ot = next(
                    (
                        o
                        for o in self.conn.sim_oturumlar.values()
                        if o.get("IdempotencyKey") == params[0]
                    ),
                    None,
                )
            else:
                ot = self.conn.sim_oturumlar.get(params[0])
            if ot is not None:
                self._tek = self._sim_satir(ot)

        elif s.startswith("SELECT TOP (?) S.SIMULASYONID"):
            indeks = 1
            otobus_id = None
            durum = None
            if "S.OTOBUSID = ?" in s:
                otobus_id = params[indeks]
                indeks += 1
            if "S.DURUM = ?" in s:
                durum = params[indeks]
            oturumlar = sorted(
                self.conn.sim_oturumlar.values(),
                key=lambda o: o["SimulasyonID"],
                reverse=True,
            )
            self._tum = [
                SimpleNamespace(
                    SimulasyonID=o["SimulasyonID"],
                    OturumKodu=o["OturumKodu"],
                    SenaryoKodu=o["SenaryoKodu"],
                    Durum=o["Durum"],
                    DurakAdi="Canik Belediyesi" if o["DurakID"] == 4 else "Atatürk Caddesi",
                    Plaka="55 SBB 011" if o["OtobusID"] == 1 else "55 SBB 002",
                    GuvenSkoru=o["GuvenSkoru"],
                    LogID=o.get("LogID"),
                    Kaynak=2,
                    Aktif=o["Aktif"],
                    BaslamaZamani=o["BaslamaZamani"],
                    TamamlanmaZamani=o.get("TamamlanmaZamani"),
                    Aciklama=o.get("Aciklama"),
                )
                for o in oturumlar
                if (otobus_id is None or o["OtobusID"] == otobus_id)
                and (durum is None or o["Durum"] == durum)
            ][: params[0]]

        elif s.startswith("SELECT TOP (?) OLAYID"):
            self._tum = [
                SimpleNamespace(
                    **{
                        anahtar: olay[anahtar]
                        for anahtar in (
                            "OlayID",
                            "SimulasyonID",
                            "OlayTuru",
                            "OncekiDurum",
                            "YeniDurum",
                            "Detay",
                            "OlayZamani",
                        )
                    }
                )
                for olay in sorted(
                    self.conn.sim_olaylar.values(), key=lambda o: o["OlayID"]
                )
                if olay["SimulasyonID"] == params[1]
                and olay["OlayID"] > params[2]
            ][: params[0]]

        elif s.startswith("SELECT COUNT(*) AS TOPLAM") and "FROM TESPITLOGLARI" not in s and "SIMULASYONOTURUMLARI" in s:
            otlar = list(self.conn.sim_oturumlar.values())
            self._tek = (
                len(otlar),
                sum(o["Durum"] == "COMPLETED" for o in otlar),
                sum(o["Durum"] == "WAITING_DRIVER" for o in otlar),
                sum(
                    o["Durum"]
                    in ("APPROVED", "RAMP_OPENING", "RAMP_OPEN", "RAMP_CLOSING")
                    for o in otlar
                ),
                sum(o["Durum"] == "REJECTED" for o in otlar),
                sum(o["Durum"] == "CANCELLED" for o in otlar),
                sum(o["Durum"] == "TIMEOUT" for o in otlar),
                sum(o["Durum"] == "HATA" for o in otlar),
                (sum(o["GuvenSkoru"] for o in otlar) / len(otlar)) if otlar else 0,
            )

        elif s.startswith("SELECT SIMULASYONID, OTURUMKODU, DURUM, LOGID, OTOBUSID"):
            self._tum = [
                SimpleNamespace(
                    SimulasyonID=o["SimulasyonID"],
                    OturumKodu=o["OturumKodu"],
                    Durum=o["Durum"],
                    LogID=o.get("LogID"),
                    OtobusID=o["OtobusID"],
                )
                for o in self.conn.sim_oturumlar.values()
                if o["Aktif"]
            ]

        elif "COALESCE(AVG(YOLOGUVENSKORU)" in s:
            kaynak_id = params[1] if len(params) > 1 else None
            kayitlar = [
                k
                for k in self.conn.kayitlar.values()
                if kaynak_id is None or k.get("Kaynak") == kaynak_id
            ]
            toplam = len(kayitlar)
            self._tek = (
                toplam,
                sum(1 for k in kayitlar if k["OnayDurumu"] == 1),
                sum(1 for k in kayitlar if k["OnayDurumu"] == 2),
                sum(1 for k in kayitlar if k["OnayDurumu"] == 0),
                sum(k["YoloGuvenSkoru"] for k in kayitlar) / toplam if toplam else 0,
                sum(1 for ot in self.conn.sim_oturumlar.values()
                    if ot["Durum"] in ("CANCELLED", "HATA", "TIMEOUT")
                    and self.conn.kayitlar.get(ot["LogID"]) in kayitlar
                    and self.conn.kayitlar[ot["LogID"]]["OnayDurumu"] == 2),
            )

        elif s.startswith("SELECT COUNT(*) FROM TESPITLOGLARI") and "KAYNAK = 2" in s:
            self._tek = (
                sum(1 for k in self.conn.kayitlar.values() if k.get("Kaynak") == 2),
            )

        elif "GROUP BY CAST(TESPITZAMANI AS DATE)" in s:
            kaynak_id = params[1] if len(params) > 1 else None
            kayitlar = [
                k
                for k in self.conn.kayitlar.values()
                if kaynak_id is None or k.get("Kaynak") == kaynak_id
            ]
            toplam = len(kayitlar)
            self._tum = [
                (
                    datetime(2026, 1, 1).date(),
                    toplam,
                    sum(1 for k in kayitlar if k["OnayDurumu"] == 1),
                )
            ] if toplam else []

        elif "GROUP BY D.DURAKADI" in s:
            kaynak_id = params[1] if len(params) > 1 else None
            kayitlar = [
                k
                for k in self.conn.kayitlar.values()
                if kaynak_id is None or k.get("Kaynak") == kaynak_id
            ]
            toplam = len(kayitlar)
            self._tum = [
                (
                    "Atatürk Caddesi",
                    toplam,
                    sum(1 for k in kayitlar if k["OnayDurumu"] == 1),
                )
            ] if toplam else []

        return self

    def fetchone(self):
        return self._tek

    def fetchall(self):
        return self._tum

    def close(self):
        self.conn.kapatilan_imleci += 1


class FakeConn:
    def __init__(self) -> None:
        self.kayitlar: dict[int, dict] = {}
        self.next_id = 0
        self.sorgular: list[tuple[str, tuple]] = []
        self.commit_sayisi = 0
        self.rollback_sayisi = 0
        self.kapatilan_imleci = 0
        self.sim_duraklar = {1, 4}
        self.sim_otobusler = {1, 2}
        self.sim_oturumlar: dict[int, dict] = {}
        self.sim_olaylar: dict[int, dict] = {}
        self.next_sim_id = 0
        self.next_olay_id = 0

    def cursor(self) -> FakeCursor:
        return FakeCursor(self)

    def commit(self) -> None:
        self.commit_sayisi += 1

    def rollback(self) -> None:
        self.rollback_sayisi += 1

    def close(self) -> None:
        pass


@pytest.fixture
def conn() -> FakeConn:
    return FakeConn()


@pytest.fixture
def client(conn: FakeConn):
    from fastapi.testclient import TestClient
    from simulation.manager import yonetici

    # Arka plan görevleri ve lifespan kurtarma da fake DB'ye gitsin.
    yonetici.baglanti_fabrikasi = lambda: conn

    def fake_get_db():
        yield conn

    app.dependency_overrides[get_db] = fake_get_db
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.clear()
        yonetici.sifirla()
