"""Eski ve yeni YOLO ağırlıklarını aynı doğrulama görsellerinde karşılaştırır.

API'ye bildirim göndermez; yalnızca kamera_istemci.py ile aynı kabul/red
kurallarını uygular ve sonucu logs/model_karsilastir.json dosyasına yazar.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "yolo"))

import cv2  # noqa: E402
import kamera_istemci as kc  # noqa: E402
from ultralytics import YOLO  # noqa: E402

BEKLENEN_SINIF = {
    "cc_wheelchair_extra": "tekerleklisandalye",
    "cc_mobility_scooter": "engelli_araci",
    "cc_rollator": "engelli_araci",
    "cc_baby_stroller": "bebek_arabasi",
    "cc_shopping_cart": "market_arabasi",
}


def karar_ver(model, gorsel: Path) -> dict:
    """Tek görselde modelin en iyi önerisini ve nihai kararı döndürür."""
    kare = cv2.imread(str(gorsel))
    if kare is None:
        return {"hata": "Gorsel okunamadi"}

    sonuc = model(kare, conf=kc.MODEL_CONF, verbose=False)[0]
    frame_h, frame_w = kare.shape[:2]
    kabul_idleri = kc.kabul_edilen_sinifler(model.names)
    kati_idleri = kc.kati_geometri_sinifler(model.names)

    en_iyi = None
    kabul_edilenler = []
    for box in sonuc.boxes:
        sinif_id = int(box.cls[0])
        guven = float(box.conf[0])
        ad = kc.sinif_adi_normal(str(model.names.get(sinif_id, "?")))
        kayit = {
            "sinif": ad,
            "guven": round(guven, 4),
            "kabul_sinifi": sinif_id in kabul_idleri,
        }
        if en_iyi is None or guven > en_iyi["guven"]:
            en_iyi = kayit
        if sinif_id not in kabul_idleri:
            continue
        gecerli, sebep = kc.kutu_gecerli_mi(
            box, frame_w, frame_h, sinif_id in kati_idleri
        )
        if kc.guven_gecerli_mi(guven) and gecerli:
            kabul_edilenler.append(kayit)
        else:
            kayit["red_sebebi"] = sebep

    return {
        "en_iyi": en_iyi,
        "kabul": bool(kabul_edilenler),
        "kabul_edilen": kabul_edilenler[:3],
        "kutu_sayisi": len(sonuc.boxes),
    }


def ana() -> None:
    ayr = argparse.ArgumentParser(description=__doc__)
    ayr.add_argument("--eski", default=str(ROOT / "best.pt"))
    ayr.add_argument("--yeni", default=str(ROOT / "yolo" / "best_cok_sinif.pt"))
    ayr.add_argument(
        "--klasor",
        default=str(ROOT.parent / "rampa_veri_cok_sinif" / "valid" / "images"),
    )
    ayr.add_argument(
        "--etiket-klasor",
        default=None,
        help="Verilirse beklenen karar YOLO etiketlerinden okunur (rampa_veri_v2/valid/labels).",
    )
    ayr.add_argument(
        "--cikti",
        default=str(ROOT / "logs" / "model_karsilastir.json"),
    )
    args = ayr.parse_args()

    gorsel_klasor = Path(args.klasor)
    if args.etiket_klasor:
        gorseller = sorted(
            p
            for p in gorsel_klasor.iterdir()
            if p.suffix.lower() in {".jpg", ".jpeg", ".png"}
        )
    else:
        gorseller = sorted(gorsel_klasor.glob("cc_*.jpg"))
    if not gorseller:
        raise SystemExit(f"Karşılaştırma görseli bulunamadı: {args.klasor}")

    modeller = {
        "eski": YOLO(args.eski),
        "yeni": YOLO(args.yeni),
    }
    rapor = {
        "eski_model": args.eski,
        "yeni_model": args.yeni,
        "esik": kc.MIN_GUVEN,
        "beklenen_kaynak": args.etiket_klasor or "cc_* dosya adı öneki",
        "kurallar": {
            "kabul": sorted(kc.KABUL_EDILEN_ADLAR),
            "red": sorted(kc.RED_EDILEN_ADLAR),
        },
        "gorseller": [],
    }

    # rampa_veri_v2 etiketleri: 0=insan, 1=tekerleklisandalye,
    # 2=engelli_araci, 3=bebek_arabasi, 4=market_arabasi.
    v2_kabul_idleri = {1, 2}
    for gorsel in gorseller:
        if args.etiket_klasor:
            etiket = Path(args.etiket_klasor) / (gorsel.stem + ".txt")
            sinif_idler = set()
            if etiket.exists():
                for satir in etiket.read_text(encoding="utf-8", errors="replace").splitlines():
                    if satir.strip():
                        sinif_idler.add(int(satir.split()[0]))
            beklenen = ",".join(str(i) for i in sorted(sinif_idler)) or "bos"
            beklenen_kabul = bool(sinif_idler & v2_kabul_idleri)
        else:
            beklenen = next(
                (ad for bas, ad in BEKLENEN_SINIF.items() if gorsel.name.startswith(bas)),
                "bilinmiyor",
            )
            beklenen_kabul = beklenen in ("tekerleklisandalye", "engelli_araci")
        kayit = {"dosya": gorsel.name, "beklenen": beklenen, "beklenen_kabul": beklenen_kabul}
        for ad, model in modeller.items():
            kayit[ad] = karar_ver(model, gorsel)
            kayit[ad]["dogru"] = kayit[ad]["kabul"] == beklenen_kabul
        rapor["gorseller"].append(kayit)

    for ad in modeller:
        dogru = sum(1 for k in rapor["gorseller"] if k[ad]["dogru"])
        rapor[f"{ad}_dogru"] = dogru
        rapor[f"{ad}_toplam"] = len(gorseller)
        print(f"{ad}: {dogru}/{len(gorseller)} dogru")

    cikti = Path(args.cikti)
    cikti.parent.mkdir(parents=True, exist_ok=True)
    cikti.write_text(json.dumps(rapor, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Rapor: {cikti}")


if __name__ == "__main__":
    ana()
