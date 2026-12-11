"""CTkImage yeniden kullanımıyla TclError üretilip üretilmediğini test eder."""

import logging
import tkinter as tk

import customtkinter as ctk
import numpy as np
from PIL import Image

logging.basicConfig(level=logging.INFO)

root = ctk.CTk()
root.withdraw()
etiket = ctk.CTkLabel(root, text="", width=320, height=180)
etiket.pack()
imaj = ctk.CTkImage(
    light_image=Image.new("RGB", (320, 180), "black"),
    dark_image=Image.new("RGB", (320, 180), "black"),
    size=(320, 180),
)
etiket.configure(image=imaj)

hatalar = 0
for i in range(100):
    dizi = np.zeros((180, 320, 3), dtype=np.uint8)
    dizi[:, :, 1] = 200 if i % 2 else 0
    yeni = Image.fromarray(dizi)
    try:
        imaj.configure(light_image=yeni, dark_image=yeni)
        root.update()
    except tk.TclError as exc:
        hatalar += 1
        if hatalar < 3:
            print("HATA:", exc)

print(f"tek_ctkimage_tclerror={hatalar}")
root.destroy()
