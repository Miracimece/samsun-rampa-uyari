"""Yerel video ve gerçek modelle prova. SQL Server'a yazmaz."""
import os
from pathlib import Path

import pytest


def test_ekran_duzeni_secimi(monkeypatch):
    from scripts.sunum import ekran_duzeni_sec

    yanitlar = iter(["yanlis", "2", "", "1"])
    monkeypatch.setattr("builtins.input", lambda _: next(yanitlar))
    assert ekran_duzeni_sec() is True
    assert ekran_duzeni_sec() is False
    assert ekran_duzeni_sec() is False


def test_sunum_duragi_acikca_secilir(monkeypatch):
    from scripts.sunum import durak_sec

    class Cursor:
        def execute(self, sql):
            assert "Duraklar" in sql

        def fetchall(self):
            return [(4, "Canik Belediyesi"), (25, "Türkiye")]

    monkeypatch.delenv("DURAK_ID", raising=False)
    monkeypatch.setattr("builtins.input", lambda _: "25")
    assert durak_sec(Cursor()) == 25
    monkeypatch.setattr("builtins.input", lambda _: "")
    with pytest.raises(RuntimeError, match="durak ID"):
        durak_sec(Cursor())


@pytest.mark.skipif(not os.getenv("PROVA_VIDEO"), reason="Prova için PROVA_VIDEO belirtin")
def test_sunum_video_onay(client):
    import cv2
    from ultralytics import YOLO
    from yolo import filtreler as fl

    model = YOLO(str(Path(__file__).resolve().parents[1] / "best.pt"))
    kabul = fl.kabul_edilen_sinifler(model.names)
    kati = fl.kati_geometri_sinifler(model.names)
    video = cv2.VideoCapture(os.environ["PROVA_VIDEO"])
    seri = 0
    try:
        assert video.isOpened()
        for kare in range(1, 901):
            ok, x = video.read()
            if not ok:
                break
            h, w = x.shape[:2]
            r = model(x, conf=fl.MODEL_CONF, verbose=False)[0]
            skor = max((float(b.conf[0]) for b in r.boxes if int(b.cls[0]) in kabul
                        and fl.kutu_gecerli_mi(b, w, h, int(b.cls[0]) in kati)[0]), default=0)
            seri = seri + 1 if skor >= 0.75 else 0
            if seri >= fl.ARDISIK_KARE_ESIGI:
                break
        assert seri >= fl.ARDISIK_KARE_ESIGI
    finally:
        video.release()
    print(f"kare={kare} skor={skor:.4f}")
    t = client.post("/api/tespit", json=dict(OtobusID=1, DurakID=4, Kaynak=4, YoloGuvenSkoru=skor))
    t.raise_for_status()
    lid = t.json()["LogID"]
    url = "/api/son-tespitler?bekleyen=true&otobus_id=1"
    assert client.get(url).json()[0]["LogID"] == lid
    client.post("/api/rampa-onay", json=dict(LogID=lid, Onay=True)).raise_for_status()
    assert not client.get(url).json()
    assert client.get("/api/son-tespitler?otobus_id=1").json()[0]["RampaAktifEdildi"]
    assert client.get("/api/istatistikler?kaynak=video").json()["onaylanan"] == 1
