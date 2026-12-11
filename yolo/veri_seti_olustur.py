"""Çok sınıflı eğitim verisini mevcut Roboflow verisinden türetir.

- ``insan`` ve ``tekerleklisandalye`` etiketleri korunur.
- Sandalye içeren eğitim görselleri yatay çevrilip ışık/kontrast değiştirilerek çoğaltılır.
- Wikimedia Commons'tan seçilen görseller tam kutu ile eklenir:
  ``engelli_araci`` (kabul), ``bebek_arabasi`` ve ``market_arabasi`` (red).
- Kaynak/kısıtlamalar ``cc_kaynaklar.csv`` dosyasına yazılır.
"""

from __future__ import annotations

import csv
import json
import os
import random
import shutil
from pathlib import Path

from PIL import Image, ImageEnhance

KAYNAK = Path(os.getenv("KAYNAK_VERI", "veri_setleri/deneme3"))
HEDEF = Path(os.getenv("HEDEF_VERI", "veri_setleri/rampa_veri_cok_sinif"))
CC_ADAYLAR = Path(os.getenv("CC_ADAYLAR", "veri_setleri/cc_adaylar"))
ARTIRMA_ADEDI = int(os.getenv("ARTIRMA_ADEDI", "400"))
RASGELE = random.Random(42)

SINIFLAR = ["insan", "tekerleklisandalye", "engelli_araci", "bebek_arabasi", "market_arabasi"]
# Wikimedia meta.json dosyasındaki grup adı -> (sınıf kimliği, seçilen indeksler)
CC_SECIM: dict[str, tuple[int, list[int]]] = {
    "wheelchair_extra": (1, [2, 7, 10]),
    "mobility_scooter": (2, [0, 1, 2, 3, 4, 5, 8, 9, 10, 11]),
    "rollator": (2, [2, 3, 5, 6, 7, 8, 9, 10, 11]),
    "baby_stroller": (3, [0, 1, 2, 8, 9, 11]),
    "shopping_cart": (4, [2, 6, 7, 8, 9, 10]),
}
# Doğrulama için her yeni sınıftan ayrılan görseller (dosya adı, değil grup içi indeks).
CC_VAL: dict[str, list[int]] = {
    "wheelchair_extra": [10],
    "mobility_scooter": [9, 10],
    "rollator": [8, 9],
    "baby_stroller": [9, 11],
    "shopping_cart": [8, 9],
}

GORSEL_UZANTILARI = {".jpg", ".jpeg", ".png"}
TAM_KUTU = (0.01, 0.01, 0.99, 0.99)


def klasorleri_hazirla() -> tuple[Path, Path, Path, Path]:
    """Hedef veri klasörünü sıfırlar ve bölüm klasörlerini açar."""
    if HEDEF.exists() and not (HEDEF / ".rampa_veri_seti").exists():
        raise FileExistsError(
            f"{HEDEF} mevcut ve bu betiğin ürettiği klasör değil; üzerine yazılmadı."
        )
    if HEDEF.exists():
        shutil.rmtree(HEDEF)
    HEDEF.mkdir(parents=True)
    (HEDEF / ".rampa_veri_seti").write_text("veri_seti_olustur.py\n", encoding="utf-8")

    yollar = tuple(HEDEF / bolum / alt for bolum in ("train", "valid") for alt in ("images", "labels"))
    for yol in yollar:
        yol.mkdir(parents=True, exist_ok=True)
    return yollar  # type: ignore[return-value]


def mevcut_veriyi_kopyala(hedef_images: Path, hedef_labels: Path, bolum: str) -> int:
    """Roboflow bölümünü olduğu gibi kopyalar ve görsel sayısını döndürür."""
    kaynak_images = KAYNAK / bolum / "images"
    kaynak_labels = KAYNAK / bolum / "labels"
    if not kaynak_images.is_dir() or not kaynak_labels.is_dir():
        raise FileNotFoundError(f"Kaynak bölüm eksik: {KAYNAK / bolum}")

    sayi = 0
    for gorsel in sorted(kaynak_images.iterdir()):
        if gorsel.suffix.lower() not in GORSEL_UZANTILARI:
            continue
        etiket = kaynak_labels / (gorsel.stem + ".txt")
        if not etiket.exists():
            continue
        shutil.copy2(gorsel, hedef_images / gorsel.name)
        shutil.copy2(etiket, hedef_labels / etiket.name)
        sayi += 1
    return sayi


def sandalye_artir(hedef_images: Path, hedef_labels: Path) -> int:
    """Sandalye içeren eğitim görsellerini çevrilmiş/ışık değiştirilmiş olarak ekler."""
    kaynak_images = KAYNAK / "train" / "images"
    kaynak_labels = KAYNAK / "train" / "labels"
    adaylar: list[tuple[Path, Path]] = []
    for gorsel in sorted(kaynak_images.iterdir()):
        if gorsel.suffix.lower() not in GORSEL_UZANTILARI:
            continue
        etiket = kaynak_labels / (gorsel.stem + ".txt")
        if not etiket.exists():
            continue
        satirlar = [s.strip() for s in etiket.read_text(encoding="utf-8").splitlines() if s.strip()]
        if any(s.split()[0] == "1" for s in satirlar):
            adaylar.append((gorsel, etiket))

    if not adaylar:
        raise ValueError("Artırma için sandalye etiketli görsel bulunamadı.")

    secilen = RASGELE.sample(adaylar, min(ARTIRMA_ADEDI, len(adaylar)))
    for sira, (gorsel, etiket) in enumerate(secilen):
        with Image.open(gorsel) as im:
            im = im.convert("RGB").transpose(Image.Transpose.FLIP_LEFT_RIGHT)
            im = ImageEnhance.Brightness(im).enhance(RASGELE.uniform(0.8, 1.2))
            im = ImageEnhance.Contrast(im).enhance(RASGELE.uniform(0.85, 1.15))
            yeni_gorsel = hedef_images / f"aug_{sira:04d}_{gorsel.stem}.jpg"
            im.save(yeni_gorsel, quality=92)

        yeni_satirlar = []
        for satir in etiket.read_text(encoding="utf-8").splitlines():
            parcalar = satir.split()
            if not parcalar:
                continue
            sinif = int(parcalar[0])
            x, y, w, h = map(float, parcalar[1:5])
            x = 1.0 - (x + w)  # yatay çevirme
            yeni_satirlar.append(f"{sinif} {x:.6f} {y:.6f} {w:.6f} {h:.6f}")
        (hedef_labels / (yeni_gorsel.stem + ".txt")).write_text(
            "\n".join(yeni_satirlar) + "\n", encoding="utf-8"
        )
    return len(secilen)


def cc_verisini_ekle(
    hedef_images: Path,
    hedef_labels: Path,
    bolum: str,
) -> tuple[int, list[dict[str, str]]]:
    """Seçilen Commons görsellerini tam kutu etiketiyle ekler."""
    meta_path = CC_ADAYLAR / "meta.json"
    if not meta_path.exists():
        raise FileNotFoundError(f"Commons metadata bulunamadı: {meta_path}")
    meta = json.loads(meta_path.read_text(encoding="utf-8"))

    sayi = 0
    kayitlar: list[dict[str, str]] = []
    for grup, (sinif_id, indeksler) in CC_SECIM.items():
        val_indekleri = set(CC_VAL.get(grup, []))
        for indeks in indeksler:
            hedef_bolum = "valid" if indeks in val_indekleri and bolum == "valid" else "train"
            if hedef_bolum != bolum:
                continue
            kaynak = next((k for k in meta.get(grup, []) if k["index"] == indeks), None)
            if kaynak is None:
                continue
            dosya = CC_ADAYLAR / kaynak["dosya"]
            if not dosya.exists():
                continue
            with Image.open(dosya) as im:
                temel = im.convert("RGB")
            # Eğitimde azınlık sınıflarını dengelemek için her kaynak görselin
            # birkaç çevrilmiş/ışık değiştirilmiş kopyasını ekle; doğrulamada tek.
            varyant_sayisi = 1 if bolum == "valid" else 5
            for varyant in range(varyant_sayisi):
                im = temel.copy()
                if varyant > 0:
                    if RASGELE.random() < 0.5:
                        im = im.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
                    im = ImageEnhance.Brightness(im).enhance(RASGELE.uniform(0.8, 1.2))
                    im = ImageEnhance.Contrast(im).enhance(RASGELE.uniform(0.85, 1.15))
                yeni_ad = f"cc_{grup}_{indeks:02d}_v{varyant}.jpg"
                im.save(hedef_images / yeni_ad, quality=90)
                kutu = " ".join(f"{deger:.4f}" for deger in TAM_KUTU)
                (hedef_labels / (Path(yeni_ad).stem + ".txt")).write_text(
                    f"{sinif_id} {kutu}\n", encoding="utf-8"
                )
                kayitlar.append(
                    {
                        "dosya": yeni_ad,
                        "sinif": SINIFLAR[sinif_id],
                        "baslik": kaynak.get("baslik", ""),
                        "kaynak": kaynak.get("kaynak", ""),
                        "lisans": kaynak.get("lisans", ""),
                        "yazar": kaynak.get("yazar", ""),
                    }
                )
                sayi += 1
    return sayi, kayitlar


def ana() -> None:
    train_images, train_labels, val_images, val_labels = klasorleri_hazirla()

    train_sayi = mevcut_veriyi_kopyala(train_images, train_labels, "train")
    val_sayi = mevcut_veriyi_kopyala(val_images, val_labels, "valid")
    artirilan = sandalye_artir(train_images, train_labels)
    cc_train, kayitlar_train = cc_verisini_ekle(train_images, train_labels, "train")
    cc_val, kayitlar_val = cc_verisini_ekle(val_images, val_labels, "valid")

    yaml_icerik = (
        "# 0=insan (red), 1=tekerleklisandalye (kabul), 2=engelli_araci (kabul),\n"
        "# 3=bebek_arabasi (red), 4=market_arabasi (red).\n"
        f"train: {train_images.as_posix()}\n"
        f"val: {val_images.as_posix()}\n\n"
        f"nc: {len(SINIFLAR)}\n"
        "names: [" + ", ".join(f"'{ad}'" for ad in SINIFLAR) + "]\n"
    )
    (HEDEF / "data.yaml").write_text(yaml_icerik, encoding="utf-8")

    with (HEDEF / "cc_kaynaklar.csv").open("w", newline="", encoding="utf-8-sig") as dosya:
        yazar = csv.DictWriter(
            dosya, fieldnames=["dosya", "bolum", "sinif", "baslik", "kaynak", "lisans", "yazar"]
        )
        yazar.writeheader()
        for kayit in kayitlar_train:
            yazar.writerow({"bolum": "train", **kayit})
        for kayit in kayitlar_val:
            yazar.writerow({"bolum": "valid", **kayit})

    print(f"train: {train_sayi} mevcut + {artirilan} artırılmış + {cc_train} Commons")
    print(f"valid: {val_sayi} mevcut + {cc_val} Commons")
    print(f"Veri klasörü: {HEDEF}")
    print(f"YAML: {HEDEF / 'data.yaml'}")


if __name__ == "__main__":
    ana()
