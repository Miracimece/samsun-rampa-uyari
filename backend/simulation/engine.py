"""Tek bir simülasyon oturumunun durum akışını yürütür."""

from __future__ import annotations

import asyncio
import json
import os
import threading
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

import olay_bus
from loglama import al
from schemas import UYARI_SIMULASYON

import simulation_repository as repo

from . import events, ramp_service
from .state_machine import dogrula_gecis, gecis_gecerli_mi, terminal_mi

logger = al("simulasyon")


def _env_float(ad: str, varsayilan: float) -> float:
    try:
        return float(os.getenv(ad, str(varsayilan)))
    except ValueError:
        return varsayilan


@dataclass(frozen=True)
class Ayarlar:
    """Sunumda görülebilir, testlerde kısaltılabilir süreler (saniye)."""

    tespit_gecikmesi: float = field(
        default_factory=lambda: _env_float("SIM_TESPIT_GECIKMESI", 0.6)
    )
    dogrulama_gecikmesi: float = field(
        default_factory=lambda: _env_float("SIM_DOGRULAMA_GECIKMESI", 0.4)
    )
    bekleme_saniyesi: float = field(
        default_factory=lambda: _env_float("SIM_ZAMAN_ASIMI_SANIYE", 60.0)
    )
    rampa_acilis_saniyesi: float = field(
        default_factory=lambda: _env_float("SIM_RAMPA_ACILIS_SANIYE", 1.0)
    )
    rampa_acik_saniyesi: float = field(
        default_factory=lambda: _env_float("SIM_RAMPA_ACIK_SANIYE", 4.0)
    )
    rampa_kapanis_saniyesi: float = field(
        default_factory=lambda: _env_float("SIM_RAMPA_KAPANIS_SANIYE", 1.0)
    )


@dataclass
class Oturum:
    simulasyon_id: int
    log_id: int
    otobus_id: int
    durak_id: int
    plaka: str
    durak_adi: str
    guven_skoru: float
    senaryo_kodu: str
    sinif_adi: str
    durum: str = "CREATED"
    aktif: bool = True
    karar: str | None = None
    iptal: bool = False
    karar_olayi: asyncio.Event = field(default_factory=asyncio.Event)


class Motor:
    """Bir oturumun CREATED -> terminal akışını yürütür."""

    def __init__(
        self,
        oturum: Oturum,
        baglanti_fabrikasi,
        ayarlar: Ayarlar | None = None,
        dongu: asyncio.AbstractEventLoop | None = None,
    ) -> None:
        self.oturum = oturum
        self._baglanti_fabrikasi = baglanti_fabrikasi
        self.ayarlar = ayarlar or Ayarlar()
        self._dongu = dongu
        self._karar_kilidi = threading.Lock()

    # ------------------------------------------------------------------ API
    def karar_ver(self, karar: str) -> bool:
        """Şoför kararını kaydeder; ilk karar kazanır, sonrakiler yok sayılır."""
        if karar not in ("APPROVED", "REJECTED"):
            return False
        with self._karar_kilidi:
            if self.oturum.karar is not None or not self.oturum.aktif:
                return False
            self.oturum.karar = karar
        dongu = self._dongu
        if dongu is not None and dongu.is_running():
            dongu.call_soon_threadsafe(self.oturum.karar_olayi.set)
        else:
            self.oturum.karar_olayi.set()
        return True

    def iptal_et(self) -> None:
        self.oturum.iptal = True

    # -------------------------------------------------------------- akış
    async def calistir(self) -> None:
        try:
            if not await self._gecis(
                "DETECTING", gecikme=self.ayarlar.tespit_gecikmesi
            ):
                return
            if not await self._gecis(
                "DETECTED", gecikme=self.ayarlar.dogrulama_gecikmesi
            ):
                return
            if not await self._gecis("WAITING_DRIVER"):
                return
            await self._karar_bekle()
        except asyncio.CancelledError:
            raise
        except Exception as hata:  # noqa: BLE001 - oturum hatası terminale taşınır
            await self._hata(hata)

    async def _karar_bekle(self) -> None:
        if self.oturum.karar is None:
            try:
                await asyncio.wait_for(
                    self.oturum.karar_olayi.wait(),
                    timeout=self.ayarlar.bekleme_saniyesi,
                )
            except asyncio.TimeoutError:
                await self._zaman_asimi()
                return

        if self.oturum.karar == "APPROVED":
            await self._onay_akisi()
        elif self.oturum.karar == "REJECTED":
            await self._ret_akisi()

    async def _onay_akisi(self) -> None:
        if not await self._gecis(
            "APPROVED", aciklama="Şoför simülasyon rampasını onayladı"
        ):
            return
        if not await self._gecis("RAMP_OPENING"):
            return
        if not await self._gecis(
            "RAMP_OPEN", gecikme=self.ayarlar.rampa_acilis_saniyesi
        ):
            return
        if not await self._gecis(
            "RAMP_CLOSING", gecikme=self.ayarlar.rampa_acik_saniyesi
        ):
            return
        await self._gecis(
            "COMPLETED",
            gecikme=self.ayarlar.rampa_kapanis_saniyesi,
            terminal=True,
            aciklama="Simülasyon tamamlandı; fiziksel rampa kontrol edilmedi.",
        )

    async def _ret_akisi(self) -> None:
        if not await self._gecis(
            "REJECTED", aciklama="Şoför simülasyon rampasını reddetti"
        ):
            return
        await self._gecis(
            "COMPLETED",
            terminal=True,
            aciklama="Ret kaydedildi; rampa açılmadı.",
        )

    async def _zaman_asimi(self) -> None:
        kapatildi = await self._bekleyen_logu_kapat(
            "Simülasyon zaman aşımına uğradı; rampa açılmadı."
        )
        if not kapatildi:
            onay_durumu = await self._log_onay_durumu()
            if onay_durumu == 1:  # yarış: şoför tam bu anda onayladı
                self.oturum.karar = "APPROVED"
                await self._onay_akisi()
                return
            if onay_durumu == 2:
                await self._gecis(
                    "CANCELLED",
                    terminal=True,
                    aciklama="Oturum başka bir işlemle kapatıldı.",
                )
                return

        await self._gecis(
            "TIMEOUT",
            terminal=True,
            aciklama=f"{self.ayarlar.bekleme_saniyesi:g} saniye içinde şoför onayı gelmedi; rampa açılmadı.",
        )

    async def _hata(self, hata: Exception) -> None:
        logger.exception("Simülasyon hatası (SimulasyonID=%s): %s", self.oturum.simulasyon_id, hata)
        try:
            await self._bekleyen_logu_kapat(
                "Simülasyon hatası; rampa açılmadı."
            )
        except Exception:  # noqa: BLE001 - hata kaydı asıl hatayı gölgelemesin
            logger.exception("Hata sırasında bekleyen log kapatılamadı")
        try:
            await self._gecis(
                "HATA",
                terminal=True,
                olay_turu="HATA",
                aciklama=str(hata)[:400],
            )
        except Exception:  # noqa: BLE001
            logger.exception("Simülasyon HATA durumuna taşınamadı")

    # ------------------------------------------------------------ yardımcı
    async def _gecis(
        self,
        yeni_durum: str,
        *,
        gecikme: float = 0.0,
        terminal: bool = False,
        aciklama: str | None = None,
        olay_turu: str = "STATE_CHANGE",
        detay: dict[str, Any] | None = None,
    ) -> bool:
        if gecikme > 0:
            await asyncio.sleep(gecikme)
        if self.oturum.iptal:
            return False

        onceki = self.oturum.durum
        if onceki == yeni_durum:
            return True
        if not gecis_gecerli_mi(onceki, yeni_durum):
            logger.warning(
                "Geçersiz simülasyon geçişi: %s -> %s", onceki, yeni_durum
            )
            return False
        dogrula_gecis(onceki, yeni_durum)
        terminal = terminal or terminal_mi(yeni_durum)

        conn = self._baglanti_fabrikasi()
        try:
            guncellendi = await asyncio.to_thread(
                repo.durum_guncelle,
                conn,
                self.oturum.simulasyon_id,
                yeni_durum,
                onceki_durum=onceki,
                aktif=not terminal,
                aciklama=aciklama,
                tamamlandi=terminal,
            )
            if not guncellendi:
                logger.info(
                    "Simülasyon geçişi başka aktör tarafından değiştirildi: %s -> %s",
                    onceki,
                    yeni_durum,
                )
                return False
            olay_id = await asyncio.to_thread(
                repo.olay_kaydet,
                conn,
                self.oturum.simulasyon_id,
                olay_turu,
                onceki,
                yeni_durum,
                json.dumps(detay or {"aciklama": aciklama}, ensure_ascii=False)
                if (detay or aciklama)
                else None,
            )
        finally:
            conn.close()

        self.oturum.durum = yeni_durum
        self.oturum.aktif = not terminal
        await events.yayinla(
            self.oturum.simulasyon_id,
            {
                "OlayID": olay_id,
                "SimulasyonID": self.oturum.simulasyon_id,
                "LogID": self.oturum.log_id,
                "OlayTuru": olay_turu,
                "OncekiDurum": onceki,
                "YeniDurum": yeni_durum,
                "Durum": yeni_durum,
                "RampaDurumu": ramp_service.rampa_durumu(yeni_durum),
                "Aciklama": aciklama,
                "OlayZamani": datetime.now(timezone.utc).isoformat(),
                "Uyari": UYARI_SIMULASYON,
            },
        )
        return True

    async def _bekleyen_logu_kapat(self, mesaj: str) -> bool:
        conn = self._baglanti_fabrikasi()
        try:
            kapandi = await asyncio.to_thread(
                repo.bekleyen_logu_kapat, conn, self.oturum.log_id
            )
        finally:
            conn.close()
        if kapandi:
            await olay_bus._yayinla(
                "onay",
                {
                    "LogID": self.oturum.log_id,
                    "OnayDurumu": 2,
                    "SistemKapatti": True,
                    "RampaAktifEdildi": False,
                    "mesaj": mesaj,
                },
            )
        return kapandi

    async def _log_onay_durumu(self) -> int | None:
        conn = self._baglanti_fabrikasi()
        try:
            return await asyncio.to_thread(
                repo.log_onay_durumu, conn, self.oturum.log_id
            )
        finally:
            conn.close()
