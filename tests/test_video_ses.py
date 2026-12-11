"""Video önizleme sesi (VLC) ve önizleme yazısı regression testleri."""

import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import masaustu.sofor_masaustu as sofor  # noqa: E402
import masaustu.video_ses as video_ses  # noqa: E402


class SahteOynatici:
    def __init__(self) -> None:
        self.media = None
        self.play_calls = 0
        self.stop_calls = 0
        self.volume = None
        self.durum = "stopped"

    def audio_set_volume(self, deger: int) -> None:
        self.volume = deger

    def set_media(self, medya: object) -> None:
        self.media = medya

    def play(self) -> None:
        self.play_calls += 1
        self.durum = "playing"

    def stop(self) -> None:
        self.stop_calls += 1
        self.durum = "stopped"

    def get_state(self) -> str:
        return self.durum


class SahteOzne:
    def __init__(self, *secenekler: str) -> None:
        self.secenekler = secenekler
        self.oynatici = SahteOynatici()

    def media_player_new(self) -> SahteOynatici:
        return self.oynatici

    def media_new(self, yol: str) -> tuple[str, str]:
        return ("media", yol)


def _sahte_vlc(ozne: SahteOzne) -> SimpleNamespace:
    def fabrika(*secenekler: str) -> SahteOzne:
        ozne.secenekler = secenekler
        return ozne

    return SimpleNamespace(
        Instance=fabrika,
        State=SimpleNamespace(Playing="playing"),
    )


def test_vlc_ile_ses_baslar_ve_durur(monkeypatch, tmp_path):
    dosya = tmp_path / "sandalye.mp4"
    dosya.write_bytes(b"video")
    ozne = SahteOzne()
    monkeypatch.setattr(video_ses, "vlc", _sahte_vlc(ozne))

    oynatici = video_ses.VideoSes()
    assert oynatici.kullanilabilir is True
    assert oynatici.baslat(str(dosya)) is True
    assert ozne.secenekler == video_ses.VLC_SECENEKLERI
    assert ozne.oynatici.volume == 100
    assert ozne.oynatici.play_calls == 1
    assert ozne.oynatici.media == ("media", str(dosya))
    assert oynatici.caliyor() is True

    oynatici.durdur()
    assert ozne.oynatici.stop_calls == 1
    assert oynatici.caliyor() is False


def test_vlc_yoksa_sessizce_devam(monkeypatch, tmp_path):
    dosya = tmp_path / "sandalye.mp4"
    dosya.write_bytes(b"video")
    monkeypatch.setattr(video_ses, "vlc", None)

    oynatici = video_ses.VideoSes()
    assert oynatici.kullanilabilir is False
    assert oynatici.baslat(str(dosya)) is False
    oynatici.durdur()
    oynatici.kapat()


def test_dosya_yoksa_ses_baslamaz(monkeypatch, tmp_path):
    ozne = SahteOzne()
    monkeypatch.setattr(video_ses, "vlc", _sahte_vlc(ozne))
    assert video_ses.VideoSes().baslat(str(tmp_path / "yok.mp4")) is False
    assert ozne.oynatici.play_calls == 0


def test_ses_seviyesi_ayarlanir_ve_baslatmada_korunur(monkeypatch, tmp_path):
    dosya = tmp_path / "sandalye.mp4"
    dosya.write_bytes(b"video")
    ozne = SahteOzne()
    monkeypatch.setattr(video_ses, "vlc", _sahte_vlc(ozne))

    oynatici = video_ses.VideoSes()
    assert oynatici.ses_seviyesi_ayarla(0) == 0
    assert oynatici.ses_seviyesi == 0
    assert oynatici.baslat(str(dosya)) is True
    assert ozne.oynatici.volume == 0

    assert oynatici.ses_seviyesi_ayarla(140) == 100
    assert ozne.oynatici.volume == 100


def test_video_sesi_dugmesi_yalnizca_videoyu_susturur():
    class SahteVideoSes:
        def __init__(self):
            self.seviyeler = []

        def ses_seviyesi_ayarla(self, seviye):
            self.seviyeler.append(seviye)

    class SahteDugme:
        def __init__(self):
            self.kwargs = {}

        def configure(self, **kwargs):
            self.kwargs.update(kwargs)

    uyg = SimpleNamespace(
        ses_acik=True,
        video_sesi_acik=True,
        oynatiliyor=True,
        video_ses=SahteVideoSes(),
        btn_video_ses=SahteDugme(),
    )
    uyg._video_ses_dugmesini_guncelle = lambda: (
        sofor.SoforUygulamasi._video_ses_dugmesini_guncelle(uyg)
    )
    uyg._video_ses_seviyesi = lambda: (
        100 if uyg.ses_acik and uyg.video_sesi_acik else 0
    )

    sofor.SoforUygulamasi._video_ses_degistir(uyg)
    assert uyg.video_sesi_acik is False
    assert uyg.video_ses.seviyeler == [0]
    assert uyg.btn_video_ses.kwargs["text"] == "Sesi aç"

    sofor.SoforUygulamasi._video_ses_degistir(uyg)
    assert uyg.video_sesi_acik is True
    assert uyg.video_ses.seviyeler == [0, 100]
    assert uyg.btn_video_ses.kwargs["text"] == "Sesi kıs"


def test_kameraya_don_videoyu_durdurup_kamerayi_baslatir():
    olaylar = []

    class SahteEtiket:
        def configure(self, **kwargs):
            pass

    uyg = SimpleNamespace(
        oynatiliyor=True,
        ardisik_dogrulama=7,
        _onizleme_imaj=object(),
        kamera_etiketi=SahteEtiket(),
        kamera_durum=SahteEtiket(),
    )
    uyg._oynatmayi_durdur = lambda: olaylar.append("durdur")
    uyg._onizleme_metni = lambda metin, renk=None: olaylar.append(("metin", metin))
    uyg._kamerayi_baslat = lambda: olaylar.append("kamera")

    sofor.SoforUygulamasi._kameraya_don(uyg)

    assert olaylar == ["durdur", ("metin", "Kamera açılıyor"), "kamera"]
    assert uyg.oynatiliyor is False
    assert uyg.ardisik_dogrulama == 0


def test_ses_kapat_video_sesini_de_durdurur(monkeypatch):
    olaylar = []

    class SahteSes:
        def baslat(self, dosya: str) -> None:
            olaylar.append(("baslat", dosya))

        def ses_seviyesi_ayarla(self, seviye: int) -> None:
            olaylar.append(("seviye", seviye))

        def durdur(self) -> None:
            olaylar.append("durdur")

    class SahteDugme:
        def configure(self, **kwargs: object) -> None:
            pass

    uyg = SimpleNamespace(
        ses_acik=False,
        oynatiliyor=True,
        video_dosyasi="sandalye.mp4",
        video_ses=SahteSes(),
        ses_dugmesi=SahteDugme(),
        _ses_bildirim_kimligi=None,
        root=SimpleNamespace(after_cancel=lambda kimlik: None),
    )
    uyg._ses_dugmesini_guncelle = lambda: None
    uyg._video_ses_seviyesi = lambda: 100
    monkeypatch.setattr(sofor, "ses_acik_kaydet", lambda deger: None)
    monkeypatch.setattr(sofor, "tek_bip", lambda *args: None)
    monkeypatch.setattr(sofor, "konusma_durdur", lambda: None)

    # False -> True: açılış bipi + oynatılıyorsa video sesi başlar.
    sofor.SoforUygulamasi._ses_degistir(uyg)
    assert olaylar == [("seviye", 100), ("baslat", "sandalye.mp4")]

    # True -> False: konuşma ve video sesi kesilir.
    sofor.SoforUygulamasi._ses_degistir(uyg)
    assert olaylar[-1] == "durdur"


def test_onizleme_yazisi_gorsel_varken_de_temizlenir():
    class SahteEtiket:
        def __init__(self) -> None:
            self.kwargs: dict[str, object] = {}

        def configure(self, **kwargs: object) -> None:
            self.kwargs.update(kwargs)

    uyg = SimpleNamespace(
        _onizleme_imaj=object(),  # CTkImage varmış gibi
        kamera_etiketi=SahteEtiket(),
    )
    sofor.SoforUygulamasi._onizleme_metni(uyg, "")
    assert uyg.kamera_etiketi.kwargs["text"] == ""
