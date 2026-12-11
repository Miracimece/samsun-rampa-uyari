"""Entegre filoyu SAMULAŞ resmi hatlarıyla günceller.

Kullanım:
    py -3.12 backend/filo_yenile.py --dry-run   # sadece planı göster
    py -3.12 backend/filo_yenile.py             # eksik araçları ekle

SAMULAŞ API'sinde plaka yayımlanmadığı için yeni araçların plakaları
55 SBB 1xx biçiminde temsilidir. Çalıştırılmış test:
    py -3.12 -m pytest -q tests/test_filo.py
"""

from __future__ import annotations

import argparse
import sys
from typing import Sequence

import pyodbc

from database import CONNECTION_STRING
from filo import KAYNAK_ACIKLAMA, filo_satirlari, hatlari_yukle


def main(argv: Sequence[str] | None = None) -> int:
    ayristicilar = argparse.ArgumentParser(description=__doc__)
    ayristicilar.add_argument(
        "--dry-run", action="store_true", help="Veritabanına yazmadan planı göster."
    )
    ayristicilar.add_argument(
        "--yerel",
        action="store_true",
        help="Canlı API yerine backend/veriler/samulas_hatlar.json kullan.",
    )
    args = ayristicilar.parse_args(argv)

    try:
        hatlar, kaynak = hatlari_yukle(canli=not args.yerel)
    except Exception as e:  # ağ/snapshot hatası kullanıcıya net mesaj olarak döner
        print(f"Hata: SAMULAŞ hat listesi alınamadı: {e}", file=sys.stderr)
        return 1

    try:
        conn = pyodbc.connect(CONNECTION_STRING, timeout=5)
    except pyodbc.Error as e:
        print(f"Hata: Veritabanına bağlanılamadı: {e}", file=sys.stderr)
        return 1

    try:
        cursor = conn.cursor()
        cursor.execute("SELECT Plaka, HatKodu FROM Otobusler")
        mevcut = cursor.fetchall()
        plakalar = [str(satir[0]) for satir in mevcut]
        kodlar = [str(satir[1]) for satir in mevcut]

        plan = filo_satirlari(hatlar, plakalar, kodlar)
        print(f"Kaynak: {kaynak}")
        print(f"{KAYNAK_ACIKLAMA}")
        print(f"Mevcut araç: {len(mevcut)} | Resmi hat: {len(hatlar)} | Eklenecek: {len(plan)}")
        for satir in plan[:10]:
            print(f"  + {satir['Plaka']}  {satir['HatKodu']}")
        if len(plan) > 10:
            print(f"  ... ve {len(plan) - 10} araç daha")

        if args.dry_run or not plan:
            conn.rollback()
            return 0

        for satir in plan:
            cursor.execute(
                "INSERT INTO Otobusler (Plaka, HatKodu) VALUES (?, ?)",
                satir["Plaka"],
                satir["HatKodu"],
            )
        conn.commit()
        print(f"Tamam: {len(plan)} entegre araç eklendi.")
        return 0
    except pyodbc.Error as e:
        conn.rollback()
        print(f"Hata: Veritabanı işlemi başarısız: {e}", file=sys.stderr)
        return 1
    finally:
        conn.close()


if __name__ == "__main__":
    raise SystemExit(main())
