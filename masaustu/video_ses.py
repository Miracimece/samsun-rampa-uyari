"""Video önizlemesinin sesini VLC ile oynatır (görüntü OpenCV'de kalır).

OpenCVVideoCapture ses getirmez; bu yüzden aynı dosyanın ses akışı VLC'nin
``--no-video`` modunda ayrı oynatılır. python-vlc veya VLC kurulu değilse
uygulama sessizce görüntü önizlemesine devam eder, hata vermez.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

try:
    import vlc
except ImportError:  # VLC yoksa video görüntüsü yine çalışır.
    vlc = None  # type: ignore[assignment]

logger = logging.getLogger("sofor_masaustu.video_ses")

# Görüntü zaten CTk etiketinde çiziliyor; VLC yalnızca ses çıkışı yapar.
VLC_SECENEKLERI = (
    "--no-video",
    "--vout=dummy",
    "--no-osd",
    "--repeat",
)

VARSAYILAN_SES = 100


class VideoSes:
    """Tek video dosyası için VLC ses oynatıcısını yönetir."""

    def __init__(self) -> None:
        self._oznek: Any = None
        self._oynatici: Any = None
        self._dosya: str | None = None
        self._ses_seviyesi = VARSAYILAN_SES

    @property
    def kullanilabilir(self) -> bool:
        return vlc is not None

    @property
    def ses_seviyesi(self) -> int:
        return self._ses_seviyesi

    def ses_seviyesi_ayarla(self, seviye: int) -> int:
        """Video sesini 0–100 arasında ayarlar; 0 sessiz demektir."""
        seviye = max(0, min(100, int(seviye)))
        self._ses_seviyesi = seviye
        if self._oynatici is not None:
            try:
                self._oynatici.audio_set_volume(seviye)
            except Exception:
                logger.warning("Video ses seviyesi uygulanamadı.", exc_info=True)
        return seviye

    def _kur(self) -> bool:
        if self._oynatici is not None:
            return True
        if vlc is None:
            return False
        try:
            self._oznek = vlc.Instance(*VLC_SECENEKLERI)
            self._oynatici = self._oznek.media_player_new()
            self._oynatici.audio_set_volume(self._ses_seviyesi)
            return True
        except Exception:
            logger.warning("VLC ses oynatıcısı kurulamadı; video sessiz oynatılacak.")
            self._oznek = None
            self._oynatici = None
            return False

    def baslat(self, dosya_yolu: str) -> bool:
        """Ses akışını başlatır. Başarısızlık uygulamayı durdurmaz."""
        dosya = Path(dosya_yolu)
        if not dosya.is_file() or not self._kur():
            return False
        try:
            self._oynatici.set_media(self._oznek.media_new(str(dosya)))
            self._oynatici.audio_set_volume(self._ses_seviyesi)
            self._oynatici.play()
            self._dosya = str(dosya)
            return True
        except Exception:
            logger.exception("Video sesi başlatılamadı: %s", dosya)
            return False

    def durdur(self) -> None:
        if self._oynatici is None:
            return
        try:
            self._oynatici.stop()
        except Exception:
            logger.warning("Video sesi durdurulamadı.", exc_info=True)
        self._dosya = None

    def caliyor(self) -> bool:
        if self._oynatici is None or vlc is None:
            return False
        try:
            return self._oynatici.get_state() == vlc.State.Playing
        except Exception:
            return False

    def kapat(self) -> None:
        self.durdur()
        self._oynatici = None
        self._oznek = None
