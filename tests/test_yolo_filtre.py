"""YOLO tespit filtresi regresyon testleri (gerçek kamera/API gerektirmez)."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import yolo.kamera_istemci as kc  # noqa: E402
from yolo.kamera_istemci import (  # noqa: E402
    DIGER_MAX_EN_BOY,
    DIGER_MIN_EN_BOY,
    MAX_ALAN_ORANI,
    MAX_EN_BOY,
    MIN_ALAN_ORANI,
    MIN_EN_BOY,
    MIN_GUVEN,
    kabul_edilen_sinifler,
    kati_geometri_sinifler,
    guven_gecerli_mi,
    kutu_cizilecek_mi,
    kutu_gecerli_mi,
    red_edilen_sinifler,
    sinif_adi_normal,
)


class SahteDizi(list):
    def tolist(self):
        return list(self)


class SahteKutu:
    def __init__(self, x1, y1, x2, y2, guven=0.81, sinif=0):
        self.xyxy = [SahteDizi([x1, y1, x2, y2])]
        self.cls = [sinif]
        self.conf = [guven]


class SahteKare:
    def copy(self):
        return self


FRAME_W, FRAME_H = 640, 480


def test_esik_ve_filtre_sabitleri_regresyona_karsi_korunur():
    assert MIN_GUVEN == 0.80
    assert (MIN_ALAN_ORANI, MAX_ALAN_ORANI) == (0.005, 0.85)
    assert (MIN_EN_BOY, MAX_EN_BOY) == (0.55, 3.5)


def test_ayakta_insan_silueti_reddedilir():
    kutu = SahteKutu(280, 60, 340, 260)  # en/boy = 0.30

    gecerli, sebep = kutu_gecerli_mi(kutu, FRAME_W, FRAME_H)

    assert gecerli is False
    assert "Dikey siluet" in sebep


def test_tekerlekli_sandalye_kutusu_kabul_edilir():
    kutu = SahteKutu(250, 220, 430, 360)  # en/boy = 1.29, alan ~%8.2

    gecerli, sebep = kutu_gecerli_mi(kutu, FRAME_W, FRAME_H)

    assert gecerli is True
    assert sebep == "Gecerli"


def test_cok_kucuk_ve_cok_buyuk_kutu_reddedilir():
    kucuk = SahteKutu(300, 200, 310, 210)
    buyuk = SahteKutu(10, 10, 630, 470)

    assert kutu_gecerli_mi(kucuk, FRAME_W, FRAME_H)[1] == "Cok kucuk"
    assert kutu_gecerli_mi(buyuk, FRAME_W, FRAME_H)[1] == "Cok buyuk"


def test_asiri_yatay_kutu_reddedilir():
    kutu = SahteKutu(100, 230, 560, 250)  # en/boy = 23

    gecerli, sebep = kutu_gecerli_mi(kutu, FRAME_W, FRAME_H)

    assert gecerli is False
    assert "Asiri yatay" in sebep


def test_guven_esigi_siniri():
    assert guven_gecerli_mi(0.79) is False
    assert guven_gecerli_mi(0.80) is True
    assert guven_gecerli_mi(0.81) is True


def test_sadece_gecerli_sandalye_kutusu_cizilir(monkeypatch):
    """İnsan silueti yüksek güvenle tespit edilse bile etrafına kare çizilmez."""
    cizilenler = []
    insan = SahteKutu(280, 60, 340, 260, guven=0.95)  # dikey insan, yüksek güven
    sandalye = SahteKutu(250, 220, 430, 360, guven=0.81)

    class SahteSonuc:
        boxes = [insan, sandalye]

    class SahteModel:
        names = {0: "tekerleklisandalye"}

        def __call__(self, *args, **kwargs):
            return [SahteSonuc()]

    class SahteKamera:
        def isOpened(self):
            return True

        def get(self, prop):
            return FRAME_W if prop == "w" else FRAME_H

        def read(self):
            return True, SahteKare()

        def release(self):
            pass

    class SahteCv2:
        CAP_PROP_FRAME_WIDTH = "w"
        CAP_PROP_FRAME_HEIGHT = "h"
        FONT_HERSHEY_SIMPLEX = 0

        @staticmethod
        def VideoCapture(indeks):
            return SahteKamera()

        @staticmethod
        def rectangle(kare, p1, p2, renk, kalinlik):
            cizilenler.append((p1, p2, renk, kalinlik))

        @staticmethod
        def putText(*args, **kwargs):
            pass

        @staticmethod
        def imshow(*args, **kwargs):
            pass

        @staticmethod
        def waitKey(*args, **kwargs):
            return ord("q")

        @staticmethod
        def destroyAllWindows():
            pass

    def api_cagrisi_olmamali(*args, **kwargs):
        raise AssertionError("Bu testte API'ye iste gitmemeli")

    monkeypatch.setattr(kc, "cv2", SahteCv2)
    monkeypatch.setattr(kc, "YOLO", lambda yol: SahteModel())
    monkeypatch.setattr(kc.requests, "post", api_cagrisi_olmamali)
    monkeypatch.setattr(kc.sys, "argv", ["kamera_istemci.py"])

    kc.main()

    assert len(cizilenler) == 1
    assert cizilenler[0] == ((250, 220), (430, 360), (0, 255, 0), 2)


def test_cizim_karari_filtre_ve_esikle_tutarlidir():
    insan = SahteKutu(280, 60, 340, 260, guven=0.95)
    gecerli, _ = kutu_gecerli_mi(insan, FRAME_W, FRAME_H)
    assert kutu_cizilecek_mi(insan.conf[0], gecerli) is False

    sandalye = SahteKutu(250, 220, 430, 360, guven=0.81)
    gecerli, _ = kutu_gecerli_mi(sandalye, FRAME_W, FRAME_H)
    assert kutu_cizilecek_mi(sandalye.conf[0], gecerli) is True

    dusuk_guven = SahteKutu(250, 220, 430, 360, guven=0.79)
    gecerli, _ = kutu_gecerli_mi(dusuk_guven, FRAME_W, FRAME_H)
    assert kutu_cizilecek_mi(dusuk_guven.conf[0], gecerli) is False


def test_sinif_adlari_ve_kabul_listeleri_normalize_edilir():
    siniflar = {
        0: "insan",
        1: "tekerleklisandalye",
        2: "engelli aracı",
        3: "bebek arabası",
        4: "market arabası",
        5: "bilinmeyen",
    }

    assert sinif_adi_normal("İNSAN") == "insan"
    assert sinif_adi_normal("Tekerlekli Sandalye") == "tekerlekli sandalye"
    assert sinif_adi_normal("bebek aracı") == "bebek araci"
    assert kabul_edilen_sinifler(siniflar) == {1, 2}
    assert red_edilen_sinifler(siniflar) == {0, 3, 4}
    assert kati_geometri_sinifler(siniflar) == {1}


def test_yurutec_kutusu_icin_daha_genis_en_boy_siniri():
    yurutec = SahteKutu(300, 60, 340, 260)  # en/boy = 0.20

    assert kutu_gecerli_mi(yurutec, FRAME_W, FRAME_H, kati_geometri=True)[0] is False
    assert kutu_gecerli_mi(yurutec, FRAME_W, FRAME_H, kati_geometri=False)[0] is True
    assert (DIGER_MIN_EN_BOY, DIGER_MAX_EN_BOY) == (0.15, 5.0)


def test_gorsel_modunda_insan_bebek_arabasi_ve_market_arabasi_reddedilir(monkeypatch, tmp_path):
    """Yüksek güvenli yanlış sınıflar API'ye gönderilmez; yalnızca sandalye gönderilir."""
    kutu_konumu = (250, 220, 430, 360)  # geometrik olarak geçerli
    boxes = [
        SahteKutu(*kutu_konumu, guven=0.95, sinif=0),   # insan
        SahteKutu(*kutu_konumu, guven=0.93, sinif=3),   # bebek arabası
        SahteKutu(*kutu_konumu, guven=0.92, sinif=4),   # market arabası
        SahteKutu(*kutu_konumu, guven=0.86, sinif=1),   # tekerlekli sandalye
    ]

    class SahteSonuc:
        def __init__(self):
            self.boxes = boxes

    class SahteModel:
        names = {0: "insan", 1: "tekerleklisandalye", 2: "engelli aracı",
                 3: "bebek arabası", 4: "market arabası"}

        def __call__(self, *args, **kwargs):
            return [SahteSonuc()]

    class SahteGorsel:
        shape = (FRAME_H, FRAME_W, 3)

        def copy(self):
            return self

    class SahteCv2:
        FONT_HERSHEY_SIMPLEX = 0

        @staticmethod
        def imread(yol):
            return SahteGorsel()

        @staticmethod
        def rectangle(*args, **kwargs):
            pass

        @staticmethod
        def putText(*args, **kwargs):
            pass

    class SahteCevap:
        status_code = 201

        @staticmethod
        def json():
            return {"basarili": True}

    cagirilar = []

    def sahte_post(url, json, timeout):
        cagirilar.append((url, json, timeout))
        return SahteCevap()

    model_yolu = tmp_path / "best.pt"
    model_yolu.write_bytes(b"")
    gorsel_yolu = tmp_path / "kare.jpg"
    gorsel_yolu.write_bytes(b"")
    monkeypatch.setattr(kc, "MODEL_YOLU", str(model_yolu))
    monkeypatch.setattr(kc, "cv2", SahteCv2)
    monkeypatch.setattr(kc, "YOLO", lambda yol: SahteModel())
    monkeypatch.setattr(kc.requests, "post", sahte_post)

    assert kc.gorselden_test(str(gorsel_yolu)) is True
    assert len(cagirilar) == 1
    assert cagirilar[0][1]["YoloGuvenSkoru"] == 0.86


def test_video_tekrar_modunda_video_sonunda_basa_donulur(monkeypatch, tmp_path, capsys):
    """--dongu video bitince sarar; cooldown sayacını sıfırlamak için yeniden başlatmaz."""
    sarilanlar = []

    class SahteKamera:
        def __init__(self):
            self.kare = 0

        def isOpened(self):
            return True

        def get(self, prop):
            return FRAME_W if prop == "w" else FRAME_H

        def read(self):
            self.kare += 1
            if self.kare == 3:  # video sonu
                return False, None
            return True, SahteKare()

        def set(self, prop, deger):
            sarilanlar.append((prop, deger))

        def release(self):
            pass

    class SahteSonuc:
        boxes = []

    class SahteModel:
        names = {0: "insan", 1: "tekerleklisandalye"}

        def __call__(self, *args, **kwargs):
            return [SahteSonuc()]

    class SahteCv2:
        CAP_PROP_FRAME_WIDTH = "w"
        CAP_PROP_FRAME_HEIGHT = "h"
        CAP_PROP_POS_FRAMES = "pos"
        FONT_HERSHEY_SIMPLEX = 0
        _kamera = None

        @staticmethod
        def VideoCapture(yol):
            SahteCv2._kamera = SahteKamera()
            return SahteCv2._kamera

        @staticmethod
        def rectangle(*args, **kwargs):
            pass

        @staticmethod
        def putText(*args, **kwargs):
            pass

        @staticmethod
        def imshow(*args, **kwargs):
            pass

        @staticmethod
        def waitKey(*args, **kwargs):
            return ord("q") if SahteCv2._kamera.kare >= 5 else 0

        @staticmethod
        def destroyAllWindows():
            pass

    def api_cagrisi_olmamali(*args, **kwargs):
        raise AssertionError("Tespit olmadığı halde API'ye iste gitmemeli")

    model_yolu = tmp_path / "best.pt"
    model_yolu.write_bytes(b"")
    video_yolu = tmp_path / "sandalye.mp4"
    video_yolu.write_bytes(b"")
    monkeypatch.setattr(kc, "MODEL_YOLU", str(model_yolu))
    monkeypatch.setattr(kc, "cv2", SahteCv2)
    monkeypatch.setattr(kc, "YOLO", lambda yol: SahteModel())
    monkeypatch.setattr(kc.requests, "post", api_cagrisi_olmamali)
    monkeypatch.setattr(
        kc.sys, "argv",
        ["kamera_istemci.py", "--video", str(video_yolu), "--dongu"],
    )

    kc.main()

    assert sarilanlar == [("pos", 0)]
    assert SahteCv2._kamera.kare == 5  # sarıldıktan sonra da kare okumaya devam etti
    assert "Tekrar modu" in capsys.readouterr().out


def test_sadece_goruntu_modunda_apiye_post_gonderilmez(monkeypatch, tmp_path, capsys):
    """Kiosk açıkken video penceresi tespit üretir ama DB'ye yazmaz."""

    class SahteSonuc:
        boxes = [SahteKutu(250, 220, 430, 360, guven=0.90, sinif=1)]

    class SahteModel:
        names = {0: "insan", 1: "tekerleklisandalye"}

        def __call__(self, *args, **kwargs):
            return [SahteSonuc()]

    class SahteKamera:
        def __init__(self):
            self.kare = 0

        def isOpened(self):
            return True

        def get(self, prop):
            return FRAME_W if prop == "w" else FRAME_H

        def read(self):
            self.kare += 1
            return True, SahteKare()

        def release(self):
            pass

    class SahteCv2:
        CAP_PROP_FRAME_WIDTH = "w"
        CAP_PROP_FRAME_HEIGHT = "h"
        FONT_HERSHEY_SIMPLEX = 0
        _kamera = None

        @staticmethod
        def VideoCapture(yol):
            SahteCv2._kamera = SahteKamera()
            return SahteCv2._kamera

        @staticmethod
        def rectangle(*args, **kwargs):
            pass

        @staticmethod
        def putText(*args, **kwargs):
            pass

        @staticmethod
        def imshow(*args, **kwargs):
            pass

        @staticmethod
        def waitKey(*args, **kwargs):
            return ord("q") if SahteCv2._kamera.kare >= 5 else 0

        @staticmethod
        def destroyAllWindows():
            pass

    def api_cagrisi_olmamali(*args, **kwargs):
        raise AssertionError("Sadece görüntü modunda API'ye iste gitmemeli")

    model_yolu = tmp_path / "best.pt"
    model_yolu.write_bytes(b"")
    video_yolu = tmp_path / "sandalye.mp4"
    video_yolu.write_bytes(b"")
    monkeypatch.setattr(kc, "MODEL_YOLU", str(model_yolu))
    monkeypatch.setattr(kc, "cv2", SahteCv2)
    monkeypatch.setattr(kc, "YOLO", lambda yol: SahteModel())
    monkeypatch.setattr(kc.requests, "post", api_cagrisi_olmamali)
    monkeypatch.setattr(
        kc.sys, "argv",
        ["kamera_istemci.py", "--video", str(video_yolu), "--sadece-goruntu"],
    )

    kc.main()

    out = capsys.readouterr().out
    assert "Sadece görüntü modu" in out
    assert "API'ye bildirim gönderilmedi" in out
