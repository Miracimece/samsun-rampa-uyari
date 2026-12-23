"""Windows masaüstü şoför onay ekranı (CustomTkinter, açık kurumsal kiosk).

Görsel dil: backend/panel.html ve rapor.html'in varsayılan açık teması.
Amaç operasyondur: tespit gelince doğru veriyi göstermek ve tek net
aksiyonu (onay/red) hızlıca aldırmaktır. Dekoratif kart, uydurma metrik
veya gereksiz animasyon yoktur.

API, SSE ve veritabanı davranışı değişmemiştir. Web /sofor ekranı korunur.
"""

from __future__ import annotations

import json
import logging
import os
import queue
import subprocess
import sys
import threading
import time
import tkinter as tk
from tkinter import filedialog
from urllib.parse import quote
from collections.abc import Mapping, Sequence
from datetime import datetime
from pathlib import Path
from typing import Any

import customtkinter as ctk
import requests
from PIL import Image

try:
    import cv2
except ImportError:  # Kamera önizlemesi opsiyonel.
    cv2 = None

try:
    import winsound
except ImportError:  # Windows dışında sessizce devam et.
    winsound = None

logger = logging.getLogger("sofor_masaustu")

# Komut dosyası doğrudan çalıştırıldığında sys.path[0] masaustu/ klasörü olur.
PROJE_KOK = Path(__file__).resolve().parent.parent
if str(PROJE_KOK) not in sys.path:
    sys.path.insert(0, str(PROJE_KOK))

from masaustu.video_ses import VideoSes  # noqa: E402


def _arg_degeri(ad: str) -> str | None:
    """--ad degerini komut satırından okur; yoksa None döndürür."""
    if ad in sys.argv:
        konum = sys.argv.index(ad)
        if konum + 1 < len(sys.argv):
            return sys.argv[konum + 1]
    return None


VIDEO_DOSYASI = _arg_degeri("--video")  # yalnızca test önizlemesi için

API_URL = os.getenv("API_URL", "http://127.0.0.1:8000").rstrip("/")
SSE_URL = API_URL + "/api/olaylar"
BEKLEME_SANIYE = max(1, int(os.getenv("RAMPA_BEKLEME_SANIYE", "10")))
OTOMATIK_ONAY = "--otomatik-onay" in sys.argv  # yalnızca otomatik test içindir
SUNUM_BASLANGIC_LOG_ID = int(os.environ["SUNUM_BASLANGIC_LOG_ID"]) if "SUNUM_BASLANGIC_LOG_ID" in os.environ else None

# backend/panel.html sesliUyariCal() ile aynı uyarı: 3 bip + tr-TR konuşma.
UYARI_BIP_SAYISI = 3
UYARI_BIP_FREKANSI = 1000
UYARI_BIP_SURE_MS = 180
UYARI_BIP_ARALIK_MS = 120  # 0.3 sn başlangıç aralığı (web: i * 0.3)
UYARI_KONUSMA_METNI = (
    "Dikkat! {durak} durağında engelli yolcu bekliyor. "
    "Şoför ekranında onay bekleniyor."
)
KONUSMA_GECIKMESI_MS = 1000  # web: setTimeout(..., 1000)
SES_ACILIS_BIP_FREKANSI = 880  # web: bipCal(1, 880)
SES_CALIYOR_SURE_MS = 6500  # 3 bip + 1 sn gecikme + konuşma süresi

# Konuşma, sitenin kullandığı Edge speechSynthesis motorunda yapılır.
EDGE_YOLLARI = [
    os.getenv("EDGE_PATH", ""),
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
]
SES_HTML_YOLU = Path(__file__).with_name("ses.html")
EDGE_PROFIL_YOLU = (
    Path(os.getenv("TEMP", str(Path.home())))
    / "SamsunRampa"
    / "edge-tts-profili"
)

CONFIG_YOLU = (
    Path(os.getenv("APPDATA", str(Path.home())))
    / "SamsunRampa"
    / "sofor_config.json"
)

# backend/panel.html :root (açık tema) değerleriyle aynı palet.
RENK = {
    "bg": "#f4f6fa",
    "panel": "#ffffff",
    "panel2": "#f8fafc",
    "border": "#e2e8f0",
    "border_hover": "#cbd5e1",
    "text": "#0f172a",
    "body": "#334155",
    "muted": "#64748b",
    "faint": "#94a3b8",
    "primary": "#0284c7",
    "primary_hover": "#0369a1",
    "primary_light": "#e0f2fe",
    "cyan": "#0284c7",
    "green": "#059669",
    "green_light": "#ecfdf5",
    "green_border": "#a7f3d0",
    "red": "#dc2626",
    "red_light": "#fef2f2",
    "red_border": "#fecaca",
    "amber": "#d97706",
    "amber_light": "#fffbeb",
    "amber_border": "#fde68a",
}

# Segoe UI: Windows sistem yazısı. Sayısal alanlar Consolas (tabular).
YAZI = {
    "marka": ("Segoe UI", 18, "bold"),
    "marka_alt": ("Segoe UI", 11, "normal"),
    "bolum": ("Segoe UI", 13, "bold"),
    "etiket": ("Segoe UI", 10, "normal"),
    "govde": ("Segoe UI", 13, "normal"),
    "deger": ("Segoe UI", 15, "bold"),
    "durum": ("Segoe UI", 26, "bold"),
    "aciklama": ("Segoe UI", 13, "normal"),
    "buton": ("Segoe UI", 15, "bold"),
    "kucuk": ("Segoe UI", 11, "normal"),
    "saat": ("Consolas", 22, "bold"),
    "sayac": ("Consolas", 38, "bold"),
    "simge": ("Segoe UI Symbol", 34, "bold"),
    "monogram": ("Segoe UI", 14, "bold"),
}

BOSLUK = {"xs": 4, "sm": 8, "md": 12, "lg": 16, "xl": 24, "xxl": 32}

# (zemin, vurgu, başlık, açıklama, simge zemini)
DURUM_RENK: dict[str, tuple[str, str, str, str, str]] = {
    "bos": (
        RENK["panel2"], RENK["primary"], RENK["text"], RENK["muted"],
        RENK["primary_light"],
    ),
    "bekliyor": (
        RENK["amber_light"], RENK["amber"], "#92400e", "#78350f", "#fef3c7",
    ),
    "gonderiliyor": (
        RENK["primary_light"], RENK["primary"], "#075985", RENK["primary_hover"],
        "#bae6fd",
    ),
    "acildi": (
        RENK["green_light"], RENK["green"], "#065f46", "#047857", "#d1fae5",
    ),
    "reddedildi": (
        RENK["red_light"], RENK["red"], "#991b1b", "#b91c1c", RENK["red_border"],
    ),
}

SIMGELER = {
    "bos": "●",
    "bekliyor": "!",
    "gonderiliyor": "…",
    "acildi": "✓",
    "reddedildi": "✕",
}


def _ayar_verisi() -> dict[str, Any]:
    """Config dosyasını okur; bozuksa boş sözlük döndürür."""
    try:
        veri = json.loads(CONFIG_YOLU.read_text(encoding="utf-8"))
        return veri if isinstance(veri, dict) else {}
    except (OSError, ValueError, json.JSONDecodeError):
        return {}


def _ayar_yaz(veri: dict[str, Any]) -> None:
    try:
        CONFIG_YOLU.parent.mkdir(parents=True, exist_ok=True)
        CONFIG_YOLU.write_text(
            json.dumps(veri, ensure_ascii=False, sort_keys=True),
            encoding="utf-8",
        )
    except OSError:
        pass


def ayar_yukle() -> int:
    """Kaydedilmiş araç kimliğini okur; yoksa varsayılan 1."""
    try:
        return int(_ayar_verisi().get("OtobusID", 1))
    except (TypeError, ValueError):
        return 1


def ayar_kaydet(otobus_id: int) -> None:
    veri = _ayar_verisi()
    veri["OtobusID"] = int(otobus_id)
    _ayar_yaz(veri)


def ses_acik_yukle() -> bool:
    """Sesli uyarı tercihi; ilk çalıştırmada açık kalır."""
    return bool(_ayar_verisi().get("SesAcik", True))


def ses_acik_kaydet(acik: bool) -> None:
    """Ses aç/kapa tercihini araç kimliğini bozmadan yazar."""
    veri = _ayar_verisi()
    veri["SesAcik"] = bool(acik)
    _ayar_yaz(veri)


PENCERE_BOYUTLARI = {
    "Ekrana sığdır": None,
    "Yan yana (ekranın yarısı)": "yarim",
    "1024 × 768": (1024, 768),
    "1280 × 720": (1280, 720),
    "1366 × 768": (1366, 768),
    "1920 × 1080": (1920, 1080),
}
YAZI_OLCEKLERI = {"%90": 0.9, "%100": 1.0, "%110": 1.1, "%120": 1.2}


def pencere_boyutu_hesapla(secim: str, ekran_en: int, ekran_boy: int) -> tuple[int, int]:
    """İstenen pencereyi ekrandan taşırmadan hesapla; sistem çözünürlüğünü değiştirme."""
    en = max(1, int(ekran_en))
    boy = max(1, int(ekran_boy) - 80)
    tercih = PENCERE_BOYUTLARI.get(secim)
    if tercih == "yarim":
        return max(1, en // 2), boy
    if isinstance(tercih, tuple):
        return min(tercih[0], en), min(tercih[1], boy)
    return en, boy


def gorunum_ayari_kaydet(boyut: str, olcek: str) -> None:
    veri = _ayar_verisi()
    veri["PencereBoyutu"] = boyut
    veri["YaziOlcegi"] = olcek
    _ayar_yaz(veri)


def gorunum_olcegi_uygula(root: ctk.CTk, olcek: float) -> None:
    """CustomTkinter ölçek değişimindeki geçici pencere sınırını kaldırır."""
    ctk.set_widget_scaling(olcek)
    root.minsize(360, 400)
    root.maxsize(root.winfo_screenwidth() * 2, root.winfo_screenheight() * 2)


def otobusleri_getir() -> list[dict[str, Any]]:
    cevap = requests.get(API_URL + "/api/otobusler", timeout=5)
    cevap.raise_for_status()
    return cevap.json()


def son_tespitleri_getir(otobus_id: int) -> list[dict[str, Any]]:
    cevap = requests.get(
        API_URL + "/api/son-tespitler",
        params={"otobus_id": otobus_id, "bekleyen": "true"}, timeout=5,
    )
    cevap.raise_for_status()
    return cevap.json()


def bekleyen_tespit(loglar: list[dict[str, Any]], plaka: str) -> dict[str, Any] | None:
    """Verilen plakaya ait en yeni onay bekleyen tespiti döndürür."""
    return next(
        (
            log
            for log in loglar
            if int(log.get("OnayDurumu", 0)) == 0 and log.get("Plaka") == plaka
            and (SUNUM_BASLANGIC_LOG_ID is None or int(log["LogID"]) > SUNUM_BASLANGIC_LOG_ID)
        ),
        None,
    )


def olay_ayristir(satirlar: list[str]) -> tuple[str | None, str]:
    """SSE satırlarından (event, data) çifti çıkarır."""
    olay = None
    veri: list[str] = []
    for satir in satirlar:
        if satir.startswith("event:"):
            olay = satir.split(":", 1)[1].strip()
        elif satir.startswith("data:"):
            veri.append(satir.split(":", 1)[1].strip())
    return olay, "\n".join(veri)


def geri_sayim_metni(saniye: int) -> str:
    return f"RAMPA AÇILDI (SİMÜLASYON) — {saniye} sn bekleniyor"


_aktif_konusma: subprocess.Popen[bytes] | None = None


def tek_bip(frekans: int, sure_ms: int) -> None:
    """Tek bip; sessiz ortamlarda (winsound yok) hiçbir şey yapmaz."""
    if winsound is not None:
        try:
            winsound.Beep(frekans, sure_ms)
        except Exception:
            pass


def kisa_bip() -> None:
    """Onay hatası/sonucu için tek kısa bip (web panelinde karşılığı yok)."""
    tek_bip(1000, 250)


def konusma_durdur() -> None:
    """Devam eden Edge konuşmasını web'deki speechSynthesis.cancel() gibi keser."""
    global _aktif_konusma
    if _aktif_konusma is not None and _aktif_konusma.poll() is None:
        try:
            _aktif_konusma.terminate()
        except Exception:
            pass
    _aktif_konusma = None


def konusma_yap(metin: str) -> None:
    """Edge speechSynthesis ile siteyle aynı tr-TR sesi kullanır (yeni paket yok)."""
    global _aktif_konusma
    if sys.platform != "win32":
        return
    edge = next((yol for yol in EDGE_YOLLARI if yol and os.path.exists(yol)), None)
    if edge is None:
        logger.warning("Edge bulunamadı; Türkçe sesli uyarı devre dışı")
        return
    try:
        konusma_durdur()
        EDGE_PROFIL_YOLU.mkdir(parents=True, exist_ok=True)
        url = SES_HTML_YOLU.as_uri() + "#" + quote(metin, safe="")
        _aktif_konusma = subprocess.Popen(
            [
                edge,
                "--app=" + url,
                "--no-first-run",
                "--no-default-browser-check",
                "--disable-extensions",
                "--autoplay-policy=no-user-gesture-required",
                "--user-data-dir=" + str(EDGE_PROFIL_YOLU),
                "--window-size=420,260",  # 1x1 pencerede Edge konuşma başlatmıyor
                "--window-position=-32000,-32000",
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except Exception:
        logger.warning("Edge ile sesli konuşma başlatılamadı", exc_info=True)


def uyari_sesi(durak_adi: str) -> None:
    """Tespit olayında web panel ile aynı uyarıyı çalar."""
    konusma_yap(UYARI_KONUSMA_METNI.format(durak=durak_adi or "—"))
    for indis in range(UYARI_BIP_SAYISI):
        if indis:
            time.sleep(UYARI_BIP_ARALIK_MS / 1000)
        if winsound is not None:
            try:
                winsound.Beep(UYARI_BIP_FREKANSI, UYARI_BIP_SURE_MS)
            except Exception:
                pass


def kisa_yol_adi(yol: str | Path, uzunluk: int = 42) -> str:
    """Önizleme etiketinde uzun dosya yollarını kısaltır."""
    ad = Path(yol).name
    return ad if len(ad) <= uzunluk else ad[: uzunluk - 1] + "…"


def video_kare_isaretle(
    kare: Any,
    kutular: Any,
    sinif_adlari: Mapping[int, str] | Sequence[str],
    kabul_idleri: set[int],
    kati_idleri: set[int],
    esik: float,
) -> tuple[Any, list[float]]:
    """Yalnızca doğrulanmış engelli aracına yeşil kutu çizer.

    İnsan, bebek/market arabası ve eşik altı tespitler çizilmez. Geometri
    filtresi üretimdeki kamera istemcisiyle aynı fonksiyondan gelir.
    """
    from yolo import kamera_istemci as kc  # YOLO yalnızca video modunda gerekir

    gosterim = kare.copy()
    yukseklik, genislik = kare.shape[:2]
    adlar = (
        dict(sinif_adlari)
        if isinstance(sinif_adlari, Mapping)
        else dict(enumerate(sinif_adlari))
    )
    guvenler: list[float] = []
    for box in kutular:
        sinif_id = int(box.cls[0])
        if sinif_id not in kabul_idleri:
            continue
        guven = float(box.conf[0])
        gecerli, _ = kc.kutu_gecerli_mi(
            box, genislik, yukseklik, sinif_id in kati_idleri
        )
        if guven < esik or not gecerli:
            continue
        x1, y1, x2, y2 = map(int, box.xyxy[0].tolist())
        cv2.rectangle(gosterim, (x1, y1), (x2, y2), (0, 255, 0), 2)
        sinif_adi = adlar.get(sinif_id, "Engelli araci")
        cv2.putText(
            gosterim, f"{sinif_adi} %{guven*100:.0f}", (x1, max(y1 - 10, 20)),
            cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 0), 2,
        )
        guvenler.append(guven)
    return gosterim, guvenler


class SoforUygulamasi:
    def __init__(self, root: ctk.CTk) -> None:
        self.root = root
        self.root.title("Şoför Rampa Onayı — Samsun Ulaşım")
        self.root.configure(fg_color=RENK["bg"])
        ayarlar = _ayar_verisi()
        self.yazi_olcegi = ayarlar.get("YaziOlcegi", "%100")
        if self.yazi_olcegi not in YAZI_OLCEKLERI:
            self.yazi_olcegi = "%100"
        self.pencere_boyutu = ayarlar.get("PencereBoyutu", "Ekrana sığdır")
        if self.pencere_boyutu not in PENCERE_BOYUTLARI:
            self.pencere_boyutu = "Ekrana sığdır"
        gorunum_olcegi_uygula(self.root, YAZI_OLCEKLERI[self.yazi_olcegi])
        if "--pencere" in sys.argv:
            genislik, yukseklik = pencere_boyutu_hesapla(
                ayarlar.get("PencereBoyutu", "Yan yana (ekranın yarısı)"),
                root.winfo_screenwidth(), root.winfo_screenheight()
            )
            self.root.geometry(f"{genislik}x{yukseklik}")
        else:
            self.root.attributes("-fullscreen", True)
        self.root.protocol("WM_DELETE_WINDOW", self.kapat)

        self._istek_no = 0
        self.kuyruk: queue.Queue[tuple[str, Any]] = queue.Queue()
        self.kamera_kuyrugu: queue.Queue[Image.Image | None] = queue.Queue()
        self.durdur = threading.Event()
        self.kamera_durdur = threading.Event()
        self.kamera_thread: threading.Thread | None = None
        self.video_durdur: threading.Event | None = None
        self.video_dosyasi: str | None = VIDEO_DOSYASI  # otomatik oynatılmaz
        self.video_thread: threading.Thread | None = None
        self.video_ses = VideoSes()  # OpenCV görüntü, VLC ses akışı
        self.video_sesi_acik = True  # yalnızca video akışını susturur
        self.oynatiliyor = False
        self.kamera_hata_gosterildi = False
        self._kamera_imaj: ctk.CTkImage | None = None
        # Tek bir CTkImage yeniden kullanılır: her karede yeni CTkImage üretmek
        # CTkLabel.configure() içinde ölmüş pyimage ismine dokunmasına yol açar.
        self._onizleme_imaj: ctk.CTkImage | None = None
        self.ardisik_dogrulama = 0
        self.son_tespit_gonderme = 0.0
        self.ses_acik = ses_acik_yukle()
        self._ses_bildirim_kimligi: str | None = None

        self.otobusler: list[dict[str, Any]] = []
        self.duraklar: dict[str, int] = {}
        self._durak_kayit_sirasi = 0
        self._durak_kaydediliyor = False
        self._sunum_esitle_kilidi = threading.Lock()
        self.secenekler: dict[str, int] = {}
        self.secili_id = int(os.getenv("SUNUM_OTOBUS_ID") or ayar_yukle())
        self.aktif_log: dict[str, Any] | None = None
        self.sayac = 0
        self.sayac_kimliği: str | None = None
        self.islem_devamda = False
        self.durum = "bos"
        self.hero_baslik = "Rampa talebi bekleniyor"
        self.hero_alt = (
            "Yeni bir engelli yolcu tespiti geldiğinde bu ekran otomatik öne çıkar."
        )

        self._arayuzu_kur()
        self._bos_duruma_don()

        self.root.after(120, self._kuyrugu_isle)
        self.root.after(0, self._saati_guncelle)
        self.root.after(150, self._baslangic)
        self.root.after(10000, self._yenile)
        threading.Thread(target=self._sse_dinle, daemon=True).start()
        threading.Thread(target=self._duraklari_izle, daemon=True).start()
        if not self.video_dosyasi:
            # Kamera canlı önizlemesi eskisi gibi açılır; video kullanıcı Başlat
            # diyene kadar hiç okunmaz (uygulama açılışında otomatik oynamaz).
            self._kamerayi_baslat()

    # ------------------------------------------------------------------
    # Arayüz kurulumu
    # ------------------------------------------------------------------
    def _arayuzu_kur(self) -> None:
        # Doğrudan sınıfı oluşturan test/render script'leri de açık temayı kullanır.
        ctk.set_appearance_mode("light")
        self.root.configure(fg_color=RENK["bg"])
        self.root.grid_rowconfigure(0, weight=0)
        self.root.grid_rowconfigure(1, weight=1)
        self.root.grid_columnconfigure(0, weight=1)

        self._ust_cubugu_kur()
        self._calisma_alani_kur()

        self.root.bind("<F11>", self._tam_ekran_degistir)
        self.root.bind("<Control-q>", lambda _: self.kapat())
        self.root.bind("<Return>", self._kisa_yol_onay)
        self.root.bind("<Escape>", self._kisa_yol_red)

    def _ust_cubugu_kur(self) -> None:
        ust = ctk.CTkFrame(
            self.root, fg_color=RENK["panel"], corner_radius=0, height=76
        )
        ust.grid(row=0, column=0, sticky="ew")
        ust.grid_propagate(False)
        ust.grid_columnconfigure(0, weight=1)

        marka = ctk.CTkFrame(ust, fg_color="transparent")
        self.marka_alani = marka
        marka.grid(row=0, column=0, sticky="w", padx=28, pady=16)
        monogram = ctk.CTkFrame(
            marka, width=42, height=42, corner_radius=8, fg_color=RENK["primary"]
        )
        monogram.grid(row=0, column=0, rowspan=2, padx=(0, 14))
        monogram.grid_propagate(False)
        ctk.CTkLabel(
            monogram, text="SU", font=YAZI["monogram"], text_color="#ffffff"
        ).place(relx=0.5, rely=0.5, anchor="center")
        ctk.CTkLabel(
            marka, text="Samsun Ulaşım", font=YAZI["marka"],
            text_color=RENK["text"], anchor="w",
        ).grid(row=0, column=1, sticky="w")
        ctk.CTkLabel(
            marka, text="Engelli Yolcu Destek Sistemi · Şoför Onayı",
            font=YAZI["marka_alt"], text_color=RENK["muted"], anchor="w",
        ).grid(row=1, column=1, sticky="w")

        sag = ctk.CTkFrame(ust, fg_color="transparent")
        sag.grid(row=0, column=1, sticky="e", padx=28)
        self.ayar_dugmesi = ctk.CTkButton(
            sag, text="Ayarlar", width=90, height=34, corner_radius=8,
            font=YAZI["kucuk"], fg_color=RENK["panel2"],
            hover_color=RENK["border"], text_color=RENK["text"],
            command=self._ayarlar_ac,
        )
        self.ayar_dugmesi.pack(side="right", padx=(10, 0))
        self.saat_etiketi = ctk.CTkLabel(
            sag, text="--:--:--", font=YAZI["saat"], text_color=RENK["text"]
        )
        self.saat_etiketi.pack(side="right")
        # Site başlığındaki ses düğmesinin karşılığı: durum metinle de okunur.
        self.ses_dugmesi = ctk.CTkButton(
            sag, text="", width=126, height=34, corner_radius=8,
            font=YAZI["kucuk"], command=self._ses_degistir,
        )
        self.ses_dugmesi.pack(side="right", padx=(0, 20))
        self._ses_dugmesini_guncelle()
        self.baglanti_etiketi = ctk.CTkLabel(
            sag, text="Bağlanıyor", font=YAZI["govde"],
            text_color=RENK["amber"], fg_color=RENK["amber_light"],
            corner_radius=8, height=30,
        )
        self.baglanti_etiketi.pack(side="right", padx=(0, 20))

        ctk.CTkFrame(
            self.root, fg_color=RENK["border"], corner_radius=0, height=1
        ).grid(row=0, column=0, sticky="sew")

    def _calisma_alani_kur(self) -> None:
        govde = ctk.CTkScrollableFrame(self.root, fg_color=RENK["bg"])
        govde.grid(row=1, column=0, sticky="nsew", padx=28, pady=22)
        self.govde = govde
        self._dar_duzen = None

        ana = ctk.CTkFrame(
            govde, fg_color=RENK["panel"], corner_radius=12,
            border_width=1, border_color=RENK["border"],
        )
        self.ana_panel = ana
        ana.grid_columnconfigure(0, weight=1)

        yan = ctk.CTkFrame(
            govde, fg_color=RENK["panel"], corner_radius=12,
            border_width=1, border_color=RENK["border"],
        )
        self.yan_panel = yan
        yan.grid_columnconfigure(0, weight=1)

        self._ana_panel_kur(ana)
        self._yan_panel_kur(yan)
        self.root.bind("<Configure>", self._pencere_yeniden_boyutlandi, add="+")
        self._pencere_yeniden_boyutlandi()

    def _pencere_yeniden_boyutlandi(self, event=None) -> None:
        if event is not None and event.widget is not self.root:
            return
        dar = self.root.winfo_width() < 1050
        if self.root.winfo_width() < 650:
            self.marka_alani.grid_remove()
            self.saat_etiketi.pack_forget()
            self.baglanti_etiketi.pack_forget()
        elif not self.marka_alani.winfo_manager():
            self.marka_alani.grid()
            self.saat_etiketi.pack(side="right")
            self.baglanti_etiketi.pack(side="right", padx=(0, 20))
        if dar == self._dar_duzen:
            return
        self._dar_duzen = dar
        self.govde.grid_columnconfigure(0, weight=1, minsize=0)
        self.govde.grid_columnconfigure(1, weight=0 if dar else 1, minsize=0)
        if dar:
            self.ana_panel.grid(row=0, column=0, sticky="ew", padx=0, pady=(0, 14))
            self.yan_panel.grid(row=1, column=0, sticky="ew", padx=0)
        else:
            self.ana_panel.grid(row=0, column=0, sticky="nsew", padx=(0, 14), pady=0)
            self.yan_panel.grid(row=0, column=1, sticky="nsew", padx=(14, 0))

    def _ayarlar_ac(self) -> None:
        if getattr(self, "_ayar_penceresi", None) is not None and self._ayar_penceresi.winfo_exists():
            self._ayar_penceresi.lift()
            return
        pencere = ctk.CTkToplevel(self.root)
        self._ayar_penceresi = pencere
        pencere.title("Görünüm ayarları")
        pencere.geometry("500x420")
        pencere.transient(self.root)
        pencere.configure(fg_color=RENK["bg"])
        ctk.CTkLabel(pencere, text="Görünüm ayarları", font=YAZI["bolum"],
                     text_color=RENK["text"]).pack(anchor="w", padx=24, pady=(20, 8))
        ctk.CTkLabel(pencere, text="Pencere boyutu", font=YAZI["govde"],
                     text_color=RENK["text"]).pack(anchor="w", padx=24)
        boyut = ctk.CTkComboBox(pencere, values=list(PENCERE_BOYUTLARI), state="readonly", width=300)
        boyut.set(self.pencere_boyutu)
        boyut.pack(anchor="w", padx=24, pady=(4, 12))
        ctk.CTkLabel(pencere, text="Yazı ve arayüz boyutu", font=YAZI["govde"],
                     text_color=RENK["text"]).pack(anchor="w", padx=24)
        olcek = ctk.CTkComboBox(pencere, values=list(YAZI_OLCEKLERI), state="readonly", width=300)
        olcek.set(self.yazi_olcegi)
        olcek.pack(anchor="w", padx=24, pady=(4, 8))
        ctk.CTkLabel(pencere, text="Pencere boyutu değişir; Windows ekran çözünürlüğü değişmez.",
                     font=YAZI["kucuk"], text_color=RENK["muted"], wraplength=360).pack(padx=24)

        def uygula():
            self.pencere_boyutu = boyut.get()
            self.yazi_olcegi = olcek.get()
            self.root.attributes("-fullscreen", False)
            gorunum_olcegi_uygula(self.root, YAZI_OLCEKLERI[self.yazi_olcegi])
            en, yukseklik = pencere_boyutu_hesapla(
                self.pencere_boyutu, self.root.winfo_screenwidth(), self.root.winfo_screenheight()
            )
            self.root.geometry(f"{en}x{yukseklik}+0+0")
            gorunum_ayari_kaydet(self.pencere_boyutu, self.yazi_olcegi)
            pencere.destroy()

        ctk.CTkButton(pencere, text="Uygula", command=uygula,
                      fg_color=RENK["primary"], hover_color=RENK["primary_hover"]).pack(pady=14)

    def _ana_panel_kur(self, ana: ctk.CTkFrame) -> None:
        ana.grid_rowconfigure(2, weight=1)

        baslik = ctk.CTkFrame(ana, fg_color="transparent")
        baslik.grid(row=0, column=0, sticky="ew", padx=26, pady=(24, 14))
        ctk.CTkLabel(
            baslik, text="Rampa onayı", font=YAZI["bolum"],
            text_color=RENK["text"], anchor="w",
        ).pack(side="left")
        self.talep_rozeti = ctk.CTkLabel(
            baslik, text="Talep yok", font=YAZI["govde"],
            text_color=RENK["muted"], fg_color=RENK["panel2"],
            corner_radius=8, height=28,
        )
        self.talep_rozeti.pack(side="right")

        arac_satiri = ctk.CTkFrame(ana, fg_color="transparent")
        arac_satiri.grid(row=1, column=0, sticky="ew", padx=26, pady=(0, 16))
        arac_satiri_icerik = ctk.CTkFrame(arac_satiri, fg_color="transparent")
        arac_satiri_icerik.pack(anchor="w")
        ctk.CTkLabel(
            arac_satiri_icerik, text="Aracım", font=YAZI["govde"],
            text_color=RENK["muted"], anchor="w",
        ).pack(side="left", padx=(0, 14))
        self.arac_combo = ctk.CTkComboBox(
            arac_satiri_icerik, values=[], state="readonly", font=YAZI["govde"],
            width=300, height=38, corner_radius=8,
            fg_color=RENK["panel"], border_color=RENK["border_hover"],
            button_color=RENK["primary"], button_hover_color=RENK["primary_hover"],
            dropdown_fg_color=RENK["panel"],
            dropdown_hover_color=RENK["primary_light"],
            dropdown_text_color=RENK["text"],
            text_color=RENK["text"],
            command=lambda _: self._secim_degisti(),
        )
        self.arac_combo.pack(side="left")
        durak_satiri = ctk.CTkFrame(arac_satiri, fg_color="transparent")
        durak_satiri.pack(anchor="w", pady=(8, 0))
        ctk.CTkLabel(
            durak_satiri, text="Durak", font=YAZI["govde"],
            text_color=RENK["muted"],
        ).pack(side="left", padx=(0, 14))
        self.durak_combo = ctk.CTkComboBox(
            durak_satiri, values=["Duraklar yükleniyor"], state="disabled",
            font=YAZI["govde"], width=300, height=38,
            fg_color=RENK["panel"], border_color=RENK["border_hover"],
            button_color=RENK["primary"], button_hover_color=RENK["primary_hover"],
            dropdown_fg_color=RENK["panel"], dropdown_hover_color=RENK["primary_light"],
            dropdown_text_color=RENK["text"], text_color=RENK["text"],
            command=self._durak_secildi,
        )
        self.durak_combo.set("Duraklar yükleniyor")
        self.durak_combo.pack(side="left")

        self.hero_kutu = ctk.CTkFrame(
            ana, fg_color=RENK["panel2"], corner_radius=12,
            border_width=1, border_color=RENK["border"], height=180,
        )
        self.hero_kutu.grid(row=2, column=0, sticky="nsew", padx=26, pady=(0, 18))
        self.hero_kutu.grid_columnconfigure(1, weight=1)
        self.hero_kutu.grid_propagate(False)

        self.hero_simge_kutu = ctk.CTkFrame(
            self.hero_kutu, width=72, height=72, corner_radius=10,
            fg_color=RENK["primary_light"],
        )
        self.hero_simge_kutu.grid(row=0, column=0, padx=(24, 18), pady=52)
        self.hero_simge_kutu.grid_propagate(False)
        self.hero_simge = ctk.CTkLabel(
            self.hero_simge_kutu, text=SIMGELER["bos"], font=YAZI["simge"],
            text_color=RENK["primary"],
        )
        self.hero_simge.place(relx=0.5, rely=0.5, anchor="center")

        metinler = ctk.CTkFrame(self.hero_kutu, fg_color="transparent")
        metinler.grid(row=0, column=1, sticky="w", pady=36)
        self.hero_baslik_etiketi = ctk.CTkLabel(
            metinler, text=self.hero_baslik, font=YAZI["durum"],
            text_color=RENK["text"], anchor="w", wraplength=520,
        )
        self.hero_baslik_etiketi.pack(anchor="w")
        self.hero_alt_etiketi = ctk.CTkLabel(
            metinler, text=self.hero_alt, font=YAZI["aciklama"],
            text_color=RENK["muted"], anchor="w", wraplength=520,
        )
        self.hero_alt_etiketi.pack(anchor="w", pady=(8, 0))
        self.sayac_buyuk = ctk.CTkLabel(
            self.hero_kutu, text="", font=YAZI["sayac"],
            text_color=RENK["primary"], anchor="e",
        )
        self.sayac_buyuk.grid(row=0, column=2, padx=(8, 26), pady=62)

        self.detay_etiketleri: dict[str, ctk.CTkLabel] = {}
        detaylar = ctk.CTkFrame(
            ana, fg_color=RENK["panel2"], corner_radius=10,
            border_width=1, border_color=RENK["border"],
        )
        detaylar.grid(row=3, column=0, sticky="ew", padx=26, pady=(0, 18))
        alanlar = (
            ("Durak", "Durak"),
            ("Plaka", "Plaka"),
            ("Guven", "Güven"),
            ("Saat", "Tespit saati"),
            ("Log", "Kayıt no"),
        )
        for i, (anahtar, baslik) in enumerate(alanlar):
            detaylar.grid_columnconfigure(i, weight=1)
            hucre = ctk.CTkFrame(detaylar, fg_color="transparent")
            hucre.grid(row=0, column=i, sticky="ew", padx=18, pady=16)
            ctk.CTkLabel(
                hucre, text=baslik, font=YAZI["etiket"],
                text_color=RENK["muted"], anchor="w",
            ).pack(anchor="w")
            etiket = ctk.CTkLabel(
                hucre, text="—", font=YAZI["deger"],
                text_color=RENK["text"], anchor="w", wraplength=160,
            )
            etiket.pack(anchor="w", pady=(6, 0), fill="x")
            self.detay_etiketleri[anahtar] = etiket

        sure = ctk.CTkFrame(ana, fg_color="transparent")
        sure.grid(row=4, column=0, sticky="ew", padx=26, pady=(0, 8))
        ctk.CTkLabel(
            sure, text="Bekleme süresi", font=YAZI["govde"],
            text_color=RENK["muted"], anchor="w",
        ).pack(side="left")
        self.sayac_etiketi = ctk.CTkLabel(
            sure, text="", font=YAZI["govde"],
            text_color=RENK["primary"], anchor="e",
        )
        self.sayac_etiketi.pack(side="right")
        self.sure_cubugu = ctk.CTkProgressBar(
            ana, height=10, corner_radius=5, fg_color=RENK["border"],
            progress_color=RENK["primary"], border_width=0,
        )
        self.sure_cubugu.grid(row=5, column=0, sticky="ew", padx=26, pady=(0, 18))
        self.sure_cubugu.set(0)

        dugmeler = ctk.CTkFrame(ana, fg_color="transparent")
        dugmeler.grid(row=6, column=0, sticky="ew", padx=26, pady=(0, 12))
        dugmeler.grid_columnconfigure((0, 1), weight=1)
        self.btn_hayir = ctk.CTkButton(
            dugmeler, text="Hayır · Rampayı açma", height=60,
            font=YAZI["buton"], corner_radius=10, border_width=1,
            fg_color=RENK["panel"], hover_color=RENK["red_light"],
            border_color=RENK["red_border"], text_color=RENK["red"],
            text_color_disabled=RENK["faint"], state="disabled",
            command=lambda: self.onay_gonder(False),
        )
        self.btn_hayir.grid(row=0, column=0, sticky="ew", padx=(0, 8))
        self.btn_evet = ctk.CTkButton(
            dugmeler, text="Evet · Rampayı aç", height=60,
            font=YAZI["buton"], corner_radius=10,
            fg_color=RENK["green"], hover_color="#047857",
            text_color="#ffffff", text_color_disabled="#cbd5e1",
            state="disabled", command=lambda: self.onay_gonder(True),
        )
        self.btn_evet.grid(row=0, column=1, sticky="ew", padx=(8, 0))

        ctk.CTkLabel(
            ana,
            text="Enter onaylar · Esc reddeder · F11 tam ekranı açar/kapatır · Ctrl+Q çıkar",
            font=YAZI["kucuk"], text_color=RENK["faint"], anchor="w",
        ).grid(row=7, column=0, sticky="w", padx=26, pady=(0, 20))

    def _yan_panel_kur(self, yan: ctk.CTkFrame) -> None:
        ctk.CTkLabel(
            yan, text="Sistem", font=YAZI["bolum"],
            text_color=RENK["text"], anchor="w",
        ).pack(anchor="w", padx=24, pady=(24, 14))

        self.bag_durum = self._satir_kur(yan, "API bağlantısı", "Bağlanıyor")
        self.arac_durum = self._satir_kur(yan, "Araç", "—")
        self.son_guncelleme = self._satir_kur(yan, "Son tespit", "—")
        self.kamera_durum = self._satir_kur(
            yan, "Kamera",
            "Hazır (Başlat'a basın)" if self.video_dosyasi else "Başlatılıyor",
        )

        self._ayirici_kur(yan)

        ctk.CTkLabel(
            yan, text="Video önizlemesi", font=YAZI["bolum"],
            text_color=RENK["text"], anchor="w",
        ).pack(anchor="w", padx=24, pady=(18, 10))
        self.kamera_etiketi = ctk.CTkLabel(
            yan,
            text=(
                "Video hazır — Başlat'a basın" if self.video_dosyasi
                else "Video seçilmedi — Video seç ile dosya seçin"
            ),
            font=YAZI["kucuk"], text_color=RENK["muted"],
            fg_color=RENK["panel2"], border_width=1,
            border_color=RENK["border"], corner_radius=8,
            width=320, height=180,
        )
        self.kamera_etiketi.pack(padx=24)

        dugmeler = ctk.CTkFrame(yan, fg_color="transparent")
        dugmeler.pack(anchor="w", padx=24, pady=(10, 0))
        self.btn_video_sec = ctk.CTkButton(
            dugmeler, text="Video seç", width=112, height=32,
            font=YAZI["kucuk"], corner_radius=8,
            fg_color=RENK["primary"], hover_color=RENK["primary_hover"],
            text_color="#ffffff", command=self._video_sec,
        )
        self.btn_video_sec.grid(row=0, column=0, sticky="w")
        self.btn_video = ctk.CTkButton(
            dugmeler, text="Başlat", width=112, height=32,
            font=YAZI["kucuk"], corner_radius=8,
            fg_color=RENK["green"], hover_color="#047857",
            text_color="#ffffff", command=self._video_ac_kapat,
        )
        self.btn_video.grid(row=0, column=1, sticky="w", padx=(8, 0))
        self.btn_video_ses = ctk.CTkButton(
            dugmeler, text="Sesi kıs", width=112, height=32,
            font=YAZI["kucuk"], corner_radius=8,
            fg_color="transparent", hover_color=RENK["panel2"],
            border_width=1, border_color=RENK["border"],
            text_color=RENK["body"], command=self._video_ses_degistir,
        )
        self.btn_video_ses.grid(row=1, column=0, sticky="w", pady=(8, 0))
        self.btn_kameraya_don = ctk.CTkButton(
            dugmeler, text="Kameraya dön", width=140, height=32,
            font=YAZI["kucuk"], corner_radius=8,
            fg_color="transparent", hover_color=RENK["panel2"],
            border_width=1, border_color=RENK["border"],
            text_color=RENK["body"], command=self._kameraya_don,
        )
        self.btn_kameraya_don.grid(row=1, column=1, sticky="w", padx=(8, 0), pady=(8, 0))
        self._video_ses_dugmesini_guncelle()
        self.video_bilgi = ctk.CTkLabel(
            yan, text=self._video_bilgi_metni(),
            font=YAZI["etiket"], text_color=RENK["faint"],
            anchor="w", wraplength=300, justify="left",
        )
        self.video_bilgi.pack(anchor="w", padx=24, pady=(6, 0))
        ctk.CTkLabel(
            yan,
            text=(
                "Seçilen video YOLO ile işlenir; doğrulanmış engelli araç yeşil kutuyla "
                "çizilir. 5 ardışık karede doğrulama olursa şoför onay talebi oluşur; "
                "Evet ile rampa açılır. Uygulama açılınca video otomatik başlamaz; "
                "videos\\ klasörüne koyduğunuz dosyayı Video seç ile alabilirsiniz. "
                "Video sesi Başlat ile birlikte çalar; Sesi kıs yalnızca videoyu "
                "susturur, Kameraya dön canlı önizlemeye geçer."
            ),
            font=YAZI["etiket"], text_color=RENK["faint"],
            anchor="w", wraplength=300, justify="left",
        ).pack(anchor="w", padx=24, pady=(8, 0))

        self._ayirici_kur(yan)

        ctk.CTkLabel(
            yan, text="Kısayollar", font=YAZI["bolum"],
            text_color=RENK["text"], anchor="w",
        ).pack(anchor="w", padx=24, pady=(18, 10))
        for satir in (
            "Enter   Rampayı onayla",
            "Esc     Talebi reddet",
            "F11     Tam ekranı aç / kapat",
            "Ctrl+Q  Uygulamadan çık",
        ):
            ctk.CTkLabel(
                yan, text=satir, font=YAZI["govde"],
                text_color=RENK["body"], anchor="w",
            ).pack(anchor="w", padx=24, pady=2)

        not_kutu = ctk.CTkFrame(
            yan, fg_color=RENK["primary_light"], corner_radius=8,
            border_width=1, border_color="#bae6fd",
        )
        not_kutu.pack(fill="x", padx=24, pady=(22, 24))
        ctk.CTkLabel(
            not_kutu,
            text=(
                "Rampa açılması simülasyondur. Gerçek donanım kontrol edilmez; "
                "her onay veritabanına kaydedilir."
            ),
            font=YAZI["kucuk"], text_color="#075985",
            justify="left", anchor="w", wraplength=280,
        ).pack(anchor="w", padx=14, pady=14)

    @staticmethod
    def _ayirici_kur(parent: ctk.CTkFrame) -> None:
        ctk.CTkFrame(
            parent, fg_color=RENK["border"], corner_radius=0, height=1
        ).pack(fill="x", padx=24, pady=18)

    @staticmethod
    def _satir_kur(parent: ctk.CTkFrame, baslik: str, deger: str) -> ctk.CTkLabel:
        satir = ctk.CTkFrame(parent, fg_color="transparent", height=30)
        satir.pack(fill="x", padx=24, pady=2)
        satir.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(
            satir, text=baslik, font=YAZI["govde"],
            text_color=RENK["muted"], anchor="w",
        ).grid(row=0, column=0, sticky="w")
        etiket = ctk.CTkLabel(
            satir, text=deger, font=YAZI["govde"],
            text_color=RENK["text"], anchor="e",
        )
        etiket.grid(row=0, column=1, sticky="e")
        return etiket

    # ------------------------------------------------------------------
    # Durum yönetimi
    # ------------------------------------------------------------------
    def _durumu_ayarla(self, durum: str, baslik: str, alt: str) -> None:
        self.durum = durum if durum in DURUM_RENK else "bos"
        zemin, vurgu, baslik_renk, alt_renk, simge_zemin = DURUM_RENK[self.durum]
        self.hero_baslik, self.hero_alt = baslik, alt

        self.hero_kutu.configure(fg_color=zemin, border_color=vurgu)
        self.hero_simge_kutu.configure(fg_color=simge_zemin)
        self.hero_simge.configure(text=SIMGELER[self.durum], text_color=vurgu)
        self.hero_baslik_etiketi.configure(text=baslik, text_color=baslik_renk)
        self.hero_alt_etiketi.configure(text=alt, text_color=alt_renk)
        self.sayac_buyuk.configure(text_color=vurgu)
        self.sure_cubugu.configure(progress_color=vurgu)
        self.talep_rozeti.configure(
            text="Talep var" if durum in ("bekliyor", "gonderiliyor") else "Talep yok",
            text_color=vurgu if durum != "bos" else RENK["muted"],
            fg_color=simge_zemin,
        )

    def _saati_guncelle(self) -> None:
        self.saat_etiketi.configure(text=datetime.now().strftime("%H:%M:%S"))
        self.root.after(1000, self._saati_guncelle)

    def _tam_ekran_degistir(self, _: Any) -> None:
        simdi = bool(self.root.attributes("-fullscreen"))
        self.root.attributes("-fullscreen", not simdi)

    def _kisa_yol_onay(self, _: Any) -> None:
        if str(self.btn_evet.cget("state")) == "normal":
            self.onay_gonder(True)

    def _kisa_yol_red(self, _: Any) -> None:
        if str(self.btn_hayir.cget("state")) == "normal":
            self.onay_gonder(False)

    # ------------------------------------------------------------------
    # Kamera / video önizlemesi
    # ------------------------------------------------------------------
    def _video_bilgi_metni(self) -> str:
        if not self.video_dosyasi:
            return "Video: seçilmedi — varsayılan klasör: videos\\"
        return "Video: " + kisa_yol_adi(self.video_dosyasi)

    def _onizleme_metni(self, metin: str, renk: str | None = None) -> None:
        """Önizleme yazısını günceller; text ve image aynı çağrıda verilmez.

        Eski TclError, her karede yeni CTkImage üretildiği için eski pyimage
        adına dokunulmasından geliyordu. Tek CTkImage yeniden kullanıldığı
        için ayrı bir text configure çağrısı güvenlidir.
        """
        try:
            self.kamera_etiketi.configure(
                text=metin, text_color=renk or RENK["muted"],
            )
        except tk.TclError:
            logger.warning("Kamera etiketi güncellenemedi (eski Tk görseli)")

    def _video_sec(self) -> None:
        baslangic = PROJE_KOK / "videos"
        if not baslangic.is_dir():
            baslangic = Path.home() / "Downloads"
        dosya = filedialog.askopenfilename(
            title="Önizleme videosu seç",
            initialdir=str(baslangic),
            filetypes=[
                ("Video dosyaları", "*.mp4 *.avi *.mov *.mkv *.webm"),
                ("Tüm dosyalar", "*.*"),
            ],
        )
        if not dosya:
            return
        self._oynatmayi_durdur()
        self.video_dosyasi = dosya
        self.video_bilgi.configure(text=self._video_bilgi_metni(), text_color=RENK["faint"])
        self._onizleme_metni("Video hazır — Başlat'a basın")
        self.kamera_durum.configure(text="Hazır", text_color=RENK["amber"])

    def _video_ac_kapat(self) -> None:
        if self.oynatiliyor:
            self._oynatmayi_durdur("Durduruldu")
            return
        self._video_baslat()

    def _video_ses_degistir(self) -> None:
        """Yalnızca video akışını susturur; uyarı bipi ve konuşma etkilenmez."""
        self.video_sesi_acik = not self.video_sesi_acik
        if self.oynatiliyor:
            self.video_ses.ses_seviyesi_ayarla(self._video_ses_seviyesi())
        self._video_ses_dugmesini_guncelle()

    def _video_ses_seviyesi(self) -> int:
        """Global ses ve video sesi tercihini tek bir VLC seviyesine çevirir."""
        return 100 if (self.ses_acik and self.video_sesi_acik) else 0

    def _video_ses_dugmesini_guncelle(self) -> None:
        if self.video_sesi_acik:
            metin, zemin, yazi, hover = (
                "Sesi kıs", "transparent", RENK["body"], RENK["panel2"]
            )
        else:
            metin, zemin, yazi, hover = (
                "Sesi aç", RENK["panel2"], RENK["muted"], RENK["border"]
            )
        self.btn_video_ses.configure(
            text=metin, fg_color=zemin, hover_color=hover, text_color=yazi,
        )

    def _kamerayi_baslat(self) -> None:
        """Canlı kamera önizlemesini yeni bir oturumla başlatır."""
        if self.kamera_thread is not None and self.kamera_thread.is_alive():
            self.kamera_durdur.set()
            self.kamera_thread.join(timeout=1.0)
        self.kamera_durdur = threading.Event()
        while True:
            try:
                self.kamera_kuyrugu.get_nowait()
            except queue.Empty:
                break
        self.kamera_thread = threading.Thread(
            target=self._kamera_oku, args=(self.kamera_durdur,), daemon=True,
        )
        self.kamera_thread.start()

    def _kameraya_don(self) -> None:
        """Video oynatımını durdurup canlı kamera önizlemesine döner."""
        if self.oynatiliyor:
            self._oynatmayi_durdur()
        self.oynatiliyor = False
        self.ardisik_dogrulama = 0
        self._onizleme_imaj = None
        try:
            self.kamera_etiketi.configure(image=None)
        except tk.TclError:
            logger.warning("Kamera görseli temizlenemedi (eski Tk görseli)")
        self.kamera_durum.configure(text="Kamera açılıyor", text_color=RENK["amber"])
        self._onizleme_metni("Kamera açılıyor")
        self._kamerayi_baslat()

    def _oynatmayi_durdur(self, durum: str | None = None) -> None:
        if self.video_durdur is not None:
            self.video_durdur.set()
        self.video_durdur = None
        self.video_thread = None
        self.video_ses.durdur()
        self.oynatiliyor = False
        self.ardisik_dogrulama = 0
        # Kuyrukta kalmış kareler "Canlı" durumunu geri getirmesin.
        while True:
            try:
                self.kamera_kuyrugu.get_nowait()
            except queue.Empty:
                break
        self.btn_video.configure(
            text="Başlat", fg_color=RENK["green"], hover_color="#047857"
        )
        if durum:
            self.kamera_durum.configure(text=durum, text_color=RENK["amber"])
            self._onizleme_metni("Video durduruldu", RENK["muted"])

    def _video_tespit_gonder(self, guven: float) -> None:
        """Doğrulanmış video tespitini API'ye bildirir; onay akışı SSE'den döner."""
        try:
            secim = requests.get(API_URL + "/api/secili-durak", timeout=5)
            secim.raise_for_status()
            durak_id = secim.json().get("DurakID")
            if not durak_id:
                logger.warning("Video tespiti gönderilmedi: önce durak seçin")
                self.kuyruk.put(("durak_hatasi", "Önce durak seçin"))
                return
            cevap = requests.post(
                API_URL + "/api/tespit",
                json={
                    "DurakID": int(durak_id),
                    "OtobusID": int(self.secili_id),
                    "Kaynak": 4,
                    "YoloGuvenSkoru": round(float(guven), 2),
                },
                timeout=5,
            )
            if cevap.status_code == 201:
                log_id = cevap.json().get("LogID", "?")
                self.son_tespit_gonderme = time.monotonic()
                logger.info("Video tespiti gönderildi: LogID=%s güven=%%%.1f", log_id, guven * 100)
            else:
                logger.warning(
                    "Video tespiti reddedildi: HTTP %s %s", cevap.status_code, cevap.text[:200]
                )
        except Exception:
            logger.exception("Video tespiti API'ye gönderilemedi")
            self.kuyruk.put(("durak_hatasi", "Tespit gönderilemedi; bağlantıyı kontrol edin"))

    def _video_baslat(self) -> None:
        if self.oynatiliyor:
            return
        if self._durak_kaydediliyor or self.durak_combo.get() not in self.duraklar:
            self.video_bilgi.configure(text="Önce durak seçin", text_color=RENK["red"])
            return
        dosya = self.video_dosyasi
        if not dosya or not Path(dosya).is_file():
            self.video_bilgi.configure(
                text="Önce Video seç ile bir dosya seçin", text_color=RENK["red"]
            )
            return
        self.kamera_durdur.set()  # varsa canlı kamera önizlemesini kapat
        while True:
            try:
                self.kamera_kuyrugu.get_nowait()
            except queue.Empty:
                break
        self.video_durdur = threading.Event()
        self.oynatiliyor = True
        self.btn_video.configure(
            text="Durdur", fg_color=RENK["red"], hover_color="#b91c1c"
        )
        self.kamera_durum.configure(text="Oynatılıyor", text_color=RENK["green"])
        self.video_bilgi.configure(text=self._video_bilgi_metni(), text_color=RENK["faint"])
        self.video_thread = threading.Thread(
            target=self._video_oku, args=(dosya, self.video_durdur), daemon=True,
        )
        self.video_thread.start()
        self._onizleme_metni("")  # eski "Video hazır — Başlat'a basın" yazısı kalkar
        if self.ses_acik:
            self.video_ses.ses_seviyesi_ayarla(self._video_ses_seviyesi())
            self.video_ses.baslat(dosya)  # VLC sesi, görüntü OpenCV'de kalır

    def _kamera_oku(self, durdur: threading.Event | None = None) -> None:
        durdur = durdur or self.kamera_durdur
        if cv2 is None:
            self.kamera_kuyrugu.put(None)
            return
        kamera = None
        try:
            kamera = cv2.VideoCapture(0, cv2.CAP_DSHOW)
            if not kamera.isOpened():
                kamera = cv2.VideoCapture(0)
            if not kamera.isOpened():
                self.kamera_kuyrugu.put(None)
                return
            kamera.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
            kamera.set(cv2.CAP_PROP_FRAME_HEIGHT, 360)
            while not durdur.is_set():
                ok, kare = kamera.read()
                if not ok:
                    break
                rgb = cv2.cvtColor(kare, cv2.COLOR_BGR2RGB)
                goruntu = Image.fromarray(rgb).resize((320, 180))
                self.kamera_kuyrugu.put(goruntu)
        except Exception:
            logger.exception("Kamera önizlemesi okunamadı")
            self.kamera_kuyrugu.put(None)
        finally:
            if kamera is not None:
                kamera.release()

    def _video_oku(
        self, dosya_yolu: str, durdur: threading.Event | None = None
    ) -> None:
        """Test videosunu YOLO ile işleyip işaretli kareleri önizlemeye gönderir.

        Yalnızca görsel önizlemedir; API'ye yeni tespit gönderilmez ve onay
        akışı SSE üzerinden aynen devam eder. Video sonunda başa döner.
        `durdur` verilmezse eski davranış (kamera_durdur) kullanılır.
        """
        durdur = durdur or self.kamera_durdur
        yol = Path(dosya_yolu)
        if not yol.is_file():
            logger.error("Video önizleme dosyası bulunamadı: %s", yol)
            self.kamera_kuyrugu.put(None)
            return
        kamera = None
        try:
            from ultralytics import YOLO

            from yolo import kamera_istemci as kc

            if not Path(kc.MODEL_YOLU).is_file():
                logger.error("YOLO modeli bulunamadı: %s", kc.MODEL_YOLU)
                self.kamera_kuyrugu.put(None)
                return
            model = YOLO(kc.MODEL_YOLU)
            kabul_idleri = kc.kabul_edilen_sinifler(model.names)
            kati_idleri = kc.kati_geometri_sinifler(model.names)
            if not kabul_idleri:
                logger.error("Modelde tanınan engelli aracı sınıfı yok")
                self.kamera_kuyrugu.put(None)
                return
            kamera = cv2.VideoCapture(str(yol))
            if not kamera.isOpened():
                logger.error("Video açılamadı: %s", yol)
                self.kamera_kuyrugu.put(None)
                return
            fps = kamera.get(cv2.CAP_PROP_FPS) or 24.0
            kare_suresi = 1.0 / max(fps, 1.0)
            logger.info(
                "Video+YOLO önizleme başladı: %s (eşik %%%.0f)",
                yol.name, kc.MIN_GUVEN * 100,
            )
            bos_okuma = 0
            ardisik_kare = 0
            while not durdur.is_set():
                ok, kare = kamera.read()
                if not ok:
                    bos_okuma += 1
                    if bos_okuma > 3:
                        logger.warning("Video okunamadı, önizleme durduruldu: %s", yol)
                        break
                    kamera.set(cv2.CAP_PROP_POS_FRAMES, 0)
                    continue
                bos_okuma = 0
                sonuc = model(kare, conf=kc.MODEL_CONF, verbose=False)[0]
                isaretli, guvenler = video_kare_isaretle(
                    kare, sonuc.boxes, model.names,
                    kabul_idleri, kati_idleri, kc.MIN_GUVEN,
                )
                if guvenler:
                    ardisik_kare += 1
                    if (
                        ardisik_kare >= getattr(kc, "ARDISIK_KARE_ESIGI", 5)
                        and self.aktif_log is None
                        and time.monotonic() - self.son_tespit_gonderme >= 30
                    ):
                        self._video_tespit_gonder(max(guvenler))
                        ardisik_kare = 0
                else:
                    ardisik_kare = 0
                rgb = cv2.cvtColor(isaretli, cv2.COLOR_BGR2RGB)
                self.kamera_kuyrugu.put(Image.fromarray(rgb).resize((320, 180)))
                if durdur.wait(kare_suresi):
                    break
        except ImportError:
            logger.exception("YOLO video önizlemesi için paket kurulu değil")
            self.kamera_kuyrugu.put(None)
        except Exception:
            logger.exception("Video+YOLO önizlemesi okunamadı")
            self.kamera_kuyrugu.put(None)
        finally:
            if kamera is not None:
                kamera.release()

    def _kamera_guncelle(self) -> None:
        son: Image.Image | None = None
        kare_var = False
        while True:
            try:
                son = self.kamera_kuyrugu.get_nowait()
                kare_var = True
            except queue.Empty:
                break
        if not kare_var:
            # Kuyruk boş olması hata değildir: videoBaşlatılmadıysa zaten kare yok.
            return
        if son is None:
            if not self.kamera_hata_gosterildi:
                self.kamera_hata_gosterildi = True
                # Görsel varsa üzerine yazı yazma (CTkImage yaşam döngüsü);
                # durum satırı hatayı zaten gösterir.
                if self._onizleme_imaj is None:
                    self._onizleme_metni("Kamera görüntüsü alınamadı")
                self.kamera_durum.configure(text="Yok", text_color=RENK["red"])
            return
        self.kamera_hata_gosterildi = False
        if self._onizleme_imaj is None:
            self._onizleme_metni("")  # ilk kare gelince hazırlık yazısını sil
            self._onizleme_imaj = ctk.CTkImage(
                light_image=son, dark_image=son, size=(320, 180)
            )
            self.kamera_etiketi.configure(image=self._onizleme_imaj)
        else:
            # Aynı nesne güncellenir; CTkLabel.configure('text') çağrılmaz.
            self._onizleme_imaj.configure(light_image=son, dark_image=son)
        self._kamera_imaj = self._onizleme_imaj
        if self.oynatiliyor:
            self.kamera_durum.configure(text="Video · YOLO", text_color=RENK["green"])
        else:
            # Kare geliyorsa kamera gerçekten canlıdır; seçili video yalnızca
            # hazır bekliyor olabilir.
            self.kamera_durum.configure(text="Canlı", text_color=RENK["green"])


    # ------------------------------------------------------------------
    # Veri ve olay akışı (API sözleşmesi değişmedi)
    # ------------------------------------------------------------------
    def _baslangic(self) -> None:
        def getir():
            try:
                self.kuyruk.put(("filo", otobusleri_getir()))
            except requests.RequestException as exc:
                self.kuyruk.put(("filo", exc))
        threading.Thread(target=getir, daemon=True).start()

    def _yenile(self):
        if SUNUM_BASLANGIC_LOG_ID is not None:
            self._sunum_aracini_esitle()
        if not self.otobusler:
            self._baslangic()
        elif not self.islem_devamda:
            self._bekleyenleri_yukle()
        self.root.after(10000, self._yenile)

    def _filo_yuklendi(self, veri):
        try:
            if isinstance(veri, Exception):
                raise veri
            self.otobusler = veri
            self.secenekler = {
                self._arac_etiketi(o): int(o["OtobusID"]) for o in self.otobusler
            }
            self.arac_combo.configure(values=list(self.secenekler))
            hedef = next(
                (etiket for etiket, oid in self.secenekler.items() if oid == self.secili_id),
                None,
            )
            if hedef:
                self.arac_combo.set(hedef)
            elif self.secenekler:
                self.arac_combo.set(list(self.secenekler)[0])
            self._secim_degisti()
        except requests.RequestException as exc:
            self.baglanti_etiketi.configure(
                text="API yok", text_color=RENK["red"], fg_color=RENK["red_light"]
            )
            self._durumu_ayarla(
                "bos", "Bağlantı kurulamadı",
                f"Backend'e ulaşılamıyor: {exc}. Bağlantı geri geldiğinde yeniden deneyin.",
            )

    @staticmethod
    def _arac_etiketi(otobus: dict[str, Any]) -> str:
        hat = otobus.get("HatKodu")
        return f"{otobus.get('Plaka', '—')} [{hat}]" if hat else str(otobus.get("Plaka", "—"))

    def _secim_degisti(self) -> None:
        secili = self.arac_combo.get()
        if secili not in self.secenekler:
            return
        if self.secili_id != self.secenekler[secili]:
            if self.sayac_kimliği:
                self.root.after_cancel(self.sayac_kimliği)
                self.sayac_kimliği = None
            self._bos_duruma_don()
            self.islem_devamda = False
        self.secili_id = self.secenekler[secili]
        if SUNUM_BASLANGIC_LOG_ID is not None:
            self._sunum_aracini_esitle()
        if not os.getenv("SUNUM_OTOBUS_ID"):
            ayar_kaydet(self.secili_id)
        self.arac_durum.configure(text=secili, text_color=RENK["text"])
        if self.aktif_log is not None:
            self._bos_duruma_don()

        self._bekleyenleri_yukle()

    def _sunum_aracini_esitle(self) -> None:
        arac = self.secili_id

        def gonder():
            with self._sunum_esitle_kilidi:
                if arac != self.secili_id:
                    return
                try:
                    cevap = requests.put(API_URL + "/api/sunum-baglami/arac",
                                         json={"OtobusID": arac}, timeout=5)
                    cevap.raise_for_status()
                    self.kuyruk.put(("sunum_esitle_ok", arac))
                except requests.RequestException:
                    logger.warning("Sunum araç seçimi eşitlenemedi", exc_info=True)
                    self.kuyruk.put(("sunum_esitle_hatasi", arac))

        threading.Thread(target=gonder, daemon=True).start()

    def _bekleyenleri_yukle(self, yedek=None) -> None:
        arac = self.secili_id
        if not arac:
            return
        self._istek_no += 1
        no = self._istek_no

        def getir():
            try:
                kayitlar = son_tespitleri_getir(arac)
                self.kuyruk.put(("bekleyen", (no, arac, kayitlar)))
            except requests.RequestException:
                if yedek and yedek.get("DurakAdi"):
                    self.kuyruk.put(("bekleyen", (no, arac, [dict(yedek, OnayDurumu=0)])))
                logger.warning("Bekleyen talepler alınamadı", exc_info=True)

        threading.Thread(target=getir, daemon=True).start()

    def _sse_dinle(self) -> None:
        while not self.durdur.is_set():
            try:
                with requests.get(SSE_URL, stream=True, timeout=(5, 40)) as cevap:
                    if cevap.status_code != 200:
                        raise RuntimeError("HTTP " + str(cevap.status_code))
                    self.kuyruk.put(("baglanti", "CANLI"))
                    satirlar: list[str] = []
                    for satir in cevap.iter_lines(decode_unicode=True):
                        if self.durdur.is_set():
                            break
                        if satir is None or satir.startswith(":"):
                            continue
                        if satir == "":
                            if satirlar:
                                olay, veri = olay_ayristir(satirlar)
                                if olay:
                                    self.kuyruk.put((olay, veri))
                                satirlar = []
                        else:
                            satirlar.append(satir)
            except Exception:
                if not self.durdur.is_set():
                    self.kuyruk.put(("baglanti", "YENİDEN BAĞLANIYOR"))
                    time.sleep(3)

    def _kuyrugu_isle(self) -> None:
        while True:
            try:
                olay, veri = self.kuyruk.get_nowait()
            except queue.Empty:
                break
            if olay == "filo":
                self._filo_yuklendi(veri)
            elif olay == "duraklar":
                sira, duraklar, secili = veri
                if sira == self._durak_kayit_sirasi and not self._durak_kaydediliyor:
                    self.duraklar = {f'{d["DurakAdi"]} (#{d["DurakID"]})': int(d["DurakID"])
                                     for d in duraklar}
                    self.durak_combo.configure(values=list(self.duraklar) or ["Durak bulunamadı"],
                                               state="readonly" if self.duraklar else "disabled")
                    etiket = next((ad for ad, kimlik in self.duraklar.items()
                                   if kimlik == secili), "Durak seçin")
                    self.durak_combo.set(etiket)
            elif olay == "durak_kayit":
                sira, hata = veri
                if sira == self._durak_kayit_sirasi:
                    self._durak_kaydediliyor = False
                    self.durak_combo.configure(state="readonly" if self.duraklar else "disabled")
                    if hata:
                        self.durak_combo.set("Durak seçin")
                        self.video_bilgi.configure(text=hata, text_color=RENK["red"])
            elif olay == "durak_baglanti_hatasi":
                if veri == self._durak_kayit_sirasi and not self._durak_kaydediliyor:
                    self.durak_combo.set("Bağlantı yok")
                    self.durak_combo.configure(state="disabled")
            elif olay == "durak_hatasi":
                self.video_bilgi.configure(text=veri, text_color=RENK["red"])
            elif olay == "sunum_esitle_hatasi":
                if veri == self.secili_id:
                    self.baglanti_etiketi.configure(text="Araç eşitlenemedi",
                                                   text_color=RENK["red"],
                                                   fg_color=RENK["red_light"])
            elif olay == "sunum_esitle_ok":
                if veri == self.secili_id and self.baglanti_etiketi.cget("text") == "Araç eşitlenemedi":
                    self.baglanti_etiketi.configure(text="Canlı",
                                                   text_color=RENK["green"],
                                                   fg_color=RENK["green_light"])
            elif olay == "karar":
                self._karar_sonucu(*veri)
            elif olay == "baglanti":
                canli = veri == "CANLI"
                if canli:
                    self._bekleyenleri_yukle()
                self.baglanti_etiketi.configure(
                    text="Canlı" if canli else "Yeniden bağlanıyor",
                    text_color=RENK["green"] if canli else RENK["amber"],
                    fg_color=RENK["green_light"] if canli else RENK["amber_light"],
                )
                self.bag_durum.configure(
                    text="Canlı" if canli else "Yeniden bağlanıyor",
                    text_color=RENK["green"] if canli else RENK["amber"],
                )
            elif olay == "bekleyen":
                no, arac, kayitlar = veri
                if no == self._istek_no and arac == self.secili_id:
                    log = bekleyen_tespit(kayitlar, self._secili_plaka())
                    if log and (not self.aktif_log or self.aktif_log["LogID"] != log["LogID"]):
                        self._talep_goster(log)
                    elif not log and self.aktif_log is not None:
                        self._bos_duruma_don()
            elif olay == "tespit":
                self._tespit_olayi(veri)
            elif olay == "onay":
                self._onay_olayi(veri)
        self._kamera_guncelle()
        self.root.after(120, self._kuyrugu_isle)

    def _tespit_olayi(self, veri: str) -> None:
        try:
            olay = json.loads(veri)
        except json.JSONDecodeError:
            return
        if int(olay.get("OtobusID", -1)) != self.secili_id:
            return
        self._bekleyenleri_yukle(olay)

    def _secili_plaka(self) -> str:
        for otobus in self.otobusler:
            if int(otobus["OtobusID"]) == self.secili_id:
                return str(otobus.get("Plaka", ""))
        return ""

    def _duraklari_izle(self) -> None:
        while not self.durdur.is_set():
            sira = self._durak_kayit_sirasi
            try:
                liste = requests.get(API_URL + "/api/duraklar", timeout=5)
                liste.raise_for_status()
                secim = requests.get(API_URL + "/api/secili-durak", timeout=5)
                secim.raise_for_status()
                self.kuyruk.put(("duraklar", (sira, liste.json(), secim.json().get("DurakID"))))
            except requests.RequestException:
                self.kuyruk.put(("durak_baglanti_hatasi", sira))
            self.durdur.wait(2)

    def _durak_secildi(self, etiket: str) -> None:
        durak_id = self.duraklar.get(etiket)
        if durak_id is None:
            return
        self._durak_kayit_sirasi += 1
        sira = self._durak_kayit_sirasi
        self._durak_kaydediliyor = True
        self.durak_combo.configure(state="disabled")

        def kaydet():
            try:
                r = requests.put(API_URL + "/api/secili-durak", json={"DurakID": durak_id}, timeout=5)
                r.raise_for_status()
                self.kuyruk.put(("durak_kayit", (sira, None)))
            except requests.RequestException:
                self.kuyruk.put(("durak_kayit", (sira, "Durak seçilemedi; bağlantıyı kontrol edin")))

        threading.Thread(target=kaydet, daemon=True).start()

    def _talep_goster(self, log: dict[str, Any]) -> None:
        if self.sayac_kimliği:
            self.root.after_cancel(self.sayac_kimliği)
            self.sayac_kimliği = None
        self.sayac = 0
        self.sayac_etiketi.configure(text="Onay bekleniyor", text_color=RENK["amber"])
        self.sayac_buyuk.configure(text="")
        self.sure_cubugu.set(0)
        self.islem_devamda = False
        self.aktif_log = log
        self._durumu_ayarla(
            "bekliyor", {2: "Simülasyon", 3: "Manuel test", 4: "Video testi"}.get(
                log.get("Kaynak"), "Engelli yolcu tespit edildi"),
            "Rampayı açmak için onay verin.",
        )
        self.detay_etiketleri["Durak"].configure(text=str(log.get("DurakAdi") or "—"))
        self.detay_etiketleri["Plaka"].configure(text=str(log.get("Plaka") or "—"))
        self.detay_etiketleri["Guven"].configure(
            text="%" + format(float(log.get("YoloGuvenSkoru", 0)), ".1f")
        )
        tespit_zamani = str(log.get("TespitZamani", ""))
        self.detay_etiketleri["Saat"].configure(text=tespit_zamani[11:19] or "—")
        self.detay_etiketleri["Log"].configure(text="#" + str(log.get("LogID", "—")))
        self.son_guncelleme.configure(text=tespit_zamani[11:19] or "—", text_color=RENK["text"])
        self.btn_evet.configure(state="normal")
        self.btn_hayir.configure(state="normal")
        if self.ses_acik:
            self._ses_caliyor_goster()
            uyari_sesi(str(log.get("DurakAdi") or "—"))
        self._one_cikar()
        if OTOMATIK_ONAY:
            self.root.after(600, lambda: self.onay_gonder(True))

    def _one_cikar(self) -> None:
        self.root.after(0, lambda: (
            self.root.lift(),
            self.root.attributes("-topmost", True),
            self.root.after(2500, lambda: self.root.attributes("-topmost", False)),
        ))

    def onay_gonder(self, onay: bool) -> None:
        if self.aktif_log is None or self.islem_devamda:
            return
        log_id = self.aktif_log["LogID"]
        self.islem_devamda = True
        self.btn_evet.configure(state="disabled")
        self.btn_hayir.configure(state="disabled")
        self._durumu_ayarla("gonderiliyor", "Onay gönderiliyor", "Lütfen bekleyin…")
        threading.Thread(target=self._karar_gonder, args=(self.secili_id, log_id, onay),
                         daemon=True).start()

    def _karar_gonder(self, arac, log_id, onay):
        try:
            cevap = requests.post(
                API_URL + "/api/rampa-onay",
                json={"LogID": log_id, "Onay": onay},
                timeout=5,
            )
            veri = cevap.json()
            if not cevap.ok:
                raise RuntimeError(str(veri.get("detail", "Onay işlenemedi.")))
            sonuc = veri.get("mesaj", "")
        except Exception as exc:
            logger.exception("Karar gönderilemedi")
            sonuc = exc
        self.kuyruk.put(("karar", (arac, log_id, onay, sonuc)))

    def _karar_sonucu(self, arac, log_id, onay, sonuc):
        if arac != self.secili_id or not self.aktif_log or self.aktif_log["LogID"] != log_id:
            return
        self._istek_no += 1
        try:
            if isinstance(sonuc, Exception):
                raise sonuc
            self.aktif_log = None
            self._sonuc_goster(onay, str(sonuc))
        except Exception as exc:
            logger.exception("Rampa onayı gönderilemedi (LogID=%s)", log_id)
            if self.aktif_log is not None:
                self._durumu_ayarla(
                    "bekliyor", "Onay gönderilemedi",
                    "Bağlantıyı kontrol edip tekrar deneyin.",
                )
                self.btn_evet.configure(state="normal")
                self.btn_hayir.configure(state="normal")
                self.sayac_etiketi.configure(
                    text=f"Tekrar deneyin — {exc}", text_color=RENK["red"]
                )
            if self.ses_acik:
                kisa_bip()
        finally:
            self.islem_devamda = False

    def _onay_olayi(self, veri: str) -> None:
        try:
            olay = json.loads(veri)
        except json.JSONDecodeError:
            return
        if self.aktif_log is None or olay.get("LogID") != self.aktif_log["LogID"]:
            return
        self._istek_no += 1
        self.islem_devamda = False
        self.aktif_log = None
        if olay.get("SistemKapatti"):
            self._bos_duruma_don()
            self._bekleyenleri_yukle()
            return
        self._sonuc_goster(int(olay.get("OnayDurumu", 0)) == 1, str(olay.get("mesaj", "")))

    def _sonuc_goster(self, onaylandi: bool, mesaj: str) -> None:
        self.btn_evet.configure(state="disabled")
        self.btn_hayir.configure(state="disabled")
        self.sayac = BEKLEME_SANIYE
        self.sure_cubugu.set(1)
        if onaylandi:
            self._durumu_ayarla(
                "acildi", "Rampa açıldı",
                mesaj or "(Simülasyon) Yolcu inişi için bekleniyor.",
            )
            self.sayac_etiketi.configure(
                text=geri_sayim_metni(self.sayac), text_color=RENK["green"]
            )
        else:
            self._durumu_ayarla(
                "reddedildi", "Talep reddedildi", mesaj or "Rampa açılmadı."
            )
            self.sayac_etiketi.configure(
                text=f"Talep reddedildi — {self.sayac} sn sonra ekran sıfırlanacak",
                text_color=RENK["red"],
            )
        if self.ses_acik:
            kisa_bip()
        self._one_cikar()
        self.sayac_kimliği = self.root.after(1000, self._geri_say)

    def _geri_say(self) -> None:
        self.sayac -= 1
        self.sure_cubugu.set(max(0, self.sayac / BEKLEME_SANIYE))
        self.sayac_buyuk.configure(text=str(max(0, self.sayac)) if self.sayac > 0 else "")
        if self.sayac <= 0:
            self.sayac_kimliği = None
            self.sayac_etiketi.configure(text="")
            self._bos_duruma_don()
            self._bekleyenleri_yukle()
            return
        if self.aktif_log is None:
            self.sayac_etiketi.configure(
                text=geri_sayim_metni(self.sayac)
                if self.durum == "acildi"
                else f"Talep reddedildi — {self.sayac} sn sonra ekran sıfırlanacak"
            )
        self.sayac_kimliği = self.root.after(1000, self._geri_say)

    def _bos_duruma_don(self) -> None:
        self.islem_devamda = False
        self.aktif_log = None
        self.sayac = 0
        self.sure_cubugu.set(0)
        self.sayac_buyuk.configure(text="")
        self.sayac_etiketi.configure(text="")
        self.btn_evet.configure(state="disabled")
        self.btn_hayir.configure(state="disabled")
        for etiket in self.detay_etiketleri.values():
            etiket.configure(text="—")
        self._durumu_ayarla(
            "bos", "Rampa talebi bekleniyor",
            "Yeni bir engelli yolcu tespiti geldiğinde bu ekran otomatik öne çıkar.",
        )

    # ------------------------------------------------------------------
    # Ses aç/kapa (site ile aynı davranış)
    # ------------------------------------------------------------------
    def _ses_dugmesini_guncelle(self, caliyor: bool = False) -> None:
        """Ses durumunu site gibi açık/kapalı/çalıyor olarak gösterir."""
        if not self.ses_acik:
            metin, zemin, vurgu, yazi = (
                "○ Ses kapalı", RENK["panel2"], RENK["border"], RENK["muted"]
            )
            hover = RENK["border_hover"]
        elif caliyor:
            metin, zemin, vurgu, yazi = (
                "● Ses çalıyor", RENK["green"], RENK["green"], "#ffffff"
            )
            hover = RENK["green"]
        else:
            metin, zemin, vurgu, yazi = (
                "● Ses açık", RENK["green_light"], RENK["green_border"], RENK["green"]
            )
            hover = RENK["green_light"]
        self.ses_dugmesi.configure(
            text=metin, fg_color=zemin, hover_color=hover,
            border_width=1, border_color=vurgu, text_color=yazi,
        )

    def _ses_caliyor_goster(self) -> None:
        """Uyarı çalarken düğmeyi geçici olarak 'Ses çalıyor' yapar."""
        if not self.ses_acik:
            return
        if self._ses_bildirim_kimligi is not None:
            self.root.after_cancel(self._ses_bildirim_kimligi)
        self._ses_dugmesini_guncelle(caliyor=True)
        self._ses_bildirim_kimligi = self.root.after(
            SES_CALIYOR_SURE_MS, self._ses_caliyor_bitti
        )

    def _ses_caliyor_bitti(self) -> None:
        self._ses_bildirim_kimligi = None
        self._ses_dugmesini_guncelle()

    def _ses_degistir(self) -> None:
        """Site'deki ses düğmesi: açılışta tek bip, kapanışta konuşmayı keser."""
        self.ses_acik = not self.ses_acik
        ses_acik_kaydet(self.ses_acik)
        if self._ses_bildirim_kimligi is not None:
            self.root.after_cancel(self._ses_bildirim_kimligi)
            self._ses_bildirim_kimligi = None
        if self.ses_acik:
            # web: bipCal(1, 880) — kullanıcı hareketiyle gelen onay sesi.
            tek_bip(SES_ACILIS_BIP_FREKANSI, UYARI_BIP_SURE_MS)
            if self.oynatiliyor and self.video_dosyasi:
                self.video_ses.ses_seviyesi_ayarla(self._video_ses_seviyesi())
                self.video_ses.baslat(self.video_dosyasi)
        else:
            konusma_durdur()  # web: speechSynthesis.cancel()
            self.video_ses.durdur()  # sessize alınca video sesi de kesilir
        self._ses_dugmesini_guncelle()

    def kapat(self) -> None:
        self.durdur.set()
        self.kamera_durdur.set()
        if self.video_durdur is not None:
            self.video_durdur.set()
        if self._ses_bildirim_kimligi is not None:
            try:
                self.root.after_cancel(self._ses_bildirim_kimligi)
            except Exception:
                pass
            self._ses_bildirim_kimligi = None
        konusma_durdur()
        self.video_ses.kapat()
        self.root.destroy()


def ana() -> None:
    ctk.set_appearance_mode("light")
    ctk.set_default_color_theme("blue")
    root = ctk.CTk(fg_color=RENK["bg"])
    SoforUygulamasi(root)
    root.mainloop()


if __name__ == "__main__":
    ana()
