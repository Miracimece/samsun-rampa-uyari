"""Masaüstü ses aç/kapa düğmesini başsız (headless) doğrular."""

from __future__ import annotations

import os
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ["API_URL"] = "http://127.0.0.1:8000"
sys.argv = ["sofor_masaustu.py"]

import customtkinter as ctk  # noqa: E402

import masaustu.sofor_masaustu as m  # noqa: E402


class SahteWinSound:
    calls: list[tuple[int, int]] = []

    @staticmethod
    def Beep(frekans: int, sure: int) -> None:
        SahteWinSound.calls.append((frekans, sure))


m.winsound = SahteWinSound
m.CONFIG_YOLU = Path(tempfile.gettempdir()) / "opencode_ses_dogrula" / "sofor_config.json"
m.CONFIG_YOLU.parent.mkdir(parents=True, exist_ok=True)
m.CONFIG_YOLU.write_text('{"OtobusID": 1}', encoding="utf-8")

uyari_calls: list[str] = []
m.uyari_sesi = lambda durak: uyari_calls.append(durak)  # type: ignore[assignment]

LOG = {
    "LogID": 9999,
    "DurakAdi": "Atatürk Bulvarı",
    "Plaka": "55 SBB 011",
    "YoloGuvenSkoru": 91.2,
    "TespitZamani": "2026-11-27T12:00:00",
}

root = ctk.CTk()
root.withdraw()
app = m.SoforUygulamasi(root)
try:
    for _ in range(10):
        root.update()
        time.sleep(0.02)

    assert app.ses_acik is True
    assert app.ses_dugmesi.cget("text") == "● Ses açık"
    print("acilis=● Ses açık (varsayılan)")

    app._ses_degistir()
    assert app.ses_acik is False
    assert app.ses_dugmesi.cget("text") == "○ Ses kapalı"
    assert m.ses_acik_yukle() is False
    assert m.ayar_yukle() == 1
    print("kapatma=○ Ses kapalı | config SesAcik=false | OtobusID korundu")

    before = len(uyari_calls)
    app._talep_goster(LOG)
    assert len(uyari_calls) == before, "Ses kapalıyken uyarı çağrıldı"
    print("kapaliyken_uyari=ÇALMADI")

    app._ses_degistir()
    assert app.ses_acik is True
    assert app.ses_dugmesi.cget("text") == "● Ses açık"
    assert m.ses_acik_yukle() is True
    assert SahteWinSound.calls[-1] == (880, 180)
    print(f"acilis_bipi={SahteWinSound.calls[-1]} (site: bipCal(1, 880))")

    app._talep_goster(LOG)
    assert uyari_calls[-1] == "Atatürk Bulvarı"
    assert app.ses_dugmesi.cget("text") == "● Ses çalıyor"
    print("uyari_durumu=● Ses çalıyor")

    app._ses_caliyor_bitti()
    assert app.ses_dugmesi.cget("text") == "● Ses açık"
    print("uyari_sonrasi=● Ses açık")
finally:
    app.kapat()

# Yeniden başlatma: kaydedilen tercih okunuyor mu?
m.ses_acik_kaydet(False)
root2 = ctk.CTk()
root2.withdraw()
app2 = m.SoforUygulamasi(root2)
try:
    root2.update()
    assert app2.ses_acik is False
    assert app2.ses_dugmesi.cget("text") == "○ Ses kapalı"
    print("yeniden_baslatma=○ Ses kapalı (tercih kalıcı)")
finally:
    app2.kapat()

print("Ses aç/kapa doğrulandı.")
