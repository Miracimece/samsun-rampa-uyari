"""Kamera önizlemesindeki CTkImage yaşam döngüsü regresyon testi.

Eski desen: her karede yeni CTkImage, eski referans hemen bırakılır.
Yeni desen: eski referans, etiket yeni görsele bağlanana kadar canlı tutulur.
"""

from __future__ import annotations

import gc

import customtkinter as ctk
import tkinter as tk
from PIL import Image

KARE = 300
GORSEL = Image.new("RGB", (320, 180), "gray")


def eski_desen() -> str:
    root = ctk.CTk()
    root.withdraw()
    etiket = ctk.CTkLabel(root, text="bekleniyor", width=320, height=180)
    etiket.pack()
    imaj: ctk.CTkImage | None = None
    try:
        for i in range(KARE):
            kare = Image.new("RGB", (320, 180), (i % 255, 60, 90))
            imaj = ctk.CTkImage(
                light_image=kare, dark_image=kare, size=(320, 180)
            )
            etiket.configure(image=imaj, text="")
            gc.collect()  # eski CTkImage burada silinir, etiket hâlâ ona bağlıdır
            root.update()
        return "TclError ÜRETMEDİ (beklenmedi)"
    except tk.TclError as exc:
        return f"TclError üretildi (beklenen): {exc}"
    finally:
        root.destroy()


def yeni_desen() -> str:
    root = ctk.CTk()
    root.withdraw()
    etiket = ctk.CTkLabel(root, text="bekleniyor", width=320, height=180)
    etiket.pack()
    imaj: ctk.CTkImage | None = None
    try:
        for _ in range(KARE):
            onceki = imaj
            imaj = ctk.CTkImage(
                light_image=GORSEL, dark_image=GORSEL, size=(320, 180)
            )
            etiket.configure(image=imaj, text="")
            del onceki
            gc.collect()
            root.update()
        onceki = imaj
        etiket.configure(image=None, text="Kamera görüntüsü alınamadı")
        imaj = None
        del onceki
        gc.collect()
        root.update()
        return f"{KARE} kare + hata durumu tamam, TclError yok"
    except tk.TclError as exc:
        return f"TclError ÜRETTİ (beklenmedi): {exc}"
    finally:
        root.destroy()


if __name__ == "__main__":
    print("eski desen ->", eski_desen())
    print("yeni desen ->", yeni_desen())
