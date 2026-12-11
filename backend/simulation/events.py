"""Oturuma özel SSE kanalı; ``Last-Event-ID`` ile kopan bağlantıyı onarır."""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator, Awaitable, Callable
from typing import Any

MAX_KUYRUK = 50
KEEPALIVE_SANIYE = 15.0

# SimülasyonID -> açık SSE abonelikleri. Tek worker varsayımı vardır.
_aboneler: dict[int, set[asyncio.Queue[tuple[int, str]]]] = {}


def abone_ol(simulasyon_id: int) -> asyncio.Queue[tuple[int, str]]:
    kuyruk: asyncio.Queue[tuple[int, str]] = asyncio.Queue(maxsize=MAX_KUYRUK)
    _aboneler.setdefault(int(simulasyon_id), set()).add(kuyruk)
    return kuyruk


def abonelikten_cik(
    simulasyon_id: int, kuyruk: asyncio.Queue[tuple[int, str]]
) -> None:
    kalan = _aboneler.get(int(simulasyon_id))
    if kalan is not None:
        kalan.discard(kuyruk)
        if not kalan:
            _aboneler.pop(int(simulasyon_id), None)


def _mesaj(olay: dict[str, Any]) -> str:
    olay_id = int(olay["OlayID"])
    return (
        f"id: {olay_id}\n"
        "event: simulasyon\n"
        f"data: {json.dumps(olay, ensure_ascii=False, default=str)}\n\n"
    )


async def yayinla(simulasyon_id: int, olay: dict[str, Any]) -> None:
    """Olayı DB'ye yazıldıktan sonra açık ekranlara iletir."""
    olay_id = int(olay["OlayID"])
    mesaj = _mesaj(olay)
    for kuyruk in list(_aboneler.get(int(simulasyon_id), ())):
        try:
            kuyruk.put_nowait((olay_id, mesaj))
        except asyncio.QueueFull:
            try:
                kuyruk.get_nowait()
            except asyncio.QueueEmpty:
                pass
            kuyruk.put_nowait((olay_id, mesaj))


async def olay_akisi(
    simulasyon_id: int,
    gecmis_yukle: Callable[[], Awaitable[list[dict[str, Any]]]],
) -> AsyncIterator[str]:
    """Önce DB geçmişini, sonra canlı olayları verir.

    Abonelik geçmiş sorgusundan **önce** açılır; arada oluşan olay ne
    kaybolur ne de iki kez gönderilir (OlayID karşılaştırması).
    """
    kuyruk = abone_ol(simulasyon_id)
    son_olay_id = 0
    try:
        gecmis = await gecmis_yukle()
        for olay in gecmis:
            son_olay_id = max(son_olay_id, int(olay["OlayID"]))
            yield _mesaj(olay)

        while True:
            try:
                olay_id, mesaj = await asyncio.wait_for(
                    kuyruk.get(), timeout=KEEPALIVE_SANIYE
                )
                if olay_id > son_olay_id:
                    son_olay_id = olay_id
                    yield mesaj
            except asyncio.TimeoutError:
                yield ": keepalive\n\n"
    finally:
        abonelikten_cik(simulasyon_id, kuyruk)


def abone_sayisi(simulasyon_id: int) -> int:
    """Test ve teşhis için; üretim davranışını değiştirmez."""
    return len(_aboneler.get(int(simulasyon_id), ()))
