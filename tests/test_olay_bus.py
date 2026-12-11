"""Unit checks for the in-memory SSE event bus (no server or database)."""

import asyncio

import olay_bus


def test_abone_olaylari_sse_formatinda_ular():
    async def senaryo():
        kuyruk = olay_bus.abone_ol()
        try:
            await olay_bus._yayinla("tespit", {"LogID": 7, "DurakAdi": "Atatürk"})
            mesaj = await asyncio.wait_for(kuyruk.get(), timeout=1)
            assert "event: tespit" in mesaj
            assert '"LogID": 7' in mesaj
            assert "Atatürk" in mesaj
        finally:
            olay_bus.abonelikten_cik(kuyruk)

    asyncio.run(senaryo())


def test_kuyruk_doluysa_en_eski_olay_duser():
    async def senaryo():
        kuyruk = olay_bus.abone_ol()
        try:
            for i in range(olay_bus.MAX_KUYRUK + 2):
                await olay_bus._yayinla("tespit", {"LogID": i})
            assert kuyruk.qsize() == olay_bus.MAX_KUYRUK
            ilk = await kuyruk.get()
            assert '"LogID": 2' in ilk
        finally:
            olay_bus.abonelikten_cik(kuyruk)

    asyncio.run(senaryo())
