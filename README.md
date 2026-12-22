# Samsun Ulaşım — Engelli Yolcu Tespit ve Rampa Uyarı Sistemi

Otobüs durağındaki kamera görüntüsünü YOLO tabanlı nesne tespiti ile analiz eden; tekerlekli sandalye veya engelli aracı tespit ettiğinde şoför ekranına canlı uyarı gönderen, şoför onayıyla rampa akışını başlatan ve tüm işlemleri kayıt altına alan uçtan uca bir prototip.

> **Not:** Bu sürümde rampa açılışı yazılımsal simülasyondur. Fiziksel rampa donanımı ve kimlik doğrulama kapsam dışıdır; tespit → bildirim → onay → kayıt zinciri yazılım tarafında çalışır.

## Öne Çıkanlar

- **YOLOv8 tespit zinciri:** Sınıf filtresi, güven eşiği, geometrik/alan filtresi ve ardışık kare doğrulaması.
- **Canlı şoför uyarısı:** Web şoför ekranı (`/sofor`) ve Windows masaüstü kiosk uygulaması.
- **Merkez paneli:** Canlı izleme, test, raporlama ve Simülasyon Merkezi (`/`, `/rapor`, `/simulasyon`).
- **Simülasyon Merkezi:** Kamera olmadan tespit → şoför onayı → sanal rampa → rapor akışını uçtan uca çalıştırır.
- **Gerçek hat verisi:** SAMULAŞ hat/güzergâh ve kalkış saati verisi ile entegrasyon.
- **Denetlenebilir kayıtlar:** Gerçek ve simülasyon tespitleri ayrıştırılır (`Kaynak` alanı), raporlanabilir.

Ayrıntılı mimari, karar zinciri ve sınırlamalar için [UYGULAMA_TANITIMI.md](UYGULAMA_TANITIMI.md).

## Mimari

| Bileşen | Teknoloji | Görev |
|---|---|---|
| Tespit istemcisi | Python, Ultralytics YOLO, OpenCV | Kamera/video karesini analiz eder, doğrulanmış tespiti API'ye iletir |
| Backend / API | FastAPI, Uvicorn, pyodbc | Kayıt, onay, SSE canlı olaylar, raporlar, sayfa sunumu |
| Veritabanı | Microsoft SQL Server (SQLEXPRESS) | Durak, otobüs, tespit ve simülasyon kayıtları |
| Web arayüzleri | HTML, CSS, JavaScript | Kontrol paneli, şoför onayı, raporlar, simülasyon |
| Masaüstü kiosk | CustomTkinter, VLC (opsiyonel) | Tam ekran şoför onay ekranı ve kamera/video önizleme |

## Hızlı Başlangıç

### Gereksinimler

- Python 3.12
- Microsoft SQL Server (SQLEXPRESS)
- ODBC Driver 17 for SQL Server

### Kurulum

```bash
pip install -r backend/requirements.txt
```

Masaüstü kiosk için:

```bash
pip install -r masaustu/requirements.txt
```

### Veritabanı

SQL Server üzerinde `SamsunRampaOtomasyonDB` veritabanını hazırlayın ve migration dosyalarını çalıştırın:

```bash
sqlcmd -S .\SQLEXPRESS -d SamsunRampaOtomasyonDB -i backend\migrations\001_rampa_onay.sql
sqlcmd -S .\SQLEXPRESS -d SamsunRampaOtomasyonDB -i backend\migrations\002_simulasyon.sql
sqlcmd -S .\SQLEXPRESS -d SamsunRampaOtomasyonDB -b -i backend\migrations\003_test_kaynaklari.sql
```

002 uygulanmışsa yalnızca 003 gerekir. Bu işlem mevcut satırları değiştirmeden
`Kaynak` kısıtını genişletir. Geçmişte kamera kaydı olarak girilen testler otomatik ayrıştırılmaz.

- 1 kamera, 2 simülasyon merkezi, 3 manuel test, 4 video testi.
- `/api/tespit` için varsayılan kaynak 1. Kaynak 2 sadece simülasyon üzerinden oluşturulur.
- Güven değeri 0–1 aralığında oran, 1 üzerindeyse yüzde kabul edilir. 1 tam güven demektir.
- Varsayılan kamera eşiği %80. `KAMERA_VIDEO_SUNUM.bat` video seçiliyken ve `MIN_GUVEN` tanımsızken %75 kullanır.
- `bekleyen=true` açık kayıtları son 10 sınırı olmadan döndürür. Ekranlar kaçan bildirimleri telafi etmek için 10 saniyede bir yenilenir.

Varsayılan bağlantı `backend/database.py` içindeki `DB_CONNECTION_STRING` ortam değişkeni ile değiştirilebilir.

### Çalıştırma

Backend:

```bash
python -m uvicorn main:app --app-dir backend --host 127.0.0.1 --port 8000
```

Arayüzler:

- Merkez panel: `http://127.0.0.1:8000/`
- Şoför onay ekranı: `http://127.0.0.1:8000/sofor`
- Raporlar: `http://127.0.0.1:8000/rapor`
- Simülasyon Merkezi: `http://127.0.0.1:8000/simulasyon`
- API dokümantasyonu: `http://127.0.0.1:8000/docs`

YOLO istemcisi (kamera):

```bash
python yolo/kamera_istemci.py --durak 25
```

`--durak`, tespitin kaydedileceği durağı seçer; verilmezse `DURAK_ID` ortam
değişkeni, o da yoksa `4` (Canik Belediyesi) kullanılır. Durak listesini görmek
için:

```bash
python yolo/kamera_istemci.py --duraklar
```

Windows'ta `DURAKLAR.bat` aynı listeyi açar. Sesli uyarı, tespitin kaydedildiği
durağın adını söyler. Test modu:

```bash
python yolo/kamera_istemci.py --test --durak 25
```

Masaüstü kiosk:

```bash
python masaustu/sofor_masaustu.py
```

Sunumda web panelindeki **Hedef Durak** ile masaüstündeki **Durak** seçimi
ortaktır. İki ekrandan biri değiştirildiğinde diğeri kısa süre içinde güncellenir;
video tespitinden önce durak seçilmelidir. Ses, oluşan tespit kaydındaki durağı
okur. Ortak seçim sunucu yeniden başlatıldığında sıfırlanır.

## API Özeti

| Method | Endpoint | Açıklama |
|---|---|---|
| GET | `/api/son-tespitler` | Son tespit kayıtları (`kaynak=tumu/gercek/simulasyon/manuel/video`) |
| POST | `/api/tespit` | YOLO tespit kaydı oluşturur (SSE olayı `DurakAdi` ve `Plaka` taşır) |
| POST | `/api/rampa-onay` | Şoför onay/red işlemini kaydeder |
| GET | `/api/olaylar` | SSE canlı olay akışı |
| GET | `/api/istatistikler` | Özet istatistikler |
| GET | `/api/samulas-hatlar` | SAMULAŞ hat/güzergâh verisi |
| POST | `/api/simulasyon/baslat` | Simülasyon başlatır |
| GET | `/api/simulasyon/durum/{id}` | Simülasyon durumunu döner |
| POST | `/api/simulasyon/iptal/{id}` | Simülasyonu iptal eder |

## Testler

```bash
pip install -r backend/requirements-dev.txt
python -m pytest -q tests
node --test tests/arayuz.test.cjs
```

Testler sahte veritabanı bağlantısı kullanır; gerçek SQL Server'a yazmaz.

## Proje Yapısı

```text
backend/    FastAPI uygulaması, migration'lar, web arayüzleri
yolo/       YOLO istemcisi, filtreler, eğitim/karşılaştırma araçları
masaustu/   Windows kiosk şoför ekranı
scripts/    Doğrulama ve tanı betikleri
tests/      Python ve arayüz testleri
best.pt     Aktif YOLO model ağırlığı
```

Eğitim çıktıları (`yolo/runs/`), yedek model ağırlıkları, yerel loglar ve veri seti `.gitignore` ile hariç tutulur.

## Veri Seti ve Lisanslar

Model, açık lisanslı görsel setleriyle eğitildi: wheelchair-stroller (CC BY 4.0), shopping-cart (CC BY 4.0), mobility-scooter (Public Domain), walker (CC BY 4.0). SAMULAŞ hat/güzergâh verisi kurumun açık API'sinden alınır.

Web fontları `backend/static/fonts/` içinde yereldir: Plus Jakarta Sans ve
JetBrains Mono SIL Open Font License, Material Icons Round Apache License 2.0
ile dağıtılır. Lisans metinleri aynı klasördedir.

## Kapsam ve Sınırlar

- Fiziksel rampa donanımı yoktur; rampa hareketi simüle edilir.
- Kimlik doğrulama/rol yönetimi demo kapsamı dışıdır.
- Sistem tek süreç / tek worker varsayımıyla çalışır (SSE + arka plan görevleri).
- Gerçek saha kullanımı için donanım entegrasyonu, kimlik doğrulama ve operasyonel gözlemlenebilirlik eklenmelidir.
