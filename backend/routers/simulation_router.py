"""Simülasyon Merkezi API'si: altı işlem + senaryo listesi."""

from __future__ import annotations

from fastapi import APIRouter, Path, Header, Query, Response
from fastapi.responses import StreamingResponse

from schemas import (
    SimulasyonBaslatCevap,
    SimulasyonBaslatIstek,
    SimulasyonDurum,
    SimulasyonGecmisKayit,
    SimulasyonIptalCevap,
    SimulasyonIstatistik,
)
from simulation import events
from simulation.manager import yonetici

router = APIRouter(prefix="/api/simulasyon", tags=["Simülasyon Merkezi"])


@router.post(
    "/baslat",
    response_model=SimulasyonBaslatCevap,
    status_code=201,
    summary="Yazılımsal simülasyonu başlat",
)
async def simulasyon_baslat(veri: SimulasyonBaslatIstek, response: Response):
    cevap = await yonetici.baslat(veri)
    if cevap["Idempotent"]:
        response.status_code = 200
    return cevap


@router.get(
    "/durum/{simulasyon_id}",
    response_model=SimulasyonDurum,
    summary="Oturumun canlı durumu ve geçiş geçmişi",
)
async def simulasyon_durum(simulasyon_id: int = Path(gt=0, le=2147483647)):
    return await yonetici.durum(simulasyon_id)


@router.get(
    "/gecmis",
    response_model=list[SimulasyonGecmisKayit],
    summary="Simülasyon oturum geçmişi",
)
async def simulasyon_gecmis(
    otobus_id: int | None = Query(default=None, gt=0, le=2147483647),
    durum: str | None = Query(default=None, max_length=30),
    limit: int = Query(default=50, ge=1, le=200),
):
    return await yonetici.gecmis(otobus_id=otobus_id, durum=durum, limit=limit)


@router.post(
    "/iptal/{simulasyon_id}",
    response_model=SimulasyonIptalCevap,
    summary="Bekleyen simülasyonu iptal et",
)
async def simulasyon_iptal(simulasyon_id: int = Path(gt=0, le=2147483647)):
    return await yonetici.iptal(simulasyon_id)


@router.get(
    "/olaylar/{simulasyon_id}",
    summary="Oturuma özel SSE akışı (Last-Event-ID destekli)",
)
async def simulasyon_olaylar(
    simulasyon_id: int = Path(gt=0, le=2147483647),
    son_olay_id: int = Query(default=0, ge=0),
    last_event_id: str | None = Header(default=None, alias="Last-Event-ID"),
):
    # Oturum yoksa akış açılmadan 404 dönsün.
    await yonetici.durum(simulasyon_id)
    if last_event_id:
        try:
            son_olay_id = max(son_olay_id, int(last_event_id))
        except ValueError:
            son_olay_id = 0

    async def uret():
        async for mesaj in events.olay_akisi(
            simulasyon_id,
            lambda: yonetici.olay_gecmisi(simulasyon_id, son_olay_id),
        ):
            yield mesaj

    return StreamingResponse(
        uret(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.get(
    "/istatistikler",
    response_model=SimulasyonIstatistik,
    summary="Yalnızca simülasyon kayıtlarının özeti",
)
async def simulasyon_istatistikler():
    return await yonetici.istatistikler()


@router.get("/senaryolar", summary="Kullanılabilir simülasyon senaryoları")
async def simulasyon_senaryolari():
    return {"senaryolar": yonetici.senaryolar()}
