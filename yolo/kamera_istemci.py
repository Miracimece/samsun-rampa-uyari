import os
import re
import sys
import time
from collections.abc import Mapping, Sequence

import cv2
import requests
from ultralytics import YOLO

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
OLASI_YOLLAR = [
    os.path.join(BASE_DIR, "best.pt"),
    os.path.join(BASE_DIR, "..", "best.pt"),
    "best.pt",
]
MODEL_YOLU = os.getenv("YOLO_MODEL") or next(
    (yol for yol in OLASI_YOLLAR if os.path.exists(yol)), "best.pt"
)

API_URL = os.getenv("API_URL", "http://127.0.0.1:8000/api/tespit")
VARSAYILAN_DURAK_ID = 4
VARSAYILAN_OTOBUS_ID = 1
DURAK_ID = int(os.getenv("DURAK_ID", str(VARSAYILAN_DURAK_ID)))
OTOBUS_ID = int(os.getenv("OTOBUS_ID", str(VARSAYILAN_OTOBUS_ID)))


def _arg_degeri(argv: list[str], ad: str) -> str | None:
    """`--ad deger` biçimindeki seçeneğin değerini döndürür."""
    if ad not in argv:
        return None
    indeks = argv.index(ad)
    if indeks + 1 >= len(argv):
        raise SystemExit(f"[HATA] {ad} için bir değer verin.")
    return argv[indeks + 1]


def durak_otobus_coz(argv: list[str] | None = None) -> tuple[int, int]:
    """Durak/otobüs kimliğini çözer: komut satırı > ortam değişkeni > varsayılan.

    Sesli uyarının doğru durağı söyleyebilmesi için her tespit, gerçekten
    seçilen durağın kimliğiyle gönderilmelidir.
    """
    argv = list(sys.argv[1:] if argv is None else argv)
    durak = _arg_degeri(argv, "--durak")
    otobus = _arg_degeri(argv, "--otobus")
    try:
        durak_id = (
            int(durak)
            if durak is not None
            else int(os.getenv("DURAK_ID", str(VARSAYILAN_DURAK_ID)))
        )
        otobus_id = (
            int(otobus)
            if otobus is not None
            else int(os.getenv("OTOBUS_ID", str(VARSAYILAN_OTOBUS_ID)))
        )
    except ValueError as hata:
        raise SystemExit(f"[HATA] Durak/otobüs kimliği sayı olmalı: {hata}") from hata
    if durak_id <= 0 or otobus_id <= 0:
        raise SystemExit("[HATA] Durak ve otobüs kimliği 0'dan büyük olmalı.")
    return durak_id, otobus_id


def _api_kok() -> str:
    """API_URL'den sunucu kökünü üretir (örn. http://127.0.0.1:8000)."""
    return API_URL.rsplit("/api/", 1)[0]


def durak_adi_getir(durak_id: int) -> str:
    """Seçili durağın adını API'den alır; ulaşılamazsa boş döner."""
    try:
        cevap = requests.get(_api_kok() + "/api/duraklar", timeout=3)
        cevap.raise_for_status()
        for durak in cevap.json():
            if int(durak.get("DurakID", -1)) == int(durak_id):
                return str(durak.get("DurakAdi", ""))
    except (requests.RequestException, ValueError, TypeError):
        pass
    return ""


def duraklari_yazdir() -> None:
    """Kullanıcının doğru durak kimliğini seçebilmesi için listeyi basar."""
    try:
        cevap = requests.get(_api_kok() + "/api/duraklar", timeout=5)
        cevap.raise_for_status()
    except requests.RequestException as e:
        print(f"[HATA] Durak listesi alınamadı: {e}")
        raise SystemExit(1) from e
    print("Duraklar (ID — Ad — İlçe):")
    for durak in cevap.json():
        ilce = durak.get("KonumIlce")
        ek = f"  ({ilce})" if ilce else ""
        print(f"{int(durak['DurakID']):>4}  {durak.get('DurakAdi', '')}{ek}")
# Karar zinciri tek kaynakta tutulur; backend simülasyonu da aynı filtreleri kullanır.
# Script olarak doğrudan çalıştırıldığında `yolo` paketi sys.path'te olmayabilir.
try:
    from .filtreler import (  # noqa: F401
        ARDISIK_KARE_ESIGI,
        BEKLEME_SANIYE,
        DIGER_MAX_EN_BOY,
        DIGER_MIN_EN_BOY,
        KABUL_EDILEN_ADLAR,
        KATI_GEOMETRI_ADLAR,
        MAX_ALAN_ORANI,
        MAX_EN_BOY,
        MIN_ALAN_ORANI,
        MIN_EN_BOY,
        MIN_GUVEN,
        MODEL_CONF,
        RED_EDILEN_ADLAR,
        _sinif_ciftleri,
        guven_gecerli_mi,
        kabul_edilen_sinifler,
        kati_geometri_sinifler,
        kutu_cizilecek_mi,
        kutu_gecerli_mi,
        red_edilen_sinifler,
        sinif_adi_normal,
    )
except ImportError:  # `py -3.12 yolo/kamera_istemci.py` doğrudan çalıştırma
    from filtreler import (  # type: ignore[no-redef]  # noqa: F401
        ARDISIK_KARE_ESIGI,
        BEKLEME_SANIYE,
        DIGER_MAX_EN_BOY,
        DIGER_MIN_EN_BOY,
        KABUL_EDILEN_ADLAR,
        KATI_GEOMETRI_ADLAR,
        MAX_ALAN_ORANI,
        MAX_EN_BOY,
        MIN_ALAN_ORANI,
        MIN_EN_BOY,
        MIN_GUVEN,
        MODEL_CONF,
        RED_EDILEN_ADLAR,
        _sinif_ciftleri,
        guven_gecerli_mi,
        kabul_edilen_sinifler,
        kati_geometri_sinifler,
        kutu_cizilecek_mi,
        kutu_gecerli_mi,
        red_edilen_sinifler,
        sinif_adi_normal,
    )


def test_istegi_gonder():
    print(f"\n[TEST MODU] API'ye test tespiti gönderiliyor -> {API_URL}")
    try:
        veri = {
            "DurakID": DURAK_ID,
            "OtobusID": OTOBUS_ID,
            "YoloGuvenSkoru": 0.94, "Kaynak": 3,
        }
        cevap = requests.post(API_URL, json=veri, timeout=5)
        print(f"[TEST MODU] Durum Kodu: {cevap.status_code}")
        print(f"[TEST MODU] Yanıt: {cevap.json()}")
        if cevap.status_code == 201:
            print(">>> Test Başarılı! Tespit kaydı eklendi; şoför onayı bekleniyor.")
    except requests.RequestException as e:
        print(f"[HATA] API'ye ulaşılamadı: {e}")


def gorselden_test(gorsel_yolu):
    """Gerçek bir görseli kamera karesi gibi işler ve aynı doğrulama zincirini uygular."""
    print(f"\n[GÖRSEL MODU] {gorsel_yolu}")
    if not os.path.exists(gorsel_yolu):
        print(f"[HATA] Görsel bulunamadı: {gorsel_yolu}")
        return False

    kare = cv2.imread(gorsel_yolu)
    if kare is None:
        print("[HATA] Görsel okunamadı.")
        return False

    if not os.path.exists(MODEL_YOLU):
        print(f"[HATA] Model dosyası bulunamadı: {MODEL_YOLU}")
        return False

    model = YOLO(MODEL_YOLU)
    kabul_idleri = kabul_edilen_sinifler(model.names)
    kati_idleri = kati_geometri_sinifler(model.names)
    frame_h, frame_w = kare.shape[:2]
    print(f"[BİLGİ] Görsel boyutu: {frame_w}x{frame_h}")
    print(f"[BİLGİ] Model sınıfları: {model.names}")
    print(f"[BİLGİ] Kabul edilen sınıflar: {sorted(kabul_idleri)}")
    print(f"[BİLGİ] Karar eşiği: %{MIN_GUVEN*100:.0f}")
    if not kabul_idleri:
        print("[HATA] Modelde tanınan engelli aracı sınıfı yok; API'ye bildirim gönderilmedi.")
        return False

    ardisik = 0
    en_yuksek = 0.0
    for kare_no in range(ARDISIK_KARE_ESIGI):
        sonuc = model(kare, conf=MODEL_CONF, verbose=False)[0]
        guvenler = []
        for box in sonuc.boxes:
            sinif_id = int(box.cls[0])
            guven = float(box.conf[0])
            if sinif_id not in kabul_idleri:
                continue
            gecerli, sebep = kutu_gecerli_mi(box, frame_w, frame_h, sinif_id in kati_idleri)
            if not guven_gecerli_mi(guven):
                sebep = f"Dusuk guven (%{guven*100:.0f})"
            if kare_no == 0:
                print(f"[ELEME] {sebep} -> %{guven*100:.1f}")
            if guven_gecerli_mi(guven) and gecerli:
                guvenler.append(guven)
        ardisik = ardisik + 1 if guvenler else 0
        if guvenler:
            en_yuksek = max(en_yuksek, max(guvenler))
        print(f"[KARE {kare_no + 1}/{ARDISIK_KARE_ESIGI}] kutu={len(sonuc.boxes)} gecerli={len(guvenler)}")

    if ardisik < ARDISIK_KARE_ESIGI:
        print("[SONUÇ] Görselde doğrulanmış engelli aracı tespit edilemedi; API'ye bildirim gönderilmedi.")
        return False

    print(f"[TESPİT] Onaylandı. Güven: %{en_yuksek * 100:.1f}")
    try:
        cevap = requests.post(
            API_URL,
            json={
                "DurakID": DURAK_ID,
                "OtobusID": OTOBUS_ID,
                "YoloGuvenSkoru": round(en_yuksek, 4), "Kaynak": 4,
            },
            timeout=5,
        )
        print(f"[BİLDİRİM] API Yanıtı ({cevap.status_code}): {cevap.json()}")
        return cevap.status_code == 201
    except requests.RequestException as e:
        print(f"[HATA] API'ye ulaşılamadı: {e}")
        return False


def main():
    global DURAK_ID, OTOBUS_ID
    if "--duraklar" in sys.argv:
        duraklari_yazdir()
        return

    # Her tespit doğru durağa yazılsın: --durak > DURAK_ID > 4.
    DURAK_ID, OTOBUS_ID = durak_otobus_coz(sys.argv[1:])
    durak_adi = durak_adi_getir(DURAK_ID)
    durak_etiketi = durak_adi or f"Durak {DURAK_ID}"

    if "--test" in sys.argv:
        test_istegi_gonder()
        return

    if "--gorsel" in sys.argv:
        idx = sys.argv.index("--gorsel")
        if idx + 1 >= len(sys.argv):
            print("[HATA] --gorsel için bir dosya yolu verin.")
            sys.exit(1)
        gorselden_test(sys.argv[idx + 1])
        return

    print("=" * 60)
    print("  TOPLU TAŞIMA ENGELLİ YOLCU TESPİT İSTEMCİSİ")
    print("=" * 60)
    print(f"Model Yolu       : {MODEL_YOLU}")
    print(f"API Adresi       : {API_URL}")
    print(f"Durak            : {DURAK_ID} — {durak_etiketi}")
    print(f"Otobüs ID        : {OTOBUS_ID}")
    print(f"Min. Güven       : %{MIN_GUVEN*100:.0f} (model öneri eşiği: %{MODEL_CONF*100:.0f})")
    print(f"Kutu alanı       : %{MIN_ALAN_ORANI*100:.1f}–%{MAX_ALAN_ORANI*100:.0f}")
    print(f"En/Boy sınırı    : sandalye {MIN_EN_BOY}–{MAX_EN_BOY}, diğer araç {DIGER_MIN_EN_BOY}–{DIGER_MAX_EN_BOY}")
    print(f"Ardışık Kare     : {ARDISIK_KARE_ESIGI} kare onay gerekli")
    print("-" * 60)

    if not os.path.exists(MODEL_YOLU):
        print(f"[HATA] Model dosyası ({MODEL_YOLU}) bulunamadı!")
        print("Lütfen best.pt dosyasının proje dizininde olduğundan emin olun.")
        sys.exit(1)

    print("Model yükleniyor...")
    model = YOLO(MODEL_YOLU)
    kabul_idleri = kabul_edilen_sinifler(model.names)
    kati_idleri = kati_geometri_sinifler(model.names)
    print(f"Model sınıfları: {model.names}")
    print(f"Kabul edilen sınıflar: {sorted(kabul_idleri)}")
    print(f"Red edilen sınıflar: {sorted(red_edilen_sinifler(model.names))}")
    if not kabul_idleri:
        print("[HATA] Modelde tanınan engelli aracı sınıfı yok.")
        sys.exit(1)

    dongu = False
    sadece_goruntu = "--sadece-goruntu" in sys.argv
    if sadece_goruntu:
        print("Sadece görüntü modu: API'ye tespit gönderilmez (kiosk açıkken kullanılır).")
    if "--video" in sys.argv:
        idx = sys.argv.index("--video")
        if idx + 1 >= len(sys.argv):
            print("[HATA] --video için bir video dosyası yolu verin.")
            sys.exit(1)
        video_yolu = sys.argv[idx + 1]
        if not os.path.exists(video_yolu):
            print(f"[HATA] Video bulunamadı: {video_yolu}")
            sys.exit(1)
        print(f"Video modu (YALNIZCA TEST): {video_yolu}")
        kamera = cv2.VideoCapture(video_yolu)
        kaynak_adi = "Video"
        dongu = "--dongu" in sys.argv
        if dongu:
            print("Tekrar modu: video bitince başa döner; çıkmak için 'q' tuşuna basın.")
    else:
        print("Kamera başlatılıyor (İndeks: 0)...")
        kamera = cv2.VideoCapture(0)
        kaynak_adi = "Kamera"

    if not kamera.isOpened():
        print(f"[UYARI] {kaynak_adi} açılamadı!")
        print("Fiziksel webcam bağlı olmayabilir veya başka bir uygulama tarafından kullanılıyor olabilir.")
        print("\nTest amaçlı API'ye tespit göndermek için:")
        print("  python yolo/kamera_istemci.py --test")
        sys.exit(1)

    frame_w = int(kamera.get(cv2.CAP_PROP_FRAME_WIDTH))
    frame_h = int(kamera.get(cv2.CAP_PROP_FRAME_HEIGHT))
    print(f"[BİLGİ] {kaynak_adi} çözünürlüğü: {frame_w}x{frame_h}")
    print(f"[BİLGİ] {kaynak_adi} aktif. Çıkmak için görüntü penceresinde 'q' tuşuna basın.\n")

    son_gonderim = 0.0
    ardisik_tespit_sayaci = 0
    toplam_tespit_sayisi = 0

    try:
        while True:
            ok, kare = kamera.read()
            if not ok:
                if "--video" in sys.argv and dongu:
                    # Aynı VideoCapture'ı sarar; son_gonderim/ardisik sayaçları korunur.
                    kamera.set(cv2.CAP_PROP_POS_FRAMES, 0)
                    continue
                if "--video" in sys.argv:
                    print("\n[BİTİŞ] Video sonuna gelindi.")
                else:
                    print("[UYARI] Kameradan kare okunamadı.")
                break

            sonuc = model(kare, conf=MODEL_CONF, verbose=False)[0]

            gosterim_kare = kare.copy()
            gecerli_guvenler = []
            elenen_sebepler = []
            en_yuksek_gecerli_skor = 0.0
            for box in sonuc.boxes:
                sinif_id = int(box.cls[0])
                guven = float(box.conf[0])
                if sinif_id not in kabul_idleri:
                    continue

                gecerli, sebep = kutu_gecerli_mi(box, frame_w, frame_h, sinif_id in kati_idleri)

                if kutu_cizilecek_mi(guven, gecerli):
                    gecerli_guvenler.append(guven)
                    if guven > en_yuksek_gecerli_skor:
                        en_yuksek_gecerli_skor = guven
                    x1, y1, x2, y2 = map(int, box.xyxy[0].tolist())
                    cv2.rectangle(gosterim_kare, (x1, y1), (x2, y2), (0, 255, 0), 2)
                    sinif_adi = model.names.get(sinif_id, "Engelli aracı") if isinstance(model.names, dict) else "Engelli aracı"
                    cv2.putText(gosterim_kare, f"{sinif_adi} %{guven*100:.0f}", (x1, max(y1 - 10, 20)),
                                cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 0), 2)
                else:
                    if not guven_gecerli_mi(guven):
                        sebep = f"Dusuk guven (%{guven*100:.0f})"
                    # İnsan/bebek arabası/market arabası ve elenen tespitlere kare çizilmez.
                    elenen_sebepler.append(sebep)

            if gecerli_guvenler:
                ardisik_tespit_sayaci += 1
            else:
                ardisik_tespit_sayaci = 0

            if ardisik_tespit_sayaci >= ARDISIK_KARE_ESIGI:
                en_yuksek_guven = max(gecerli_guvenler)
                simdi = time.time()
                if (simdi - son_gonderim) > BEKLEME_SANIYE:
                    toplam_tespit_sayisi += 1
                    print(f"\n[TESPİT #{toplam_tespit_sayisi}] Engelli aracı ONAYLANDI! "
                          f"Güven: %{en_yuksek_guven * 100:.1f} | Ardışık {ardisik_tespit_sayaci} kare")
                    # Cooldown, API yanıt vermese de işler; aksi halde her karede tekrar bildirim üretilir.
                    son_gonderim = simdi
                    ardisik_tespit_sayaci = 0
                    if sadece_goruntu:
                        print("[BİLGİ] Sadece görüntü modu; API'ye bildirim gönderilmedi.")
                    else:
                        try:
                            cevap = requests.post(
                                API_URL,
                                json={
                                    "DurakID": DURAK_ID,
                                    "OtobusID": OTOBUS_ID,
                                    "YoloGuvenSkoru": round(en_yuksek_guven, 4), "Kaynak": 4 if "--video" in sys.argv else 1,
                                },
                                timeout=5,
                            )
                            print(f"[BİLDİRİM] API Yanıtı ({cevap.status_code}): {cevap.json()}")
                        except requests.RequestException as e:
                            print(f"[HATA] API'ye ulaşılamadı: {e}")

            durum_renk = (0, 255, 0) if ardisik_tespit_sayaci == 0 else (0, 165, 255)
            if ardisik_tespit_sayaci >= ARDISIK_KARE_ESIGI:
                durum_renk = (0, 0, 255)

            durum_text = f"Onay: {ardisik_tespit_sayaci}/{ARDISIK_KARE_ESIGI} kare"
            skor_text = f"Gecerli Guven: %{en_yuksek_gecerli_skor*100:.1f} (Esik: %{MIN_GUVEN*100:.0f})"
            cv2.putText(gosterim_kare, durum_text, (10, 30),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.8, durum_renk, 2)
            cv2.putText(gosterim_kare, skor_text, (10, 60),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 0), 2)
            cv2.putText(gosterim_kare, f"Bildirim Sayisi: {toplam_tespit_sayisi}", (10, 90),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)
            # Ret gerekçesi yalnızca üstteki metin satırında görünür; kare çizilmez.
            elenen_text = f"Elenen: {len(elenen_sebepler)}"
            if elenen_sebepler:
                elenen_text += f" ({elenen_sebepler[0][:40]})"
            cv2.putText(gosterim_kare, elenen_text, (10, 120),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 140, 255), 2)

            cv2.imshow(f"Engelli Yolcu Tespit — {durak_etiketi} (Cikmak icin 'q')", gosterim_kare)
            if cv2.waitKey(1) & 0xFF == ord("q"):
                print("\nKullanıcı tarafından çıkış yapıldı.")
                break

    except KeyboardInterrupt:
        print("\nProgram durduruldu.")
    finally:
        kamera.release()
        cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
