"""Roboflow kaynaklarından dengeli 5 sınıflı eğitim verisi üretir (v2).

Kaynaklar:
- wheelchair-stroller: wheelchair / people_wheelchair / person / stroller
- shopping-cart: shoppingcart
- mobility-scooter: mobility scooter
- walker: walker
- deneme3: insan / tekerleklisandalye

CC doğrulama görselleri (rampa_veri_cok_sinif) bu sete KATILMAZ; bağımsız
karşılaştırma için saklanır.
"""

from __future__ import annotations

import csv
import os
import re
import shutil
from collections import Counter
from pathlib import Path

from PIL import Image, ImageEnhance

ROOT = Path(os.getenv("VERI_KOK", "veri_setleri"))
HEDEF = Path(os.getenv("HEDEF_VERI", ROOT / "rampa_veri_v2"))
GORSEL_UZANTILARI = {".jpg", ".jpeg", ".png"}
RASGELE_SEED = 42

SINIFLAR = ["insan", "tekerleklisandalye", "engelli_araci", "bebek_arabasi", "market_arabasi"]
KABUL = {1, 2}
AZINLIK = {2: 1500, 3: 1200, 4: 1200}  # hedef kutu sayısı
MAKS_VARYANT = 6

KAYNAKLAR = [
    {
        "anahtar": "rf_ws",
        "klasor": ROOT / "roboflow_wheelchair_stroller",
        "harita": {
            "people wheelchair": 1,
            "wheelchair": 1,
            "person": 0,
            "stroller": 3,
        },
        "lisans": "CC BY 4.0",
        "kaynak": "https://universe.roboflow.com/hijsmom/wheelchair-stroller-6hfsm/dataset/1",
        "bolumler": {"train": "train", "valid": "valid", "test": "valid"},
    },
    {
        "anahtar": "rf_cart",
        "klasor": ROOT / "roboflow_extra" / "shopping_cart",
        "harita": {"shoppingcart": 4, "shopping cart": 4, "cart": 4},
        "lisans": "CC BY 4.0",
        "kaynak": "https://universe.roboflow.com/furkan-bakkal/shopping-cart-1r48s/dataset/1",
        "bolumler": {"train": "train", "valid": "valid", "test": "valid"},
    },
    {
        "anahtar": "rf_scooter",
        "klasor": ROOT / "roboflow_extra" / "mobility_scooter",
        "harita": {"mobility scooter": 2},
        "lisans": "Public Domain",
        "kaynak": "https://universe.roboflow.com/carleton-university/mobility-scooter/dataset/2",
        "bolumler": {"train": "train"},
        "ayir": 10,  # her 10. görsel doğrulamaya
    },
    {
        "anahtar": "rf_walker",
        "klasor": ROOT / "roboflow_extra" / "walker",
        "harita": {"walker": 2, "rollator": 2},
        "lisans": "CC BY 4.0",
        "kaynak": "https://universe.roboflow.com/li-wpxnu/walker-d5vae/dataset/1",
        "bolumler": {"train": "train"},
        "ayir": 10,
    },
    {
        "anahtar": "rf_original",
        "klasor": ROOT / "deneme3.v1i.yolo26",
        "harita": {"insan": 0, "tekerleklisandalye": 1},
        "lisans": "CC BY 4.0",
        "kaynak": "veri_setleri/deneme3",
        "bolumler": {"train": "train", "valid": "valid"},
    },
]


def normalize(ad: str) -> str:
    duzel = str(ad).replace("İ", "I").replace("ı", "I").casefold()
    return " ".join(re.sub(r"[^a-z0-9]+", " ", duzel).split())


def sinif_adi_yukle(kaynak: dict) -> dict[int, str]:
    yaml = kaynak["klasor"] / "data.yaml"
    if not yaml.exists():
        raise FileNotFoundError(yaml)
    icerik = yaml.read_text(encoding="utf-8", errors="replace")
    satir = next(s for s in icerik.splitlines() if s.strip().startswith("names:"))
    adlar = re.findall(r"'([^']+)'|\"([^\"]+)\"", satir)
    return {i: (a or b) for i, (a, b) in enumerate(adlar)}


def klasorleri_hazirla() -> tuple[Path, Path, Path, Path]:
    if HEDEF.exists() and not (HEDEF / ".rampa_veri_v2").exists():
        raise FileExistsError(f"{HEDEF} mevcut ve bu betiğin ürettiği klasör değil.")
    if HEDEF.exists():
        shutil.rmtree(HEDEF)
    HEDEF.mkdir(parents=True)
    (HEDEF / ".rampa_veri_v2").write_text("veri_seti_olustur_v2.py\n", encoding="utf-8")
    yollar = tuple(HEDEF / b / a for b in ("train", "valid") for a in ("images", "labels"))
    for yol in yollar:
        yol.mkdir(parents=True, exist_ok=True)
    return yollar  # type: ignore[return-value]


def etiket_donustur(
    etiket: Path, siniflar: dict[int, str], harita: dict[str, int]
) -> tuple[list[str], Counter]:
    yeni: list[str] = []
    sayac: Counter = Counter()
    for satir in etiket.read_text(encoding="utf-8", errors="replace").splitlines():
        parcalar = satir.split()
        if len(parcalar) < 5:
            continue
        eski_id = int(float(parcalar[0]))
        ad = siniflar.get(eski_id)
        if ad is None:
            continue
        yeni_id = harita.get(normalize(ad))
        if yeni_id is None:
            continue
        try:
            cx, cy, w, h = (float(v) for v in parcalar[1:5])
        except ValueError:
            continue
        # YOLOv8/Roboflow etiketi: cx, cy, w, h (merkez + boyut).
        if w <= 0 or h <= 0:
            continue
        x1, y1 = cx - w / 2, cy - h / 2
        x2, y2 = cx + w / 2, cy + h / 2
        if x2 <= 0 or y2 <= 0 or x1 >= 1 or y1 >= 1:
            continue
        x1, y1 = max(0.0, x1), max(0.0, y1)
        x2, y2 = min(1.0, x2), min(1.0, y2)
        cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
        w, h = x2 - x1, y2 - y1
        if w <= 0 or h <= 0:
            continue
        yeni.append(f"{yeni_id} {cx:.6f} {cy:.6f} {w:.6f} {h:.6f}")
        sayac[yeni_id] += 1
    return yeni, sayac


def kopyala(kaynak: dict, bolum: str, hedef_bolum: str, images: Path, labels: Path) -> tuple[Counter, list[dict]]:
    klasor = kaynak["klasor"] / bolum / "images"
    etiket_klasor = kaynak["klasor"] / bolum / "labels"
    if not klasor.is_dir() or not etiket_klasor.is_dir():
        return Counter(), []
    siniflar = sinif_adi_yukle(kaynak)
    harita = {normalize(k): v for k, v in kaynak["harita"].items()}
    sayac: Counter = Counter()
    kayitlar: list[dict] = []
    ayir = kaynak.get("ayir")

    for sira, gorsel in enumerate(sorted(klasor.iterdir())):
        if gorsel.suffix.lower() not in GORSEL_UZANTILARI:
            continue
        if ayir and bolum == "train" and sira % ayir == 0:
            hedef_bolum_ = "valid"
        else:
            hedef_bolum_ = hedef_bolum
        etiket = etiket_klasor / (gorsel.stem + ".txt")
        if not etiket.exists():
            continue
        satirlar, adet = etiket_donustur(etiket, siniflar, harita)
        if not satirlar:
            continue
        yeni_ad = f"{kaynak['anahtar']}_{bolum}_{gorsel.name}"
        shutil.copy2(gorsel, HEDEF / hedef_bolum_ / "images" / yeni_ad)
        (HEDEF / hedef_bolum_ / "labels" / (Path(yeni_ad).stem + ".txt")).write_text(
            "\n".join(satirlar) + "\n", encoding="utf-8"
        )
        sayac.update(adet)
        kayitlar.append(
            {
                "dosya": yeni_ad,
                "bolum": hedef_bolum_,
                "kaynak": kaynak["kaynak"],
                "lisans": kaynak["lisans"],
                "kutular": dict(adet),
            }
        )
    return sayac, kayitlar


def artir(images: Path, labels: Path, mevcut: Counter) -> Counter:
    """Azınlık sınıflarını çevrilmiş/ışık değiştirilmiş kopyalarla dengeler."""
    eklenen: Counter = Counter()
    adaylar: dict[int, list[tuple[Path, Path]]] = {k: [] for k in AZINLIK}
    for etiket in sorted(labels.glob("*.txt")):
        siniflar = {int(s.split()[0]) for s in etiket.read_text(encoding="utf-8").splitlines() if s.strip()}
        gorsel = images / (etiket.stem + ".jpg")
        if not gorsel.exists():
            jpg = list(images.glob(etiket.stem + ".*"))
            if not jpg:
                continue
            gorsel = jpg[0]
        for sinif in siniflar & AZINLIK.keys():
            adaylar[sinif].append((gorsel, etiket))

    for sinif, hedef in AZINLIK.items():
        ihtiyac = max(0, hedef - mevcut.get(sinif, 0))
        if ihtiyac == 0 or not adaylar[sinif]:
            continue
        used: Counter = Counter()
        sira = 0
        while ihtiyac > 0 and any(used[p] < MAKS_VARYANT for p, _ in adaylar[sinif]):
            gorsel, etiket = adaylar[sinif][sira % len(adaylar[sinif])]
            sira += 1
            if used[gorsel] >= MAKS_VARYANT:
                continue
            used[gorsel] += 1
            varyant = used[gorsel]
            with Image.open(gorsel) as im:
                temel = im.convert("RGB")
            if varyant % 2 == 1:
                temel = temel.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
            temel = ImageEnhance.Brightness(temel).enhance(0.85 + (varyant % 3) * 0.1)
            temel = ImageEnhance.Contrast(temel).enhance(0.9 + (varyant % 3) * 0.05)
            yeni_gorsel = images / f"aug_v2_{sinif}_{varyant:02d}_{gorsel.name}"
            temel.save(yeni_gorsel, quality=91)

            yeni_satirlar = []
            for satir in etiket.read_text(encoding="utf-8").splitlines():
                p = satir.split()
                if len(p) < 5:
                    continue
                cid = int(p[0])
                x, y, w, h = map(float, p[1:5])
                if varyant % 2 == 1:
                    x = 1.0 - (x + w)
                yeni_satirlar.append(f"{cid} {x:.6f} {y:.6f} {w:.6f} {h:.6f}")
            (labels / (yeni_gorsel.stem + ".txt")).write_text(
                "\n".join(yeni_satirlar) + "\n", encoding="utf-8"
            )
            for cid in {int(s.split()[0]) for s in yeni_satirlar}:
                if cid in AZINLIK:
                    eklenen[cid] += 1
                    ihtiyac -= 1
    return eklenen


def ana() -> None:
    train_images, train_labels, val_images, val_labels = klasorleri_hazirla()
    toplam_train: Counter = Counter()
    toplam_val: Counter = Counter()
    kayitlar: list[dict] = []

    for kaynak in KAYNAKLAR:
        for bolum, hedef_bolum in kaynak["bolumler"].items():
            images = train_images if hedef_bolum == "train" else val_images
            labels = train_labels if hedef_bolum == "train" else val_labels
            sayac, kayit = kopyala(kaynak, bolum, hedef_bolum, images, labels)
            if hedef_bolum == "train":
                toplam_train.update(sayac)
            else:
                toplam_val.update(sayac)
            kayitlar.extend(kayit)
        print(
            f"{kaynak['anahtar']}: klasör={kaynak['klasor'].name} "
            f"train={sum(1 for k in kayitlar if k['kaynak'] == kaynak['kaynak'] and k['bolum'] == 'train')}"
        )

    eklenen = artir(train_images, train_labels, toplam_train)
    toplam_train.update(eklenen)

    yaml = (
        "# 0=insan (red), 1=tekerleklisandalye (kabul), 2=engelli_araci (kabul),\n"
        "# 3=bebek_arabasi (red), 4=market_arabasi (red).\n"
        f"train: {train_images.as_posix()}\n"
        f"val: {val_images.as_posix()}\n\n"
        f"nc: {len(SINIFLAR)}\n"
        "names: [" + ", ".join(f"'{ad}'" for ad in SINIFLAR) + "]\n"
    )
    (HEDEF / "data.yaml").write_text(yaml, encoding="utf-8")

    with (HEDEF / "kaynaklar.csv").open("w", newline="", encoding="utf-8-sig") as f:
        y = csv.DictWriter(f, fieldnames=["dosya", "bolum", "kaynak", "lisans", "kutular"])
        y.writeheader()
        for k in kayitlar:
            y.writerow({**k, "kutular": str(k["kutular"])})

    # `ayir` ile doğrulamaya ayrılan görsellerin kutuları yukarıda train'e
    # sayıldığı için nihai raporu klasörlerden doğrudan yeniden say.
    def gercek_sayim(bolum: str) -> Counter:
        sayac: Counter = Counter()
        for etiket in (HEDEF / bolum / "labels").glob("*.txt"):
            for satir in etiket.read_text(encoding="utf-8").splitlines():
                if satir.strip():
                    sayac[int(satir.split()[0])] += 1
        return sayac

    print("TRAIN kutuları (dosyalardan):", dict(gercek_sayim("train")))
    print("VALID kutuları (dosyalardan):", dict(gercek_sayim("valid")))
    print("Artırılan:", dict(eklenen))
    print("Train görseller:", len(list(train_images.glob('*'))))
    print("Valid görseller:", len(list(val_images.glob('*'))))
    print("YAML:", HEDEF / "data.yaml")


if __name__ == "__main__":
    ana()
