"""Simülasyon oturumlarının kayıt defteri ve API'ye açılan yüzeyi."""

from __future__ import annotations

import asyncio
import json
import uuid
from datetime import datetime, timezone
from typing import Any

import olay_bus
from database import baglanti_olustur
from loglama import al
from schemas import UYARI_SIMULASYON

import simulation_repository as repo

from . import events, ramp_service
from .detection_service import senaryoyu_coz
from .engine import Ayarlar, Motor, Oturum
from .scenarios import senaryo_bul, senaryo_listesi
from .state_machine import terminal_mi

logger = al("simulasyon")


class SimulasyonHatasi(Exception):
    def __init__(self, mesaj: str, kod: int = 400) -> None:
        super().__init__(mesaj)
        self.mesaj = mesaj
        self.kod = kod


class Bulunamadi(SimulasyonHatasi):
    def __init__(self, mesaj: str) -> None:
        super().__init__(mesaj, 404)


class Cakisma(SimulasyonHatasi):
    def __init__(self, mesaj: str) -> None:
        super().__init__(mesaj, 409)


def _olay_verisi(
    simulasyon_id: int,
    log_id: int,
    olay_id: int,
    olay_turu: str,
    onceki: str | None,
    yeni: str | None,
    aciklama: str | None = None,
) -> dict[str, Any]:
    return {
        "OlayID": olay_id,
        "SimulasyonID": simulasyon_id,
        "LogID": log_id,
        "OlayTuru": olay_turu,
        "OncekiDurum": onceki,
        "YeniDurum": yeni,
        "Durum": yeni,
        "RampaDurumu": ramp_service.rampa_durumu(yeni or ""),
        "Aciklama": aciklama,
        "OlayZamani": datetime.now(timezone.utc).isoformat(),
        "Uyari": UYARI_SIMULASYON,
    }


class SimulasyonYoneticisi:
    """Tek worker içinde oturumları ve arka plan görevlerini yönetir."""

    def __init__(
        self,
        baglanti_fabrikasi=None,
        ayarlar: Ayarlar | None = None,
    ) -> None:
        self._baglanti_fabrikasi = baglanti_fabrikasi or baglanti_olustur
        self.ayarlar = ayarlar or Ayarlar()
        self._oturumlar: dict[int, Motor] = {}
        self._log_to_sim: dict[int, int] = {}
        self._gorevler: dict[int, asyncio.Task] = {}
        self._dongu: asyncio.AbstractEventLoop | None = None
        self._kilit: asyncio.Lock | None = None

    # Test ve teşhis için; üretimde varsayılan bağlantı fabrikası kullanılır.
    @property
    def baglanti_fabrikasi(self):
        return self._baglanti_fabrikasi

    @baglanti_fabrikasi.setter
    def baglanti_fabrikasi(self, deger) -> None:
        self._baglanti_fabrikasi = deger

    def sifirla(self) -> None:
        for gorev in list(self._gorevler.values()):
            gorev.cancel()
        self._gorevler.clear()
        self._oturumlar.clear()
        self._log_to_sim.clear()
        self._kilit = None
        self._dongu = None

    def _kilit_al(self) -> asyncio.Lock:
        if self._kilit is None:
            self._kilit = asyncio.Lock()
        return self._kilit

    def senaryolar(self) -> list[dict]:
        return senaryo_listesi()

    # ------------------------------------------------------------- başlat
    async def baslat(self, istek) -> dict[str, Any]:
        senaryo = senaryo_bul(istek.SenaryoKodu)
        if senaryo is None:
            raise SimulasyonHatasi(
                f"Bilinmeyen senaryo: {istek.SenaryoKodu}", 422
            )
        try:
            cozum = senaryoyu_coz(senaryo, istek)
        except ValueError as hata:
            raise SimulasyonHatasi(str(hata), 422) from hata

        async with self._kilit_al():
            self._dongu = asyncio.get_running_loop()
            conn = self._baglanti_fabrikasi()
            log_id: int | None = None
            try:
                if istek.IdempotencyKey:
                    mevcut = await asyncio.to_thread(
                        repo.oturum_idempotency_ile_getir,
                        conn,
                        istek.IdempotencyKey,
                    )
                    if mevcut is not None:
                        return self._baslat_cevabi(mevcut, idempotent=True)

                if not await asyncio.to_thread(
                    repo.durak_var_mi, conn, cozum["DurakID"]
                ):
                    raise SimulasyonHatasi(
                        f"DurakID={cozum['DurakID']} bulunamadı.", 422
                    )
                if not await asyncio.to_thread(
                    repo.otobus_var_mi, conn, cozum["OtobusID"]
                ):
                    raise SimulasyonHatasi(
                        f"OtobusID={cozum['OtobusID']} bulunamadı.", 422
                    )
                if await asyncio.to_thread(
                    repo.aktif_oturum_var_mi, conn, cozum["OtobusID"]
                ):
                    raise Cakisma(
                        "Bu araç için zaten aktif bir simülasyon oturumu var. "
                        "Önce mevcut oturumu iptal edin veya tamamlanmasını bekleyin."
                    )

                log_id = await asyncio.to_thread(
                    repo.log_ekle,
                    conn,
                    cozum["DurakID"],
                    cozum["OtobusID"],
                    cozum["GuvenSkoru"],
                    repo.KAYNAK_SIMULASYON,
                )
                try:
                    simulasyon_id = await asyncio.to_thread(
                        repo.oturum_olustur,
                        conn,
                        oturum_kodu=str(uuid.uuid4()),
                        senaryo_kodu=cozum["SenaryoKodu"],
                        sinif_adi=cozum["SinifAdi"],
                        durak_id=cozum["DurakID"],
                        otobus_id=cozum["OtobusID"],
                        guven_skoru=round(cozum["GuvenSkoru"] / 100.0, 4),
                        log_id=log_id,
                        durum="CREATED",
                        aciklama=senaryo.Aciklama,
                        idempotency_key=istek.IdempotencyKey,
                    )
                except Exception:
                    await asyncio.to_thread(repo.log_sil, conn, log_id)
                    raise

                olay_id = await asyncio.to_thread(
                    repo.olay_kaydet,
                    conn,
                    simulasyon_id,
                    "OLUSTURULDU",
                    None,
                    "CREATED",
                    json.dumps(
                        {
                            "SenaryoKodu": cozum["SenaryoKodu"],
                            "Kaynak": repo.KAYNAK_SIMULASYON,
                        },
                        ensure_ascii=False,
                    ),
                )
                satir = await asyncio.to_thread(
                    repo.durum_getir, conn, simulasyon_id
                )
            except Exception:
                if log_id is not None:
                    try:
                        await asyncio.to_thread(repo.log_sil, conn, log_id)
                    except Exception:  # noqa: BLE001
                        logger.exception("Yarım kalan simülasyon logu silinemedi")
                raise
            finally:
                conn.close()

            assert satir is not None
            motor = self._motor_olustur(satir)
            self._oturumlar[motor.oturum.simulasyon_id] = motor
            self._log_to_sim[motor.oturum.log_id] = motor.oturum.simulasyon_id

            # Önce şoför ekranına standart tespit, sonra operatöre simülasyon olayı.
            await olay_bus._yayinla(
                "tespit",
                {
                    "LogID": motor.oturum.log_id,
                    "DurakID": motor.oturum.durak_id,
                    "DurakAdi": motor.oturum.durak_adi,
                    "OtobusID": motor.oturum.otobus_id,
                    "Plaka": motor.oturum.plaka,
                    "YoloGuvenSkoru": round(motor.oturum.guven_skoru * 100, 2),
                    "Kaynak": repo.KAYNAK_SIMULASYON,
                },
            )
            await events.yayinla(
                motor.oturum.simulasyon_id,
                _olay_verisi(
                    motor.oturum.simulasyon_id,
                    motor.oturum.log_id,
                    olay_id,
                    "OLUSTURULDU",
                    None,
                    "CREATED",
                ),
            )

            gorev = asyncio.create_task(
                motor.calistir(), name=f"simulasyon-{motor.oturum.simulasyon_id}"
            )
            self._gorevler[motor.oturum.simulasyon_id] = gorev
            gorev.add_done_callback(
                lambda tamamlanan, sid=motor.oturum.simulasyon_id: self._gorev_bitti(
                    sid, tamamlanan
                )
            )
            return self._baslat_cevabi(satir, idempotent=False)

    def _motor_olustur(self, satir: dict[str, Any]) -> Motor:
        oturum = Oturum(
            simulasyon_id=int(satir["SimulasyonID"]),
            log_id=int(satir["LogID"]),
            otobus_id=int(satir["OtobusID"]),
            durak_id=int(satir["DurakID"]),
            plaka=str(satir["Plaka"]),
            durak_adi=str(satir["DurakAdi"]),
            guven_skoru=float(satir["GuvenSkoru"]),
            senaryo_kodu=str(satir["SenaryoKodu"]),
            sinif_adi=str(satir["SinifAdi"]),
            durum=str(satir["Durum"]),
            aktif=bool(satir["Aktif"]),
        )
        return Motor(
            oturum,
            self._baglanti_fabrikasi,
            ayarlar=self.ayarlar,
            dongu=self._dongu,
        )

    def _gorev_bitti(self, simulasyon_id: int, gorev: asyncio.Task) -> None:
        self._gorevler.pop(simulasyon_id, None)
        motor = self._oturumlar.get(simulasyon_id)
        if motor is not None and terminal_mi(motor.oturum.durum):
            self._oturumlar.pop(simulasyon_id, None)
            self._log_to_sim.pop(motor.oturum.log_id, None)
        if gorev.cancelled():
            return
        hata = gorev.exception()
        if hata is not None:
            logger.error(
                "Simülasyon görevi beklenmeyen hatayla bitti (SimulasyonID=%s): %s",
                simulasyon_id,
                hata,
            )

    # -------------------------------------------------------------- sorgu
    async def durum(self, simulasyon_id: int) -> dict[str, Any]:
        conn = self._baglanti_fabrikasi()
        try:
            satir = await asyncio.to_thread(repo.durum_getir, conn, simulasyon_id)
            if satir is None:
                raise Bulunamadi("Simülasyon oturumu bulunamadı.")
            gecisler = await asyncio.to_thread(
                repo.olaylari_getir, conn, simulasyon_id
            )
        finally:
            conn.close()
        return self._durum_cevabi(satir, gecisler)

    async def gecmis(
        self,
        *,
        otobus_id: int | None = None,
        durum: str | None = None,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        conn = self._baglanti_fabrikasi()
        try:
            satirlar = await asyncio.to_thread(
                repo.gecmis_getir,
                conn,
                otobus_id=otobus_id,
                durum=durum,
                limit=limit,
            )
        finally:
            conn.close()
        return [self._gecmis_cevabi(s) for s in satirlar]

    async def istatistikler(self) -> dict[str, Any]:
        conn = self._baglanti_fabrikasi()
        try:
            veri = await asyncio.to_thread(repo.istatistikler_getir, conn)
        finally:
            conn.close()
        return {**veri, "Uyari": UYARI_SIMULASYON}

    async def olay_gecmisi(
        self, simulasyon_id: int, son_olay_id: int = 0
    ) -> list[dict[str, Any]]:
        conn = self._baglanti_fabrikasi()
        try:
            satir = await asyncio.to_thread(repo.durum_getir, conn, simulasyon_id)
            if satir is None:
                raise Bulunamadi("Simülasyon oturumu bulunamadı.")
            return await asyncio.to_thread(
                repo.olaylari_getir, conn, simulasyon_id, son_olay_id
            )
        finally:
            conn.close()

    # ------------------------------------------------------------- iptal
    async def iptal(self, simulasyon_id: int) -> dict[str, Any]:
        conn = self._baglanti_fabrikasi()
        motor = self._oturumlar.get(simulasyon_id)
        try:
            satir = await asyncio.to_thread(repo.durum_getir, conn, simulasyon_id)
            if satir is None:
                raise Bulunamadi("Simülasyon oturumu bulunamadı.")
            if not bool(satir["Aktif"]):
                raise Cakisma(
                    "Bu oturum zaten terminal durumda; yeniden iptal edilemez."
                )

            if motor is not None:
                motor.iptal_et()

            guncellendi = await asyncio.to_thread(
                repo.durum_guncelle,
                conn,
                simulasyon_id,
                "CANCELLED",
                onceki_durum=str(satir["Durum"]),
                aktif=False,
                tamamlandi=True,
                aciklama="Operatör tarafından iptal edildi.",
            )
            if not guncellendi:
                raise Cakisma(
                    "Oturum bu sırada başka bir işlemle değişti; durumu yenileyin."
                )

            log_kapatildi = False
            if satir["LogID"] is not None:
                log_kapatildi = await asyncio.to_thread(
                    repo.bekleyen_logu_kapat, conn, int(satir["LogID"])
                )
            olay_id = await asyncio.to_thread(
                repo.olay_kaydet,
                conn,
                simulasyon_id,
                "IPTAL",
                str(satir["Durum"]),
                "CANCELLED",
                json.dumps({"mesaj": "Operatör iptali"}, ensure_ascii=False),
            )
        finally:
            conn.close()

        if motor is not None:
            gorev = self._gorevler.get(simulasyon_id)
            if gorev is not None:
                gorev.cancel()
        if log_kapatildi and satir["LogID"] is not None:
            await olay_bus._yayinla(
                "onay",
                {
                    "LogID": int(satir["LogID"]),
                    "OnayDurumu": 2,
                    "SistemKapatti": True,
                    "RampaAktifEdildi": False,
                    "mesaj": "Simülasyon operatör tarafından iptal edildi.",
                },
            )
        await events.yayinla(
            simulasyon_id,
            _olay_verisi(
                simulasyon_id,
                int(satir["LogID"]) if satir["LogID"] is not None else 0,
                olay_id,
                "IPTAL",
                str(satir["Durum"]),
                "CANCELLED",
                "Operatör tarafından iptal edildi.",
            ),
        )
        return {
            "basarili": True,
            "mesaj": "Simülasyon iptal edildi; rampa açılmadı.",
            "SimulasyonID": simulasyon_id,
            "Durum": "CANCELLED",
            "LogKapatildi": bool(log_kapatildi),
            "Uyari": UYARI_SIMULASYON,
        }

    # ------------------------------------------------ şoför onayı köprüsü
    def surucu_karari_ulate(self, log_id: int, onay: bool) -> bool:
        """Mevcut /api/rampa-onay endpoint'i commit sonrası buraya bağlanır."""
        simulasyon_id = self._log_to_sim.get(int(log_id))
        if simulasyon_id is None:
            return False
        motor = self._oturumlar.get(simulasyon_id)
        if motor is None:
            return False
        return motor.karar_ver("APPROVED" if onay else "REJECTED")

    # --------------------------------------------------- açılış/kapanış
    async def acilislari_kurtar(self) -> int:
        return await self._aktifleri_kapat(
            "Sunucu yeniden başlatıldı; yarım kalan simülasyon güvenli biçimde kapatıldı."
        )

    async def kapat(self) -> int:
        for gorev in list(self._gorevler.values()):
            gorev.cancel()
        if self._gorevler:
            await asyncio.gather(*self._gorevler.values(), return_exceptions=True)
        self._gorevler.clear()
        return await self._aktifleri_kapat(
            "Sunucu kapatıldı; yarım kalan simülasyon güvenli biçimde kapatıldı."
        )

    async def _aktifleri_kapat(self, mesaj: str) -> int:
        conn = self._baglanti_fabrikasi()
        sayi = 0
        try:
            satirlar = await asyncio.to_thread(repo.acik_oturumlari_getir, conn)
            for satir in satirlar:
                if satir["LogID"] is not None:
                    await asyncio.to_thread(
                        repo.bekleyen_logu_kapat, conn, int(satir["LogID"])
                    )
                guncellendi = await asyncio.to_thread(
                    repo.durum_guncelle,
                    conn,
                    int(satir["SimulasyonID"]),
                    "HATA",
                    onceki_durum=str(satir["Durum"]),
                    aktif=False,
                    tamamlandi=True,
                    aciklama=mesaj[:500],
                )
                if guncellendi:
                    await asyncio.to_thread(
                        repo.olay_kaydet,
                        conn,
                        int(satir["SimulasyonID"]),
                        "KURTARMA",
                        str(satir["Durum"]),
                        "HATA",
                        json.dumps({"mesaj": mesaj}, ensure_ascii=False),
                    )
                    sayi += 1
        except Exception:  # noqa: BLE001 - açılış DB'si yoksa uygulama yine açılsın
            logger.exception("Açık simülasyon oturumları kurtarılamadı")
        finally:
            conn.close()
        if sayi:
            logger.warning("%s açık simülasyon oturumu HATA olarak kapatıldı.", sayi)
        return sayi

    # ------------------------------------------------------------- çeviriler
    def _baslat_cevabi(self, satir: dict[str, Any], *, idempotent: bool) -> dict:
        return {
            "basarili": True,
            "mesaj": (
                "Bu IdempotencyKey daha önce kullanıldı; mevcut oturum döndürüldü."
                if idempotent
                else "Simülasyon başlatıldı; şoför onayı bekleniyor."
            ),
            "SimulasyonID": int(satir["SimulasyonID"]),
            "OturumKodu": str(satir["OturumKodu"]),
            "Durum": str(satir["Durum"]),
            "LogID": int(satir["LogID"]),
            "DurakID": int(satir["DurakID"]),
            "DurakAdi": str(satir["DurakAdi"]),
            "OtobusID": int(satir["OtobusID"]),
            "Plaka": str(satir["Plaka"]),
            "GuvenSkoru": float(satir["GuvenSkoru"]),
            "SenaryoKodu": str(satir["SenaryoKodu"]),
            "Idempotent": idempotent,
            "Uyari": UYARI_SIMULASYON,
        }

    def _durum_cevabi(
        self, satir: dict[str, Any], gecisler: list[dict[str, Any]]
    ) -> dict:
        durum = str(satir["Durum"])
        return {
            "SimulasyonID": int(satir["SimulasyonID"]),
            "OturumKodu": str(satir["OturumKodu"]),
            "SenaryoKodu": str(satir["SenaryoKodu"]),
            "SinifAdi": str(satir["SinifAdi"]),
            "Durum": durum,
            "Aktif": bool(satir["Aktif"]),
            "LogID": int(satir["LogID"]) if satir["LogID"] is not None else None,
            "DurakID": int(satir["DurakID"]),
            "DurakAdi": str(satir["DurakAdi"]),
            "OtobusID": int(satir["OtobusID"]),
            "Plaka": str(satir["Plaka"]),
            "HatKodu": satir["HatKodu"],
            "GuvenSkoru": float(satir["GuvenSkoru"]),
            "OnayDurumu": (
                int(satir["OnayDurumu"])
                if satir["OnayDurumu"] is not None
                else None
            ),
            "RampaDurumu": ramp_service.rampa_durumu(durum),
            "RampaAktifEdildi": bool(satir["RampaAktifEdildi"] or False),
            "Kaynak": int(satir["Kaynak"]) if satir["Kaynak"] is not None else None,
            "Aciklama": satir["Aciklama"],
            "BaslamaZamani": satir["BaslamaZamani"],
            "SonDegisimZamani": satir["SonDegisimZamani"],
            "TamamlanmaZamani": satir["TamamlanmaZamani"],
            "Gecisler": [
                {
                    "OlayID": int(g["OlayID"]),
                    "OlayTuru": str(g["OlayTuru"]),
                    "OncekiDurum": g["OncekiDurum"],
                    "YeniDurum": g["YeniDurum"],
                    "Detay": g["Detay"],
                    "OlayZamani": g["OlayZamani"],
                }
                for g in gecisler
            ],
            "Uyari": UYARI_SIMULASYON,
        }

    def _gecmis_cevabi(self, satir: dict[str, Any]) -> dict:
        return {
            "SimulasyonID": int(satir["SimulasyonID"]),
            "OturumKodu": str(satir["OturumKodu"]),
            "SenaryoKodu": str(satir["SenaryoKodu"]),
            "Durum": str(satir["Durum"]),
            "DurakAdi": str(satir["DurakAdi"]),
            "Plaka": str(satir["Plaka"]),
            "GuvenSkoru": float(satir["GuvenSkoru"]),
            "LogID": int(satir["LogID"]) if satir["LogID"] is not None else None,
            "BaslamaZamani": satir["BaslamaZamani"],
            "TamamlanmaZamani": satir["TamamlanmaZamani"],
            "Aciklama": satir["Aciklama"],
            "Kaynak": int(satir.get("Kaynak", 2) or 2),
            "Aktif": bool(satir["Aktif"]),
        }


# Uygulama genelinde tek yönetici; testler baglanti_fabrikasi ile izole eder.
yonetici = SimulasyonYoneticisi()
