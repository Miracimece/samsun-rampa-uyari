"""In-process SSE event bus used to push detection updates to open dashboards."""

import asyncio
import json
from collections.abc import AsyncIterator
from typing import Any

_kuyruklar: set[asyncio.Queue[str]] = set()
_dongu: asyncio.AbstractEventLoop | None = None
MAX_KUYRUK = 20


def donguyu_ayarla(loop: asyncio.AbstractEventLoop) -> None:
    """Store the running event loop so sync endpoints can publish safely."""
    global _dongu
    _dongu = loop


def abone_ol() -> asyncio.Queue[str]:
    kuyruk: asyncio.Queue[str] = asyncio.Queue(maxsize=MAX_KUYRUK)
    _kuyruklar.add(kuyruk)
    return kuyruk


def abonelikten_cik(kuyruk: asyncio.Queue[str]) -> None:
    _kuyruklar.discard(kuyruk)


async def _yayinla(tur: str, veri: dict[str, Any]) -> None:
    mesaj = (
        f"event: {tur}\n"
        f"data: {json.dumps(veri, ensure_ascii=False, default=str)}\n\n"
    )
    for kuyruk in list(_kuyruklar):
        try:
            kuyruk.put_nowait(mesaj)
        except asyncio.QueueFull:
            # Slow clients drop their oldest event instead of blocking the API.
            try:
                kuyruk.get_nowait()
            except asyncio.QueueEmpty:
                pass
            kuyruk.put_nowait(mesaj)


def yayinla(tur: str, veri: dict[str, Any]) -> None:
    """Thread-safe publish entry point for sync request handlers."""
    loop = _dongu
    if loop is None or not loop.is_running() or not _kuyruklar:
        return
    asyncio.run_coroutine_threadsafe(_yayinla(tur, veri), loop)


async def olay_akisi() -> AsyncIterator[str]:
    kuyruk = abone_ol()
    try:
        while True:
            try:
                yield await asyncio.wait_for(kuyruk.get(), timeout=15.0)
            except asyncio.TimeoutError:
                yield ": keepalive\n\n"
    finally:
        abonelikten_cik(kuyruk)
