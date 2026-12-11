"""Mevcut Roboflow verisiyle iki sınıflı YOLO modelini CPU üzerinde eğitir.

Çıktı mevcut ``best.pt`` dosyasının üzerine yazmaz; karşılaştırma için ayrı
``best_iki_sinif.pt`` ve ``egitim_ozet.json`` üretir.
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

os.environ.setdefault("OMP_NUM_THREADS", "8")
os.environ.setdefault("MKL_NUM_THREADS", "8")

import yaml
from ultralytics import YOLO

ROOT = Path(__file__).resolve().parent
VERI_YOLU = ROOT / "veri_iki_sinif.yaml"
PROJE_YOLU = ROOT / "runs"
LOG = logging.getLogger("rampa.egitim")


def veri_setini_dogrula(yaml_yolu: Path) -> dict[str, Any]:
    """Eğitim için gerekli klasörlerin dolu olduğunu doğrular."""
    if not yaml_yolu.exists():
        raise FileNotFoundError(f"Veri YAML dosyası bulunamadı: {yaml_yolu}")

    veri = yaml.safe_load(yaml_yolu.read_text(encoding="utf-8"))
    if not isinstance(veri, dict):
        raise ValueError(f"Geçersiz veri YAML biçimi: {yaml_yolu}")

    for bolum in ("train", "val"):
        klasor = Path(str(veri[bolum]))
        if not klasor.is_dir():
            raise FileNotFoundError(f"{bolum} klasörü bulunamadı: {klasor}")
        gorseller = list(klasor.glob("*.jpg")) + list(klasor.glob("*.jpeg")) + list(klasor.glob("*.png"))
        if not gorseller:
            raise ValueError(f"{bolum} klasöründe görsel yok: {klasor}")
        LOG.info("%s: %d görsel", bolum, len(gorseller))

    return veri


def olcum_al(metrikler: Any) -> dict[str, float]:
    """Ultralytics metrik nesnesini JSON'a yazılabilir sade bir sözlüğe çevirir."""
    sonuç: dict[str, float] = {}
    for anahtar, deger in getattr(metrikler, "results_dict", {}).items():
        if isinstance(deger, (int, float)):
            sonuç[str(anahtar)] = round(float(deger), 6)
    return sonuç


def ana() -> None:
    ayrıştırıcı = argparse.ArgumentParser(description=__doc__)
    ayrıştırıcı.add_argument("--model", default="yolo11n.pt", help="Başlangıç ağırlıkları")
    ayrıştırıcı.add_argument("--epochs", type=int, default=25)
    ayrıştırıcı.add_argument("--imgsz", type=int, default=416)
    ayrıştırıcı.add_argument("--batch", type=int, default=16)
    ayrıştırıcı.add_argument("--patience", type=int, default=8)
    ayrıştırıcı.add_argument("--data", default=str(VERI_YOLU), help="Eğitim YAML dosyası")
    ayrıştırıcı.add_argument("--name", default="iki_sinif_cpu", help="Çıktı klasörü adı")
    ayrıştırıcı.add_argument("--model-cikti", default="best_iki_sinif.pt")
    ayrıştırıcı.add_argument("--ozet", default="egitim_ozet.json")
    args = ayrıştırıcı.parse_args()
    veri_yolu = Path(args.data)

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(message)s",
    )
    veri = veri_setini_dogrula(veri_yolu)
    LOG.info("Sınıflar: %s", veri.get("names"))
    LOG.info(
        "Eğitim başlıyor: model=%s epochs=%d imgsz=%d batch=%d",
        args.model,
        args.epochs,
        args.imgsz,
        args.batch,
    )

    model = YOLO(args.model)
    sonuc = model.train(
        data=str(veri_yolu),
        epochs=args.epochs,
        imgsz=args.imgsz,
        batch=args.batch,
        device="cpu",
        workers=0,
        patience=args.patience,
        project=str(PROJE_YOLU),
        name=args.name,
        exist_ok=True,
        seed=42,
        plots=True,
    )

    kaynak = Path(sonuc.save_dir) / "weights" / "best.pt"
    if not kaynak.exists():
        raise FileNotFoundError(f"Eğitim çıktısı bulunamadı: {kaynak}")

    metrikler = model.val(
        data=str(veri_yolu),
        imgsz=args.imgsz,
        device="cpu",
        workers=0,
        split="val",
        verbose=False,
    )
    ozet = {
        "zaman": datetime.now(timezone.utc).isoformat(),
        "baslangic_modeli": args.model,
        "veri_yolu": str(veri_yolu),
        "siniflar": veri.get("names"),
        "epochs": args.epochs,
        "imgsz": args.imgsz,
        "batch": args.batch,
        "metrikler": olcum_al(metrikler),
        "en_iyi_agirlik": str(kaynak),
    }
    ozet_yolu = ROOT / args.ozet
    ozet_yolu.write_text(json.dumps(ozet, ensure_ascii=False, indent=2), encoding="utf-8")

    hedef = ROOT / args.model_cikti
    shutil.copy2(kaynak, hedef)
    LOG.info("Doğrulama tamamlandı: %s", ozet["metrikler"])
    LOG.info("Yeni model kopyalandı: %s", hedef)
    LOG.info("Özet: %s", ozet_yolu)


if __name__ == "__main__":
    ana()
