"""Saf yardımcı fonksiyonlar için masaüstü uygulaması testleri."""

import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from urllib.parse import unquote

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import yolo.kamera_istemci as kc  # noqa: E402
from masaustu import sofor_masaustu  # noqa: E402
from masaustu.sofor_masaustu import (  # noqa: E402
    DURUM_RENK,
    KONUSMA_GECIKMESI_MS,
    RENK,
    SoforUygulamasi,
    SIMGELER,
    UYARI_BIP_FREKANSI,
    UYARI_BIP_SAYISI,
    UYARI_BIP_SURE_MS,
    UYARI_KONUSMA_METNI,
    _arg_degeri,
    ayar_kaydet,
    ayar_yukle,
    bekleyen_tespit,
    geri_sayim_metni,
    kisa_bip,
    kisa_yol_adi,
    olay_ayristir,
    ses_acik_kaydet,
    ses_acik_yukle,
    tek_bip,
    uyari_sesi,
    video_kare_isaretle,
)


def test_bekleyen_tespit_plakaya_gore_secilir():
    loglar = [
        {"LogID": 3, "Plaka": "06 ABC 123", "OnayDurumu": 1},
        {"LogID": 2, "Plaka": "06 ABC 123", "OnayDurumu": 0},
        {"LogID": 1, "Plaka": "55 SBB 011", "OnayDurumu": 0},
    ]

    sonuc = bekleyen_tespit(loglar, "06 ABC 123")

    assert sonuc["LogID"] == 2


def test_bekleyen_tespit_yoksa_none_doner():
    loglar = [{"LogID": 1, "Plaka": "06 ABC 123", "OnayDurumu": 2}]
    assert bekleyen_tespit(loglar, "06 ABC 123") is None


def test_pencere_boyutu_ekrani_asmaz():
    hesapla = sofor_masaustu.pencere_boyutu_hesapla
    assert hesapla("Yan yana (ekranın yarısı)", 1920, 1080) == (960, 1000)
    assert hesapla("1920 × 1080", 1366, 768) == (1366, 688)
    assert hesapla("Ekrana sığdır", 1280, 720) == (1280, 640)


def test_olcek_uygulamasi_tam_ekran_pencere_sinirlarini_acar(monkeypatch):
    islemler = []
    monkeypatch.setattr(sofor_masaustu.ctk, "set_widget_scaling",
                        lambda oran: islemler.append(("olcek", oran)))
    root = SimpleNamespace(
        minsize=lambda w, h: islemler.append(("min", w, h)),
        maxsize=lambda w, h: islemler.append(("max", w, h)),
        winfo_screenwidth=lambda: 1920,
        winfo_screenheight=lambda: 1080,
    )
    sofor_masaustu.gorunum_olcegi_uygula(root, 1.1)
    assert islemler == [("olcek", 1.1), ("min", 360, 400), ("max", 3840, 2160)]


def test_gorunum_ayarlari_diger_tercihleri_korur(monkeypatch, tmp_path):
    monkeypatch.setattr(sofor_masaustu, "CONFIG_YOLU", tmp_path / "config.json")
    ayar_kaydet(7)
    ses_acik_kaydet(False)
    sofor_masaustu.gorunum_ayari_kaydet("1024 × 768", "%110")
    assert ayar_yukle() == 7
    assert ses_acik_yukle() is False
    assert sofor_masaustu._ayar_verisi()["PencereBoyutu"] == "1024 × 768"
    assert sofor_masaustu._ayar_verisi()["YaziOlcegi"] == "%110"


def test_sunumda_eski_canik_talebi_yeni_turkis_talebine_karismaz(monkeypatch):
    eski = {"LogID": 118, "Plaka": "55 SBB 011", "OnayDurumu": 0, "DurakAdi": "Canik Belediyesi"}
    yeni = {"LogID": 140, "Plaka": "55 SBB 011", "OnayDurumu": 0, "DurakAdi": "Türkiş"}
    monkeypatch.setattr(sofor_masaustu, "SUNUM_BASLANGIC_LOG_ID", 139)
    assert bekleyen_tespit([eski], "55 SBB 011") is None
    assert bekleyen_tespit([yeni, eski], "55 SBB 011")["DurakAdi"] == "Türkiş"
    monkeypatch.setattr(sofor_masaustu, "SUNUM_BASLANGIC_LOG_ID", None)
    assert bekleyen_tespit([eski], "55 SBB 011")["DurakAdi"] == "Canik Belediyesi"


def test_sunum_arac_secimi_panele_bildirilir(monkeypatch):
    import queue
    import threading
    cagrilar = []

    class AnindaThread:
        def __init__(self, target, daemon): self.target = target
        def start(self): self.target()

    monkeypatch.setattr(sofor_masaustu.threading, "Thread", AnindaThread)
    monkeypatch.setattr(sofor_masaustu.requests, "put", lambda url, json, timeout:
                        (cagrilar.append((url, json)) or
                         SimpleNamespace(raise_for_status=lambda: None)))
    uygulama = SimpleNamespace(secili_id=10, _sunum_esitle_kilidi=threading.Lock(),
                               kuyruk=queue.Queue())
    SoforUygulamasi._sunum_aracini_esitle(uygulama)
    assert cagrilar[0][0].endswith("/api/sunum-baglami/arac")
    assert cagrilar[0][1] == {"OtobusID": 10}
    assert uygulama.kuyruk.get_nowait() == ("sunum_esitle_ok", 10)


def test_sse_olay_ayristir():
    olay, veri = olay_ayristir(
        ["event: tespit", 'data: {"LogID": 7, "OtobusID": 1}']
    )

    assert olay == "tespit"
    assert veri == '{"LogID": 7, "OtobusID": 1}'


def test_geri_sayim_metni():
    metin = geri_sayim_metni(10)

    assert "RAMPA AÇILDI" in metin
    assert "10" in metin


def test_durum_paleti_tum_ekran_durumlarini_kapsar():
    beklenen = {"bos", "bekliyor", "gonderiliyor", "acildi", "reddedildi"}

    assert beklenen <= set(DURUM_RENK)
    assert all(len(renkler) == 5 for renkler in DURUM_RENK.values())
    assert len({renkler[0] for renkler in DURUM_RENK.values()}) == len(beklenen)


def test_kurumsal_palet_ve_simgeler_tutarlı():
    # backend/panel.html varsayılan (açık) tema token'ları.
    assert set(SIMGELER) == set(DURUM_RENK)
    assert RENK["bg"] == "#f4f6fa"
    assert RENK["panel"] == "#ffffff"
    assert RENK["primary"] == "#0284c7"
    assert RENK["green"] == "#059669"
    assert RENK["red"] == "#dc2626"


def test_arac_kimligi_config_dosyasina_kaydedilir(tmp_path, monkeypatch):
    import masaustu.sofor_masaustu as modul

    monkeypatch.setattr(modul, "CONFIG_YOLU", tmp_path / "sofor_config.json")
    monkeypatch.delenv("APPDATA", raising=False)

    ayar_kaydet(42)
    assert ayar_yukle() == 42


def test_ses_tercihi_arac_kimligini_bozmadan_kaydedilir(tmp_path, monkeypatch):
    import masaustu.sofor_masaustu as modul

    monkeypatch.setattr(modul, "CONFIG_YOLU", tmp_path / "sofor_config.json")

    ayar_kaydet(42)
    ses_acik_kaydet(False)
    assert ayar_yukle() == 42
    assert ses_acik_yukle() is False

    ses_acik_kaydet(True)
    assert ayar_yukle() == 42
    assert ses_acik_yukle() is True


def test_ses_acilis_bipi_sitedeki_gibi_880_hz(monkeypatch):
    import masaustu.sofor_masaustu as modul

    beep_calls = []

    class SahteWinSound:
        @staticmethod
        def Beep(frekans, sure):
            beep_calls.append((frekans, sure))

    monkeypatch.setattr(modul, "winsound", SahteWinSound)
    tek_bip(modul.SES_ACILIS_BIP_FREKANSI, modul.UYARI_BIP_SURE_MS)
    assert beep_calls == [(880, 180)]


def test_ses_dugmesi_durum_metinleri():
    class SahteDugme:
        def __init__(self):
            self.kwargs = {}

        def configure(self, **kwargs):
            self.kwargs = kwargs

    class SahteUygulama:
        pass

    uyg = SahteUygulama()
    uyg.ses_dugmesi = SahteDugme()
    uyg.ses_acik = False
    SoforUygulamasi._ses_dugmesini_guncelle(uyg)
    assert uyg.ses_dugmesi.kwargs["text"] == "○ Ses kapalı"

    uyg.ses_acik = True
    SoforUygulamasi._ses_dugmesini_guncelle(uyg)
    assert uyg.ses_dugmesi.kwargs["text"] == "● Ses açık"

    SoforUygulamasi._ses_dugmesini_guncelle(uyg, caliyor=True)
    assert uyg.ses_dugmesi.kwargs["text"] == "● Ses çalıyor"


def test_tespit_uyarisi_edge_ile_sitedeki_ayni_ses(monkeypatch, tmp_path):
    import masaustu.sofor_masaustu as modul

    edge_yolu = tmp_path / "msedge.exe"
    edge_yolu.write_bytes(b"")
    beep_calls = []
    sleep_calls = []
    popen_calls = []

    class SahteWinSound:
        @staticmethod
        def Beep(frekans, sure):
            beep_calls.append((frekans, sure))

    class SahtePopen:
        def __init__(self, args, **kwargs):
            popen_calls.append((args, kwargs))

        def poll(self):
            return None

        def terminate(self):
            pass

    monkeypatch.setattr(modul, "winsound", SahteWinSound)
    monkeypatch.setattr(modul, "sys", SimpleNamespace(platform="win32"))
    monkeypatch.setattr(modul, "EDGE_YOLLARI", [str(edge_yolu)])
    monkeypatch.setattr(modul, "EDGE_PROFIL_YOLU", tmp_path / "profil")
    monkeypatch.setattr(modul, "subprocess", SimpleNamespace(
        Popen=SahtePopen, DEVNULL=-3, CREATE_NO_WINDOW=0x08000000,
    ))
    monkeypatch.setattr(modul, "_aktif_konusma", None)
    monkeypatch.setattr(modul.time, "sleep", sleep_calls.append)

    modul.uyari_sesi("Atatürk Bulvarı")

    assert beep_calls == [(1000, 180)] * 3
    assert sleep_calls == [0.12, 0.12]
    assert len(popen_calls) == 1
    args, kwargs = popen_calls[0]
    assert args[0] == str(edge_yolu)
    assert "--autoplay-policy=no-user-gesture-required" in args
    assert "--no-first-run" in args
    assert "--window-size=420,260" in args
    app_arg = next(arg for arg in args if arg.startswith("--app="))
    url = app_arg.split("=", 1)[1]
    assert url.startswith(modul.SES_HTML_YOLU.as_uri() + "#")
    metin = unquote(url.split("#", 1)[1])
    assert metin == UYARI_KONUSMA_METNI.format(durak="Atatürk Bulvarı")
    assert kwargs["creationflags"] == 0x08000000


def test_kisa_bip_tek_beep_ve_konusma_yok(monkeypatch):
    import masaustu.sofor_masaustu as modul

    beep_calls = []

    class SahteWinSound:
        @staticmethod
        def Beep(frekans, sure):
            beep_calls.append((frekans, sure))

    def konusma_cagirilmamali(*args, **kwargs):
        raise AssertionError("Kısa bip konuşma başlatmamalı")

    monkeypatch.setattr(modul, "winsound", SahteWinSound)
    monkeypatch.setattr(modul, "konusma_yap", konusma_cagirilmamali)

    kisa_bip()

    assert beep_calls == [(1000, 250)]


def test_tespit_olayi_baglanti_hatasi_ve_bos_liste(monkeypatch):
    import queue
    from unittest.mock import Mock
    m = sofor_masaustu
    app = object.__new__(m.SoforUygulamasi)
    app.secili_id, app._istek_no, app.aktif_log = 1, 0, None
    app.kuyruk = queue.Queue()
    app._secili_plaka = lambda: "55 SBB 011"
    app._talep_goster = Mock()
    app._kamera_guncelle = Mock()
    app.root = Mock()
    olay = '{"LogID":5,"OtobusID":1,"DurakAdi":"Atatürk Caddesi","Plaka":"55 SBB 011"}'
    monkeypatch.setattr(m.threading, "Thread", lambda target, daemon: SimpleNamespace(start=target))
    sorgu = Mock(side_effect=[[], m.requests.ConnectionError(), [
        dict(LogID=6, Plaka="55 SBB 011", OnayDurumu=0)]])
    monkeypatch.setattr(m, "son_tespitleri_getir", sorgu)
    app._tespit_olayi(olay)
    app._kuyrugu_isle()
    app._talep_goster.assert_not_called()
    app._tespit_olayi(olay)
    app._kuyrugu_isle()
    assert app._talep_goster.call_args.args[0]["DurakAdi"] == "Atatürk Caddesi"
    app.aktif_log = {"LogID": 5}
    app._bekleyenleri_yukle()
    app._kuyrugu_isle()
    assert app._talep_goster.call_args.args[0]["LogID"] == 6


def test_web_ve_masaustu_uyari_parametreleri_ayni():
    panel = (ROOT / "backend" / "panel.html").read_text(encoding="utf-8")

    assert "bipCal(3, 1000)" in panel
    assert "osc.stop(baslangic + 0.18)" in panel
    assert "const durak = tespit.DurakAdi || 'ilgili';" in panel
    assert (
        "'Dikkat! ' + durak + ' durağında engelli yolcu bekliyor. "
        "Şoför ekranında onay bekleniyor.'"
    ) in panel
    assert (UYARI_BIP_SAYISI, UYARI_BIP_FREKANSI, UYARI_BIP_SURE_MS) == (3, 1000, 180)
    assert KONUSMA_GECIKMESI_MS == 1000

    html = (ROOT / "masaustu" / "ses.html").read_text(encoding="utf-8")
    assert "speechSynthesis.cancel()" in html
    assert "konusma.lang = 'tr-TR'" in html
    assert "konusma.rate = 0.95" in html
    assert "speechSynthesis.onvoiceschanged" in html
    assert f"setTimeout(konus, {KONUSMA_GECIKMESI_MS})" in html


class SahteDizi(list):
    def tolist(self):
        return list(self)


class SahteKutu:
    def __init__(self, x1, y1, x2, y2, guven, sinif):
        self.xyxy = [SahteDizi([x1, y1, x2, y2])]
        self.cls = [sinif]
        self.conf = [guven]


SINIF_ADLARI = {0: "insan", 1: "tekerleklisandalye"}
KABUL_IDLERI = {1}
KATI_IDLERI = {1}


def test_video_arg_degerini_okur(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["sofor_masaustu.py", "--video", "video.mp4"])
    assert _arg_degeri("--video") == "video.mp4"

    monkeypatch.setattr(sys, "argv", ["sofor_masaustu.py"])
    assert _arg_degeri("--video") is None


def test_kisa_yol_adi():
    assert kisa_yol_adi(Path("videos/tekerleklisandalye.mp4")) == "tekerleklisandalye.mp4"
    uzun = "cok_uzun_bir_video_dosyasi_adi_buraya_gelsin.mp4"
    kisa = kisa_yol_adi(uzun, uzunluk=20)
    assert len(kisa) == 20
    assert kisa.endswith("…")


def test_video_onizleme_sadece_dogrulanmis_sandalyeyi_cizer():
    kare = np.zeros((480, 640, 3), dtype=np.uint8)
    sandalye = SahteKutu(200, 100, 500, 400, guven=0.88, sinif=1)
    insan = SahteKutu(280, 60, 340, 260, guven=0.95, sinif=0)
    dusuk_guven = SahteKutu(200, 100, 500, 400, guven=0.70, sinif=1)

    isaretli, guvenler = video_kare_isaretle(
        kare, [sandalye, insan, dusuk_guven],
        SINIF_ADLARI, KABUL_IDLERI, KATI_IDLERI, kc.MIN_GUVEN,
    )

    assert guvenler == [0.88]  # insan ve eşik altı kutu çizilmez
    assert np.any(np.all(isaretli == [0, 255, 0], axis=2))
    assert np.all(kare == 0)  # orijinal kare değiştirilmez


def test_video_onizleme_esik_altinda_kutu_cizmez():
    kare = np.zeros((480, 640, 3), dtype=np.uint8)
    dusuk_guven = SahteKutu(200, 100, 500, 400, guven=0.74, sinif=1)

    isaretli, guvenler = video_kare_isaretle(
        kare, [dusuk_guven], SINIF_ADLARI, KABUL_IDLERI, KATI_IDLERI, kc.MIN_GUVEN
    )

    assert guvenler == []
    assert np.all(isaretli == 0)


class SahteVideoUygulamasi:
    secili_id = 7
    son_tespit_gonderme = 0.0


def test_video_tespiti_secili_otobuse_gonderir(monkeypatch):
    cagri: dict[str, Any] = {}

    def sahte_post(url, json, timeout):
        cagri.update(url=url, json=json, timeout=timeout)
        return SimpleNamespace(status_code=201, json=lambda: {"LogID": 321}, text="")

    monkeypatch.setattr(sofor_masaustu.requests, "post", sahte_post)
    monkeypatch.setattr(sofor_masaustu.requests, "get", lambda *a, **k:
                        SimpleNamespace(raise_for_status=lambda: None,
                                        json=lambda: {"DurakID": 25}))
    uyg = SahteVideoUygulamasi()
    SoforUygulamasi._video_tespit_gonder(uyg, 0.9123)

    assert cagri["url"].endswith("/api/tespit")
    assert cagri["json"]["OtobusID"] == 7
    assert cagri["json"]["DurakID"] == 25
    assert cagri["json"]["YoloGuvenSkoru"] == 0.91
    assert uyg.son_tespit_gonderme > 0


def test_durak_secilmeden_video_tespiti_gonderilmez(monkeypatch):
    import queue
    monkeypatch.setattr(sofor_masaustu.requests, "get", lambda *a, **k:
                        SimpleNamespace(raise_for_status=lambda: None,
                                        json=lambda: {"DurakID": None}))
    def post_etme(*a, **k):
        raise AssertionError("Durak seçilmeden tespit gönderilmemeli")
    monkeypatch.setattr(sofor_masaustu.requests, "post", post_etme)
    uyg = SahteVideoUygulamasi()
    uyg.kuyruk = queue.Queue()
    SoforUygulamasi._video_tespit_gonder(uyg, 0.92)
    assert uyg.kuyruk.get_nowait() == ("durak_hatasi", "Önce durak seçin")


def test_masaustu_arac_bazli_bekleyen_sorgusu(monkeypatch):
    import masaustu.sofor_masaustu as modul

    def getir(url, params, timeout):
        assert params == {"otobus_id": 7, "bekleyen": "true"}
        return SimpleNamespace(raise_for_status=lambda: None, json=lambda: [])

    monkeypatch.setattr(modul.requests, "get", getir)
    assert modul.son_tespitleri_getir(7) == []
