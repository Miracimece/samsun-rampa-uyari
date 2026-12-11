"""Telefon ekranından gösterilen sandalye görselinin karar zincirini ölçer.

Kamera donanımı olmadan, bilinen iyi bir sandalye görselini çeşitli ekran
bozulmalarıyla (küçültme, bulanıklık, parlaklık, gürültü) kameraya gelen
kare gibi işler ve her kutunun güvenini / eleme gerekçesini yazdırır.
"""

import os
import sys

import cv2
import numpy as np
from ultralytics import YOLO

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(KOK, "yolo"))
import kamera_istemci as kc  # noqa: E402

GORSEL = os.getenv(
    "ORNEK_GORSEL",
    os.path.join(
        "veri_setleri",
        "rampa_veri_v2",
        "valid",
        "images",
        "rf_ws_valid_55_jpg.rf.a01b0bd89deb61791b074fe670fe6ef1.jpg",
    ),
)
CIKTI = os.path.join(KOK, "logs", "telefon_ekrani_senaryo.jpg")


def telefon_kare(kare: np.ndarray, genislik: int, blur: float, gurultu: int) -> np.ndarray:
    """Görseli koyu bir arka plan üzerinde telefon ekranı gibi küçültüp bozar."""
    olcek = genislik / kare.shape[1]
    kucuk = cv2.resize(kare, None, fx=olcek, fy=olcek, interpolation=cv2.INTER_AREA)
    if blur:
        kucuk = cv2.GaussianBlur(kucuk, (0, 0), blur)
    if gurultu:
        g = np.random.default_rng(42).normal(0, gurultu, kucuk.shape).astype(np.float32)
        kucuk = np.clip(kucuk.astype(np.float32) + g, 0, 255).astype(np.uint8)
    kucuk = cv2.convertScaleAbs(kucuk, alpha=1.12, beta=-16)

    _frame = np.full((720, 1280, 3), 26, dtype=np.uint8)
    x = (1280 - kucuk.shape[1]) // 2
    y = (720 - kucuk.shape[0]) // 2
    _frame[y:y + kucuk.shape[0], x:x + kucuk.shape[1]] = kucuk
    cv2.rectangle(_frame, (x - 8, y - 14), (x + kucuk.shape[1] + 8, y + kucuk.shape[0] + 8), (55, 55, 55), 10)
    return _frame


def rapor(model: YOLO, kare: np.ndarray, ad: str) -> None:
    h, w = kare.shape[:2]
    sonuc = model(kare, conf=0.05, verbose=False)[0]
    print(f"\n--- {ad} ({w}x{h}) kutu={len(sonuc.boxes)} ---")
    if not len(sonuc.boxes):
        print("  hicbir kutu uretilmedi (conf>=0.05)")
    for box in sonuc.boxes:
        kimlik = int(box.cls[0])
        guven = float(box.conf[0])
        x1, y1, x2, y2 = box.xyxy[0].tolist()
        bw, bh = x2 - x1, y2 - y1
        alani = bw * bh / (w * h)
        sinif = model.names.get(kimlik, "?")
        if kimlik in kc.kabul_edilen_sinifler(model.names):
            gecerli, sebep = kc.kutu_gecerli_mi(
                box, w, h, kimlik in kc.kati_geometri_sinifler(model.names)
            )
        else:
            gecerli, sebep = False, "RED_SINIFI"
        karar = "KABUL" if (gecerli and kc.guven_gecerli_mi(guven)) else "RED"
        print(
            f"  {sinif:20s} %{guven * 100:5.1f} en/boy={bw / max(bh, 1):.2f} "
            f"alan=%{alani * 100:4.1f} -> {karar} ({sebep})"
        )


def main() -> None:
    if not os.path.exists(GORSEL):
        raise SystemExit(f"Gorsel bulunamadi: {GORSEL}")
    kare = cv2.imread(GORSEL)
    model = YOLO(os.path.join(KOK, "best.pt"))
    print(f"Model: {os.path.join(KOK, 'best.pt')}  Esik: %{kc.MIN_GUVEN * 100:.0f}")

    rapor(model, kare, "ORIJINAL GORSEL")
    for genislik, blur, gurultu, ad in (
        (520, 0.0, 0, "TELEFON 520px net"),
        (360, 1.2, 3, "TELEFON 360px hafif bulanimli"),
        (240, 2.0, 6, "TELEFON 240px bulanimli"),
    ):
        sentetik = telefon_kare(kare, genislik, blur, gurultu)
        if ad.startswith("TELEFON 360"):
            cv2.imwrite(CIKTI, sentetik)
        rapor(model, sentetik, ad)
    print(f"\nOrnek kare kaydedildi: {CIKTI}")


if __name__ == "__main__":
    main()
