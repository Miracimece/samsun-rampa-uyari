# Samsun Ulaşım — Engelli Yolcu Tespit ve Rampa Uyarı Sistemi

## Devir / Durum Notu

> **Bu belge kimin için?** Projeyi devralacak geliştirici veya yapay zekâ için.
> Tek başına okunduğunda; sistemin ne yaptığını, nasıl çalıştığını, nerede
> durduğunu, son düzeltmenin ne olduğunu ve sıradaki işin nereden
> başlayacağını anlatır.
>
> **Son güncelleme:** 14 Aralık 2026
> **Depo:** `https://github.com/Owlz3n/samsun-rampa-uyari` (public)
> **Dal:** `main`
> **Yerel proje kökü:** `C:\Users\MİRAÇ\Desktop\Kaynak Kodlar TEST`
> **Referans (eski) kopya:** `C:\Users\MİRAÇ\Desktop\Kaynak Kodlar`
> **Test durumu:** `py -3.12 -m pytest -q tests` → **90 passed**
> **Son doğrulanan commit (bu belgeden önce):** `b18ffc5 feat(masaustu): video sesi ve kameraya don kontrolleri`

---

## 0. Hızlı özet (TL;DR)

Bu proje; duraktaki kameradan gelen görüntüyü YOLO ile analiz eden, tekerlekli
sandalye / engelli aracı tespit ettiğinde şoför ekranına **canlı görsel + sesli
uyarı** gönderen ve şoför onayıyla **yazılımsal (sanal) rampa** akışını başlatan
uçtan uca bir prototiptir.

- **Gerçek olan:** YOLO modeli, kamera/video işleme, API, SQL Server kayıtları,
  SSE canlı olayları, iki şoför arayüzü, 97 durak ve 85 araçlık veri.
- **Simülasyon olan:** Fiziksel rampa hareketi. Hiçbir röle/motor sürülmez.
  "Rampa açıldı (simülasyon)." mesajı bilinçli olarak simülasyon olduğunu söyler.
- **Son düzeltilen hata:** Sesli uyarı her durakta "Canik Belediyesi" diyordu.
  Kök neden, gerçek kamera istemcisinin **her tespiti sabit `DurakID=4`** ile
  göndermesiydi. Artık `--durak` / `--otobus` / `DURAK_ID` / `OTOBUS_ID` ile
  durak seçilebiliyor; SSE `tespit` olayı da `DurakAdi` ve `Plaka` taşıyor.
- **Sıradaki iş:** İsteğe bağlı VoiceStudio sesini uygulamaya bağlamak, gerçek
  sahada durak bazlı doğrulama yapmak, auth ve çoklu worker ihtiyacını çözmek.

---

## 1. Amaç ve problem tanımı

Toplu taşımada tekerlekli sandalye kullanan bir yolcu durakta beklediğinde,
şoförün onu fark etmesi gerekir. Ancak:

- Şoför aynaya, trafiğe ve yolcuya aynı anda bakar; duraktaki yolcuyu
  kaçırabilir.
- Yolcunun rampa talebini ileteceği standart bir kanal yoktur.
- Hangi durakta kaç kez rampa ihtiyacı doğduğu kayıt altına alınmaz.

Sistem üç şeyi yapar:

1. **Tespit eder:** Kamera/video karesindeki engelli aracını YOLO ile bulur ve
   filtreden geçirir.
2. **Bildirir:** Şoförün web ekranına ve/veya masaüstü kioskuna canlı uyarı
   gönderir; 3 bip + Türkçe konuşma çalar.
3. **Kaydeder:** Şoförün onay/red kararını, güven skorunu, durağı ve aracı SQL
   Server'a yazar; raporlanabilir hâle getirir.

---

## 2. Sistem ne yapar, ne yapmaz?

### Yapar

- Webcam veya video dosyasını kare kare işler.
- 5 sınıflı YOLO modelinden yalnızca `tekerleklisandalye` ve `engelli_araci`
  sınıflarını kabul eder.
- Güven, geometri ve ardışık kare filtrelerini uygular.
- Doğrulanan tespiti `POST /api/tespit` ile kaydeder.
- Kaydı SSE (`/api/olaylar`) üzerinden açık ekranlara yayınlar.
- Şoför onayını `POST /api/rampa-onay` ile işler.
- Onay/red, güven skoru ve zaman bilgisini `TespitLoglari` tablosuna yazar.
- Simülasyon Merkezi ile kamera olmadan tüm zinciri çalıştırır.
- Gerçek ve simülasyon kayıtlarını `Kaynak` alanıyla ayırır.

### Yapmaz

- Fiziksel rampa donanımını hareket ettirmez.
- Kimlik doğrulama / rol kontrolü yapmaz (demo kapsamı dışı).
- Çoklu uvicorn worker'ında çalışacak şekilde tasarlanmamıştır (SSE ve arka plan
  görevleri bellek içidir).
- Gerçek SAMULAŞ plaka verisi yayınlanmadığı için 83 plaka **temsilî** üretir.
- Tespit sonucunu kesin doğru kabul etmez; şoför onayı olmadan rampa açmaz.

---

## 3. Mimari

### 3.1 Bileşenler

| # | Bileşen | Teknoloji | Görev |
|---|---|---|---|
| 1 | YOLO tespit istemcisi | Python, Ultralytics YOLO, OpenCV | Kamera/video karesini analiz eder, filtreler, API'ye gönderir |
| 2 | Backend / API | Python 3.12, FastAPI, Uvicorn, pyodbc | Kayıt, onay, SSE, rapor, sayfa sunumu |
| 3 | Veritabanı | Microsoft SQL Server (SQLEXPRESS) | Durak, otobüs, tespit, simülasyon kayıtları |
| 4 | Web arayüzleri | HTML + CSS + JavaScript | Panel, şoför ekranı, rapor, simülasyon |
| 5 | Masaüstü kiosk | CustomTkinter + VLC (opsiyonel) | Tam ekran şoför onayı, kamera/video önizleme, ses |

### 3.2 Süreçler ve portlar

- Backend: `http://127.0.0.1:8000`
- Varsayılan DB: `.\SQLEXPRESS` / `SamsunRampaOtomasyonDB`
- Masaüstü kiosk: ayrı Python süreci; API'yi HTTP ile kullanır.
- SSE: backend içinde bellek içi `asyncio.Queue` abonelikleri; tek süreç
  varsayımı vardır.

### 3.3 Bir tespitin yolculuğu

```text
Kamera / video karesi
        │
        ▼
YOLO modeli (best.pt, 5 sınıf)
        │ ham kutular
        ▼
Karar zinciri
  1) sınıf kabul/red
  2) güven >= %80
  3) geometri (insan silueti eleme)
  4) 5 ardışık doğrulanmış kare
        │ doğrulanmış tespit
        ▼
POST /api/tespit  { DurakID, OtobusID, YoloGuvenSkoru }
        │
        ▼
INSERT TespitLoglari (OnayDurumu=0, Kaynak=1)
        │
        ▼
SSE "tespit" olayı
  { LogID, DurakID, DurakAdi, OtobusID, Plaka, YoloGuvenSkoru }
        │
        ├──────────────► Web paneli (/)
        ├──────────────► Web şoför ekranı (/sofor)
        └──────────────► Masaüstü kiosk
                              │
                    3 bip + "Dikkat! <durak> durağında
                    engelli yolcu bekliyor..."
                              │
                        Şoför kararı
                       ┌──────┴──────┐
                     Evet           Hayır
                       │              │
              POST /api/rampa-onay  POST /api/rampa-onay
                 { Onay: true }      { Onay: false }
                       │              │
              OnayDurumu=1,        OnayDurumu=2,
              RampaAktifEdildi=1   RampaAktifEdildi=0
                       │              │
              SSE "onay" → "Rampa açıldı (simülasyon)."
```

> **Kritik:** Onay yalnızca şoför ekranındadır. Panelde onay butonu yoktur;
> bu bilinçli bir yetki ayrımıdır.

---

## 4. Ortam ve gereksinimler

| Gereksinim | Sürüm / not |
|---|---|
| Python | 3.12 (`py -3.12`) |
| SQL Server | SQLEXPRESS, `Trusted_Connection=yes` |
| ODBC | ODBC Driver 17 for SQL Server |
| Edge | Sesli konuşma için `speechSynthesis` (masaüstü) |
| VLC | Opsiyonel; yoksa video sesi çalmaz, uygulama çalışır |
| İşletim sistemi | Windows (proje Windows odaklı) |

### Python paketleri

`backend/requirements.txt`:

```text
fastapi
uvicorn[standard]
pyodbc
pydantic
requests
```

`masaustu/requirements.txt`:

```text
customtkinter==6.0.0
Pillow>=10
opencv-python>=4.8
```

`backend/requirements-dev.txt`:

```text
pytest
httpx
```

YOLO istemcisi için `ultralytics` ve `opencv-python` kurulu olmalıdır; bu
bağımlılıklar backend'in `requirements.txt` dosyasında yoktur (backend
`ultralytics`/`cv2` kullanmaz).

### Ortam değişkenleri

| Değişken | Varsayılan | Kullanıldığı yer | Açıklama |
|---|---|---|---|
| `DB_CONNECTION_STRING` | `.\\SQLEXPRESS / SamsunRampaOtomasyonDB / Trusted_Connection` | `backend/database.py` | DB bağlantısı |
| `API_URL` | `http://127.0.0.1:8000/api/tespit` | kamera istemcisi | Tespit POST adresi |
| `DURAK_ID` | `4` | kamera istemcisi | Durak kimliği (yeni) |
| `OTOBUS_ID` | `1` | kamera istemcisi | Araç kimliği (yeni) |
| `YOLO_MODEL` | `best.pt` | kamera istemcisi | Model ağırlığı |
| `MIN_GUVEN` | `0.80` | `yolo/filtreler.py` | Minimum güven |
| `ARDISIK_KARE_ESIGI` | `5` | `yolo/filtreler.py` | Ardışık kare sayısı |
| `BEKLEME_SANIYE` | `10` | kamera istemcisi | Aynı video için tekrar gönderim aralığı |
| `API_URL` | `http://127.0.0.1:8000` | masaüstü kiosk | API kökü |
| `RAMPA_BEKLEME_SANIYE` | `10` | masaüstü kiosk | Sonuç ekranı geri sayımı |
| `EDGE_PATH` | otomatik | masaüstü kiosk | Edge yolu |
| `SIM_TESPIT_GECIKMESI` | `0.6` sn | simülasyon | Tespit fazı |
| `SIM_DOGRULAMA_GECIKMESI` | `0.4` sn | simülasyon | Doğrulama fazı |
| `SIM_ZAMAN_ASIMI_SANIYE` | `60` sn | simülasyon | Onay bekleme |
| `SIM_RAMPA_ACILIS_SANIYE` | `1` sn | simülasyon | Rampa açılma |
| `SIM_RAMPA_ACIK_SANIYE` | `4` sn | simülasyon | Rampa açık kalma |
| `SIM_RAMPA_KAPANIS_SANIYE` | `1` sn | simülasyon | Rampa kapanma |

> **Not:** `SIM_*` süreleri yalnızca simülasyon oturumunu etkiler. Gerçek
> tespit akışında rampa diye bir fiziksel hareket yoktur.

---

## 5. Dosya haritası (ne nerede?)

### 5.1 Kök

| Dosya | Görev |
|---|---|
| `README.md` | Kısa özet, hızlı başlangıç, API tablosu |
| `UYGULAMA_TANITIMI.md` | Sunum odaklı ayrıntılı tanıtım |
| `DEVIR_NOTU.md` | Bu devir belgesi |
| `BASLAT_BACKEND.bat` | Backend'i 8000'de başlatır |
| `BASLAT_MASAUSTU.bat` | Masaüstü kiosku başlatır |
| `MASAUSTU_VIDEO.bat` | Kiosku video yolu ile başlatır |
| `KAMERA_TESTI.bat` | Canlı kamera + durak seçimi |
| `VIDEO_TESTI.bat` | Video dosyası + durak seçimi |
| `KAMERA_VIDEO_SUNUM.bat` | Sunum videosu, döngü + durak seçimi |
| `DURAKLAR.bat` | Durak listesini API'den yazdırır (yeni) |
| `best.pt` | Aktif YOLO model ağırlığı (5.4 MB) |

### 5.2 `backend/`

| Dosya | Görev |
|---|---|
| `main.py` | FastAPI rotaları, `/api/tespit`, `/api/rampa-onay`, SSE, istatistik |
| `database.py` | `DB_CONNECTION_STRING`, `baglanti_olustur`, `get_db` |
| `schemas.py` | Pydantic istek/cevap modelleri, `UYARI_SIMULASYON` |
| `olay_bus.py` | Genel SSE olay veriyolu (`tespit`, `onay`) |
| `simulation_repository.py` | Simülasyonun tüm parametreli SQL'i |
| `simulation/engine.py` | Oturum durum akışı, `Ayarlar`, `Motor` |
| `simulation/manager.py` | Oturum kayıt defteri, başlat/iptal/kurtarma, SSE köprüsü |
| `simulation/state_machine.py` | İzin verilen durum geçişleri |
| `simulation/scenarios.py` | Hazır senaryo(lar) |
| `simulation/detection_service.py` | Senaryo doğrulama, YOLO eşikleriyle aynı karar |
| `simulation/events.py` | Oturuma özel SSE + `Last-Event-ID` replay |
| `simulation/ramp_service.py` | Rampa faz metinleri (donanım yok) |
| `routers/simulation_router.py` | 6 simülasyon endpoint'i + senaryolar |
| `migrations/001_rampa_onay.sql` | Onay kolonları (idempotent) |
| `migrations/002_simulasyon.sql` | `Kaynak`, simülasyon tabloları, indeksler (idempotent) |
| `panel.html` | Merkez panel: canlı liste, hatlar, test formu, sesli uyarı |
| `sofor.html` | Web şoför onay ekranı; SSE ile talep gösterimi |
| `rapor.html` | Günlük/durak bazlı istatistik |
| `simulasyon.html` | Simülasyon Merkezi |
| `filo.py` | SAMULAŞ hat çekimi + temsilî plaka üretimi |
| `filo_yenile.py` | Idempotent filo güncelleme CLI'si |
| `veriler/samulas_hatlar.json` | 83 resmî hattın yerel snapshot'ı |

### 5.3 `yolo/`

| Dosya | Görev |
|---|---|
| `kamera_istemci.py` | Kamera/video döngüsü, filtreler, API POST, `--durak` |
| `filtreler.py` | Ortak karar zinciri: sınıf, güven, geometri |
| `egitim_cpu.py` | CPU eğitim betiği |
| `egitim_v2_ozet.json` | 25 epoch eğitim metrikleri |
| `egitim_cok_sinif_ozet.json` | Çok sınıflı eğitim özeti |
| `veri_seti_olustur.py` / `_v2.py` | Veri seti hazırlama |
| `model_karsilastir.py` | Model karşılaştırma |
| `yolo_egitim_colab.ipynb` | Colab eğitim defteri |
| `veri_iki_sinif.yaml` | Veri seti tanımı |

### 5.4 `masaustu/`

| Dosya | Görev |
|---|---|
| `sofor_masaustu.py` | Tam ekran kiosk: onay, kamera/video, ses, SSE |
| `ses.html` | Edge `speechSynthesis` köprüsü (`tr-TR`, `rate=0.95`) |
| `video_ses.py` | VLC ile video sesi |
| `README.md` | Kiosk tasarım ve davranış notları |

### 5.5 `tests/` ve `scripts/`

| Dosya | Test sayısı / görev |
|---|---|
| `tests/conftest.py` | Sahte pyodbc bağlantısı; gerçek DB'ye yazmaz |
| `tests/test_api.py` | 16 |
| `tests/test_filo.py` | 8 |
| `tests/test_kamera_durak.py` | 6 (yeni) |
| `tests/test_masaustu.py` | 19 |
| `tests/test_olay_bus.py` | 2 |
| `tests/test_sim_repository.py` | 6 |
| `tests/test_simulasyon.py` | 12 |
| `tests/test_video_ses.py` | 8 |
| `tests/test_yolo_filtre.py` | 13 |
| **Toplam** | **90** |
| `scripts/` | Elle çalıştırılan doğrulama/tanı betikleri |

---

## 6. Veritabanı

### 6.1 Bağlantı

`backend/database.py` içindeki varsayılan:

```text
DRIVER={ODBC Driver 17 for SQL Server};
SERVER=.\SQLEXPRESS;
DATABASE=SamsunRampaOtomasyonDB;
Trusted_Connection=yes;
```

`DB_CONNECTION_STRING` ile değiştirilebilir. `get_db()` istek ömrüne bağlı
bağlantı açar; SSE ve uzun süren simülasyon görevleri `baglanti_olustur()` ile
kendi bağlantısını açar.

### 6.2 Tablolar

#### `Duraklar`

| Kolon | Tip | Not |
|---|---|---|
| `DurakID` | int, PK | Gerçek DB'de 97 durak |
| `DurakAdi` | nvarchar | Örn. `Canik Belediyesi` |
| `KonumIlce` | nvarchar | İlçe |
| `Koordinat` | nvarchar | Opsiyonel |

#### `Otobusler`

| Kolon | Tip | Not |
|---|---|---|
| `OtobusID` | int, PK | Gerçek DB'de 85 araç |
| `Plaka` | nvarchar | 2 gerçek + 83 temsilî |
| `HatKodu` | nvarchar | Hat kodu |

#### `TespitLoglari`

| Kolon | Tip | Not |
|---|---|---|
| `LogID` | int, PK identity | |
| `DurakID` | int, FK → `Duraklar` | |
| `OtobusID` | int, FK → `Otobusler` | |
| `TespitZamani` | datetime | `GETDATE()` |
| `YoloGuvenSkoru` | decimal | 0–100 aralığında saklanır |
| `RampaAktifEdildi` | bit | Onayda 1, rette 0 |
| `OnayDurumu` | tinyint | `0` bekliyor, `1` onay, `2` ret |
| `OnayZamani` | datetime2 | Onay/red zamanı |
| `Kaynak` | tinyint | `1` gerçek YOLO, `2` simülasyon |

#### `SimulasyonOturumlari`

| Kolon | Tip | Not |
|---|---|---|
| `SimulasyonID` | int, PK identity | |
| `OturumKodu` | uniqueidentifier | UUID |
| `SenaryoKodu` | nvarchar(50) | |
| `SinifAdi` | nvarchar(50) | |
| `DurakID` | int, FK | |
| `OtobusID` | int, FK | |
| `GuvenSkoru` | decimal(5,4) | 0–1 |
| `Durum` | nvarchar(30) | CHECK ile 13 durum |
| `LogID` | int, FK → `TespitLoglari` | |
| `Aktif` | bit | Terminalde 0 |
| `Aciklama` | nvarchar(500) | |
| `IdempotencyKey` | nvarchar(100) | Filtreli unique |
| `BaslamaZamani` | datetime2 | |
| `SonDegisimZamani` | datetime2 | |
| `TamamlanmaZamani` | datetime2 | |

#### `SimulasyonOlaylari`

| Kolon | Tip | Not |
|---|---|---|
| `OlayID` | bigint, PK identity | SSE replay anahtarı |
| `SimulasyonID` | int, FK | |
| `OlayTuru` | nvarchar(50) | `STATE_CHANGE`, `OLUSTURULDU`, `IPTAL`, `KURTARMA`, `HATA` |
| `OncekiDurum` / `YeniDurum` | nvarchar(30) | |
| `Detay` | nvarchar(1000) | JSON/metin |
| `OlayZamani` | datetime2 | |

### 6.3 Migration'lar

```bat
sqlcmd -S .\SQLEXPRESS -d SamsunRampaOtomasyonDB -i backend\migrations\001_rampa_onay.sql
sqlcmd -S .\SQLEXPRESS -d SamsunRampaOtomasyonDB -i backend\migrations\002_simulasyon.sql
```

- `001`: `OnayDurumu` ve `OnayZamani` kolonlarını ekler; eski `RampaAktifEdildi=1`
  kayıtlarını `OnayDurumu=1` yapar.
- `002`: `Kaynak` kolonu, `SimulasyonOturumlari`, `SimulasyonOlaylari`,
  CHECK constraint'ler ve filtreli unique indeksler ekler.
- İkisi de **idempotent** ve **yıkıcı değildir**; tekrar çalıştırılabilir.

### 6.4 Filtreli unique indeksler

- `UX_Simulasyon_Aktif_Otobus` → aynı araçta ikinci **aktif** oturum DB'de
  engellenir (`WHERE Aktif = 1`).
- `UX_Simulasyon_Idempotency` → aynı `IdempotencyKey` ikinci oturum üretmez
  (`WHERE IdempotencyKey IS NOT NULL`).

### 6.5 Mevcut veri durumu (14.12.2026)

| Öğe | Değer |
|---|---|
| Durak sayısı | 97 |
| Otobüs sayısı | 85 |
| Toplam tespit logu | 137 |
| Gerçek (`Kaynak=1`) | 128 |
| Simülasyon (`Kaynak=2`) | 9 |
| En yoğun durak | `DurakID=4` (Canik Belediyesi), 86 kayıt |
| Diğer yoğun | `DurakID=1` (22), `DurakID=83` (20) |

> `DurakID=4` yoğunluğu, düzeltilen "her tespit Canik'e yazılıyor" hatasının
> tarihsel izidir. Eski kayıtlar **silinmedi**; denetim izi korunur. Yeni
> tespitler seçilen durağa yazılır.

Simülasyon oturumları `SimulasyonID=2…10` aralığında; `COMPLETED`,
`CANCELLED`, `TIMEOUT` örnekleri mevcut. Canlı doğrulama kayıtlarından
`LogID=143` (gerçek, Durak 25) iş bitince silindi; `LogID=130/131` simülasyon
kayıtları bilinçli olarak bırakıldı.

---

## 7. API sözleşmesi

Backend sürümü: **1.5.0**. Varsayılan adres: `http://127.0.0.1:8000`.
Otomatik dokümantasyon: `/docs`.

### 7.1 Sayfalar

| Metot | Yol | Görev |
|---|---|---|
| `GET` | `/` | Kontrol paneli (`panel.html`) |
| `GET` | `/sofor` | Şoför onay ekranı (`sofor.html`) |
| `GET` | `/rapor` | Rapor/istatistik (`rapor.html`) |
| `GET` | `/simulasyon` | Simülasyon Merkezi (`simulasyon.html`) |
| `GET` | `/hatlar` | `/#hatlar` yönlendirmesi |

### 7.2 API

| Metot | Yol | Görev |
|---|---|---|
| `GET` | `/api/saglik` | `{"durum":"ok","surum":"1.5.0"}` |
| `GET` | `/api/samulas-hatlar` | 83 resmî hat snapshot'ı |
| `POST` | `/api/tespit` | Yeni tespit (201) |
| `GET` | `/api/son-tespitler` | Son 10 tespit; `?kaynak=tumu\|gercek\|simulasyon` |
| `GET` | `/api/duraklar` | 97 durak |
| `GET` | `/api/otobusler` | 85 araç |
| `POST` | `/api/rampa-onay` | Onay/red; mesaj `Rampa açıldı (simülasyon).` |
| `GET` | `/api/olaylar` | Genel SSE (`tespit`, `onay`) |
| `GET` | `/api/istatistikler` | `?gun=7&kaynak=tumu\|gercek\|simulasyon` |
| `GET` | `/api/simulasyon/senaryolar` | Senaryo listesi |
| `POST` | `/api/simulasyon/baslat` | Oturum başlat (201; idempotent ise 200) |
| `GET` | `/api/simulasyon/durum/{id}` | Durum + geçiş geçmişi |
| `GET` | `/api/simulasyon/gecmis` | Geçmiş oturumlar |
| `POST` | `/api/simulasyon/iptal/{id}` | Bekleyen oturumu iptal |
| `GET` | `/api/simulasyon/olaylar/{id}` | Oturuma özel SSE + `Last-Event-ID` |
| `GET` | `/api/simulasyon/istatistikler` | Simülasyon özeti |

### 7.3 Örnek istekler

Tespit:

```json
{ "DurakID": 25, "OtobusID": 1, "YoloGuvenSkoru": 0.93 }
```

- `YoloGuvenSkoru` `0–1` veya `0–100` kabul edilir. `≤ 1.0` ise 100 ile
  çarpılır; eski istemciler bozulmaz.
- Başarılı cevap: `{"basarili":true,"mesaj":"Sürücü onayı bekleniyor","LogID":143}`
- Geçersiz durak/araç: `400` (FK ihlali yakalanır).
- DB yoksa: `503` / `500` (Türkçe mesaj).

Onay:

```json
{ "LogID": 143, "Onay": true }
```

- `UPDATE ... WHERE LogID=? AND OnayDurumu=0` ile yarış güvenli.
- Aynı karar tekrar gelirse `200` + `"Bu kayıt zaten aynı durumda."`
- Farklı karar gelirse `409`.
- Kayıt yoksa `404`.
- Red mesajı: `Rampa onayı reddedildi.`

Simülasyon başlatma:

```json
{
  "SenaryoKodu": "tekerleklisandalye_011",
  "DurakID": 4,
  "OtobusID": 1,
  "GuvenSkoru": 0.92,
  "IdempotencyKey": "demo-2026-001"
}
```

### 7.4 SSE olayları

#### Genel akış: `GET /api/olaylar`

`tespit` olayı (düzeltmeden sonra):

```json
{
  "LogID": 143,
  "DurakID": 25,
  "DurakAdi": "Türkiye",
  "OtobusID": 1,
  "Plaka": "55 SBB 011",
  "YoloGuvenSkoru": 93.0
}
```

Simülasyon kaynaklı `tespit` olayında ek olarak `"Kaynak": 2` bulunur.

`onay` olayı:

```json
{
  "LogID": 143,
  "OnayDurumu": 1,
  "RampaAktifEdildi": true,
  "mesaj": "Rampa açıldı (simülasyon)."
}
```

#### Oturum akışı: `GET /api/simulasyon/olaylar/{id}`

- `id: <OlayID>` satırı ile replay yapılabilir.
- `event: simulasyon`
- Payload: `SimulasyonID`, `LogID`, `OlayTuru`, `OncekiDurum`, `YeniDurum`,
  `Durum`, `RampaDurumu`, `Aciklama`, `OlayZamani`, `Uyari`.

> **Geriye dönük uyumluluk:** Eski istemciler `DurakAdi`/`Plaka` alanlarını
> yok sayabilir. Mevcut alanlar (`LogID`, `DurakID`, `OtobusID`,
> `YoloGuvenSkoru`, `Kaynak`) korunmuştur. `/api/rampa-onay` mesajı
> değişmemiştir.

---

## 8. Sesli uyarı ve durak adı düzeltmesi (son iş)

### 8.1 Belirti

Sesli uyarı, hangi durakta tespit olursa olsun **"Canik Belediyesi"** diyordu.

### 8.2 Kök neden

`yolo/kamera_istemci.py` içinde durak kimliği sabitti:

```python
DURAK_ID = int(os.getenv("DURAK_ID", "4"))
```

Hiçbir `.bat` dosyası `DURAK_ID` ayarlamıyordu. Bu yüzden **tüm gerçek
tespitler** `DurakID=4` (Canik Belediyesi) olarak kaydediliyordu. Sesli uyarı
kodunda hata yoktu; yanlış veri geliyordu. Ayrıca SSE `tespit` olayı durak adını
taşımıyordu; arayüzler adı ayrıca `/api/son-tespitler` çağrısından alıyordu.

### 8.3 Yapılan düzeltmeler

#### `yolo/kamera_istemci.py`

- `VARSAYILAN_DURAK_ID = 4`, `VARSAYILAN_OTOBUS_ID = 1` sabitleri eklendi.
- `--durak <id>` ve `--otobus <id>` komut satırı seçenekleri eklendi.
- `durak_otobus_coz()` öncelik sırası:
  **komut satırı > ortam değişkeni > varsayılan**.
- Geçersiz değerlerde anlaşılır Türkçe hata ve `SystemExit`.
- `--duraklar` seçeneği eklendi; backend'den durak listesini yazar.
- Başlangıç ekranında `Durak: 25 — Türkiye` biçiminde ad gösterilir.
- YOLO penceresinin başlığına durak adı eklendi.
- Test/görsel/video/kamera tüm yollar aynı durak kimliğini kullanır.

Kullanım:

```bat
py -3.12 yolo/kamera_istemci.py --durak 25
py -3.12 yolo/kamera_istemci.py --video "video.mp4" --dongu --durak 25
py -3.12 yolo/kamera_istemci.py --duraklar
```

#### `backend/main.py`

- `_tespit_bilgisi()` eklendi; `Duraklar` ve `Otobusler` tablolarından
  `DurakAdi` ve `Plaka` okur.
- `POST /api/tespit` sonrası yayınlanan `tespit` olayına `DurakAdi` ve `Plaka`
  eklendi.
- Sorgu hata verirse olay yine yayınlanır; adlar `null` olur, onay akışı
  bozulmaz.

#### `backend/simulation/manager.py`

- Simülasyon `tespit` olayına `DurakAdi` ve `Plaka` eklendi. Bu alanlar zaten
  `Oturum` nesnesinde vardı; yayına taşındı.

#### `backend/panel.html`

- `sesliUyariCal()` içinde `tespit.DurakAdi` için `'ilgili'` fallback'i eklendi.
- SSE `tespit` işleyicisi, liste gecikse bile olaydaki `DurakAdi`/`Plaka` ile
  uyarıyı besler.

#### `backend/sofor.html`

- `detayDurak` alanında `tespit.DurakAdi || '—'` fallback'i.

#### `masaustu/sofor_masaustu.py`

- `_tespit_olayi()`: liste isteği başarısız olsa bile olaydaki `DurakAdi` ve
  `Plaka` ile talebi gösterebilir.
- `Durak`/`Plaka` etiketlerinde `or "—"` fallback'i.
- `uyari_sesi()` çağrısı `log.get("DurakAdi") or "—"` kullanır.

#### `.bat` dosyaları

- `KAMERA_TESTI.bat`, `VIDEO_TESTI.bat`, `KAMERA_VIDEO_SUNUM.bat` artık
  çalışmadan önce durak ID sorar; boş bırakılırsa `4` kullanılır.
- `DURAKLAR.bat` eklendi.
- `set /p` yalnızca sayı bekler; doğrulama Python tarafında yapılır.

#### Testler

- `tests/test_kamera_durak.py` (6 test): komut satırı, env, varsayılan, eksik
  değer, sayı olmayan değer, sıfır/negatif reddi.
- `tests/test_api.py`: `tespit` olayında `DurakAdi`/`Plaka`; farklı durak için
  doğru ad.
- `tests/test_simulasyon.py`: simülasyon `tespit` olayında `DurakAdi`/`Plaka`.
- `tests/test_masaustu.py`: olaydan durak adı fallback'i; panel metin sözleşmesi.

### 8.4 Sesli uyarı metni

Web paneli ve masaüstü aynı metni kullanır:

```text
Dikkat! <durak adı> durağında engelli yolcu bekliyor.
Şoför ekranında onay bekleniyor.
```

- Web: 3 × 1000 Hz / 180 ms bip, 1 sn sonra `speechSynthesis` (`tr-TR`,
  `rate=0.95`).
- Masaüstü: aynı bip ritmi + gizli Edge penceresi (`masaustu/ses.html`) ile
  `tr-TR`, `rate=0.95`.
- Web'de ses varsayılan kapalıdır; şoför düğmeyle açar.
- Masaüstünde ses varsayılan açıktır; tercih
  `%APPDATA%\SamsunRampa\sofor_config.json` içinde saklanır.

### 8.5 Canlı doğrulama (14.12.2026)

Geçici olarak 8010 portunda backend başlatıldı; gerçek DB'ye `DurakID=25` ile
bir tespit gönderildi ve SSE dinlendi:

```text
POST 201 {'basarili': True, 'mesaj': 'Sürücü onayı bekleniyor', 'LogID': 143}
SSE {'LogID': 143, 'DurakID': 25, 'DurakAdi': 'Türkiye', 'OtobusID': 1,
     'Plaka': '55 SBB 011', 'YoloGuvenSkoru': 93.0}
```

- PowerShell konsolunda Türkçe karakterler bozuk görünse de JSON verisi
  doğrudu; doğrulama `DurakAdi == "Türkiye"` ile yapıldı.
- Test kaydı `LogID=143` daha sonra silindi (`Kaynak=1` şartıyla).
- `--duraklar` çıktısı gerçek 97 durağı listeledi.

---

## 9. Simülasyon Merkezi

### 9.1 Amaç

Kamera ve fiziksel rampa olmadan **tespit → şoför onayı → sanal rampa → rapor**
zincirini uçtan uca çalıştırmak. Arayüz her ekranda "SİMÜLASYON — gerçek
donanım kontrol edilmez." uyarısını gösterir.

### 9.2 Durum makinesi

```text
CREATED → DETECTING → DETECTED → WAITING_DRIVER
  onay  → APPROVED → RAMP_OPENING → RAMP_OPEN → RAMP_CLOSING → COMPLETED
  ret   → REJECTED → COMPLETED
  iptal → CANCELLED
  süre  → TIMEOUT
  hata  → HATA
```

- İzin verilen geçişler `backend/simulation/state_machine.py` içinde açıkça
  listelenmiştir; listede olmayan geçiş reddedilir.
- Terminal durumlar: `COMPLETED`, `TIMEOUT`, `CANCELLED`, `HATA`.
- `ACTIVE` oturumlar `Aktif=1`; terminalde `Aktif=0`.
- `durum_guncelle()` koşullu `UPDATE` kullanır; çift tıklama/çift onay aynı
  geçişi iki kez ilerletmez.

### 9.3 Akış

1. `POST /api/simulasyon/baslat` → `TespitLoglari`'na `Kaynak=2` kayıt,
   `SimulasyonOturumlari`'na oturum, `SimulasyonOlaylari`'na `OLUSTURULDU`.
2. Şoför ekranına normal `tespit` SSE olayı yayınlanır (`Kaynak=2`).
3. Motor sırasıyla `DETECTING` (0.6 sn), `DETECTED` (0.4 sn),
   `WAITING_DRIVER` durumlarına geçer.
4. `WAITING_DRIVER`'da 60 sn onay beklenir.
5. Onay `POST /api/rampa-onay` ile gelirse `APPROVED → RAMP_OPENING →
   RAMP_OPEN (1 sn) → RAMP_CLOSING (4 sn) → COMPLETED (1 sn)`.
6. Ret gelirse `REJECTED → COMPLETED`; rampa açılmaz.
7. Onay gelmezse `TIMEOUT`; bekleyen log `OnayDurumu=2` yapılır.
8. İptal `CANCELLED`; bekleyen log kapatılır.
9. Sunucu yeniden başlarsa açık oturumlar `HATA` olarak güvenli kapatılır.

### 9.4 Varsayılanlar

- Senaryo: `tekerleklisandalye_011`
- Araç: `55 SBB 011` (`OtobusID=1`)
- Durak: `4` (Canik Belediyesi)
- Güven: `0.92`
- Rampa fazları: `1 / 4 / 1` sn
- Onay bekleme: `60` sn

`DurakID`, `OtobusID` ve `GuvenSkoru` istekte override edilebilir. Simülasyon
arayüzünde durak seçimi vardır; seçilen durak `DurakAdi` olarak yayınlanır.
Senaryo "uygula" düğmesi senaryonun varsayılan durağını (4) seçer; operatör
istediği durağı elle değiştirebilir.

### 9.5 Simülasyon API'leri

| Metot | Yol | Not |
|---|---|---|
| `GET` | `/api/simulasyon/senaryolar` | `{"senaryolar":[...]}` |
| `POST` | `/api/simulasyon/baslat` | `IdempotencyKey` destekli |
| `GET` | `/api/simulasyon/durum/{id}` | Geçişler dahil |
| `GET` | `/api/simulasyon/gecmis` | `otobus_id`, `durum`, `limit` |
| `POST` | `/api/simulasyon/iptal/{id}` | Terminalde `409` |
| `GET` | `/api/simulasyon/olaylar/{id}` | `Last-Event-ID` / `son_olay_id` |
| `GET` | `/api/simulasyon/istatistikler` | Durum sayıları |

### 9.6 Simülasyonun sınırları

- Fiziksel donanım yok; "rampa açıldı" yalnızca durum/metindir.
- Oturum durumu ve SSE abonelikleri bellek içidir; çoklu worker'da çalışmaz.
- Auth yoktur; demo amaçlıdır.
- Aynı araçta ikinci aktif oturum DB indeksiyle engellenir.

---

## 10. Masaüstü kiosk (`masaustu/sofor_masaustu.py`)

### 10.1 Görev

Web `/sofor` ekranı **kaldırılmadı**; kiosk ek bir tam ekran arayüzdür.
Şoför kabininde çalışır; onay/red verir, kamera/video önizlemesi gösterir.

### 10.2 Özellikler

- `/api/otobusler` ile aynı 85 araç listesi.
- `/api/olaylar` SSE ile canlı tespit/onay.
- Seçili plakaya ait bekleyen talebi gösterir.
- 3 bip + Türkçe konuşma.
- Ses aç/kapat; tercih kalıcı.
- Video seç/başlat/durdur; YOLO kutuları.
- **Sesi kıs/aç**: yalnızca VLC video sesini yönetir; uyarı sesi etkilenmez.
- **Kameraya dön**: videoyu durdurur, canlı kamerayı yeniden başlatır.
- VLC yoksa video sesi sessiz çalışır; uygulama çökmez.
- F11 tam ekran, Ctrl+Q çıkış; Enter onay, Esc ret.
- `--otomatik-onay`: yalnızca test için; talep gelince Evet seçer.
- `--video <yol>`: başlangıçta video seçili gelir (otomatik başlamaz).

### 10.3 Ayar ve durum dosyaları

| Yol | İçerik |
|---|---|
| `%APPDATA%\SamsunRampa\sofor_config.json` | Seçili `OtobusID`, ses tercihi |
| `%TEMP%\SamsunRampa\edge-tts-profili` | Gizli Edge profili |
| `masaustu/ses.html` | `speechSynthesis` köprüsü |

### 10.4 Ses akışı

1. `_tespit_olayi()` SSE olayını alır.
2. Seçili plakaya ait bekleyen logu bulur; bulamazsa olaydaki `DurakAdi` ile
   fallback yapar.
3. `_talep_goster()` kartı doldurur.
4. `uyari_sesi(durak_adi)` → `konusma_yap()` + 3 bip.
5. `konusma_yap()` gizli Edge penceresini `ses.html#<metin>` ile açar;
   `tr-TR`, `rate=0.95`, 1 sn gecikme.
6. Onay/red sonrası tek kısa bip; konuşma tekrarlanmaz.

> **Bilinen küçük fark:** Kod sırası konuşmayı başlatıp ardından bip seslerini
> çalar; web paneli önce bip sonra konuşma yapar. Pratikte sesler iç içe
> başlar. Bu davranış bu devirde değiştirilmedi.

### 10.5 Test

```bat
py -3.12 -m pytest -q tests/test_masaustu.py
```

---

## 11. Web arayüzleri

### 11.1 `/` — Merkez panel

- Son 10 tespiti canlı listeler (durak, plaka, saat, güven, onay durumu).
- Normal seyir / uyarı banner'ı.
- 83 resmî SAMULAŞ hattı, güzergâh uçları, kalkış saatleri.
- Test amaçlı tespit formu (`selectDurak`, `selectOtobus`, güven).
- **Onay butonu yoktur.**
- Sesli uyarı: 3 bip + dinamik durak adı.
- Tema anahtarı: `localStorage['tercih_edilen_tema']` (varsayılan `light`).

### 11.2 `/sofor` — Web şoför ekranı

- Plaka seçimi; seçim `localStorage['sofor_otobus_id']`.
- SSE `tespit` olayında seçili araca ait bekleyen talebi gösterir.
- Durak, plaka, güven, saat; Evet/Hayır.
- Onay sonucu SSE `onay` ile geri döner.
- Simülasyon kaydıysa "SİMÜLASYON" uyarısı görünür.
- Tema anahtarı aynı `localStorage` anahtarını kullanır.
- DOM/JS sözleşmesi korunmuştur: `selectOtobus`, `simUyari`, `bekleyenKart`,
  `btnAc`, `btnRed`, `onayGonder()`, `sofor_otobus_id`.

### 11.3 `/rapor`

- Günlük ve durak bazlı özet; onay/red/bekleyen sayıları; ortalama güven.
- `kaynak` filtresi (`tumu`, `gercek`, `simulasyon`).
- Simülasyon sayısı ayrı gösterilir.

### 11.4 `/simulasyon`

- Senaryo, durak, araç, güven, idempotency anahtarı.
- Canlı durum, geçiş geçmişi, sanal rampa fazı.
- Oturum iptali ve geçmiş listesi.
- "SİMÜLASYON — gerçek donanım kontrol edilmez." uyarısı.

---

## 12. YOLO tespit istemcisi

### 12.1 Çalışma modları

| Komut | Mod |
|---|---|
| `py -3.12 yolo/kamera_istemci.py` | Varsayılan kamera (index 0) |
| `py -3.12 yolo/kamera_istemci.py --video "x.mp4"` | Video dosyası |
| `... --video "x.mp4" --dongu` | Video döngüsü |
| `... --test` | API'ye sabit test tespiti |
| `... --gorsel "x.jpg"` | Tek görselde karar zinciri |
| `... --duraklar` | Durak listesi |
| `... --durak 25 --otobus 1` | Durak/araç seçimi |
| `... --sadece-goruntu` | API'ye yazmadan yalnızca pencere |

> `--durak` verilmezse `DURAK_ID` ortam değişkeni, o da yoksa `4` kullanılır.

### 12.2 Karar zinciri

Model 5 sınıf tanır:

| Sınıf | Karar |
|---|---|
| `tekerleklisandalye` | Kabul |
| `engelli_araci` | Kabul |
| `insan` | Red |
| `bebek_arabasi` | Red |
| `market_arabasi` | Red |

Kabul için dört kapı:

1. **Sınıf kapısı:** Türkçe/İngilizce ad normalize edilir; bilinmeyen sınıf red.
2. **Güven kapısı:** `MIN_GUVEN` varsayılan `0.80`.
3. **Geometri kapısı:** Sandalye benzeri sınıflarda yükseklik/genişlik oranı
   `0.55–3.5` dışındaysa red; ayakta duran insan gövdesi elenir.
4. **Süreklilik kapısı:** Aynı nesne `ARDISIK_KARE_ESIGI=5` ardışık karede
   doğrulanmalı.

Ek alan filtreleri: kutunun kareye oranı `MIN_ALAN_ORANI`–`MAX_ALAN_ORANI`
arasında olmalı; sınıfa göre en/boy sınırları vardır.

### 12.3 Tekrar gönderim

- Aynı video/kamera için `BEKLEME_SANIYE=10` sn bekleme.
- Masaüstü kioskta çift tespiti önleyen 30 sn sabit bekleme.
- `--sadece-goruntu` kiosk açıkken çift kayıt oluşmasını engeller.

---

## 13. Kurulum ve çalıştırma

### 13.1 İlk kurulum

```bat
cd /d "C:\Users\MİRAÇ\Desktop\Kaynak Kodlar TEST"
py -3.12 -m pip install -r backend\requirements.txt
py -3.12 -m pip install -r backend\requirements-dev.txt
py -3.12 -m pip install -r masaustu\requirements.txt
```

YOLO istemcisi için ayrıca:

```bat
py -3.12 -m pip install ultralytics opencv-python
```

### 13.2 Veritabanı

DB ve tablolar mevcut olmalı. Migration'ları uygula:

```bat
sqlcmd -S .\SQLEXPRESS -d SamsunRampaOtomasyonDB -i backend\migrations\001_rampa_onay.sql
sqlcmd -S .\SQLEXPRESS -d SamsunRampaOtomasyonDB -i backend\migrations\002_simulasyon.sql
```

### 13.3 Başlatma sırası

1. `BASLAT_BACKEND.bat` → `http://127.0.0.1:8000`
2. Tarayıcıda `/` veya `/sofor` aç.
3. Gerekirse `/simulasyon` ile kamerasız akışı dene.
4. `DURAKLAR.bat` ile durak ID'sini öğren.
5. `KAMERA_TESTI.bat` / `VIDEO_TESTI.bat` / `KAMERA_VIDEO_SUNUM.bat` ile
   tespit başlat; durak ID'sini gir.
6. Masaüstü için `BASLAT_MASAUSTU.bat` veya `MASAUSTU_VIDEO.bat`.

### 13.4 `.bat` özeti

| Dosya | Ne yapar |
|---|---|
| `BASLAT_BACKEND.bat` | `uvicorn main:app --app-dir backend --host 127.0.0.1 --port 8000` |
| `BASLAT_MASAUSTU.bat` | Kiosku `API_URL=http://127.0.0.1:8000` ile açar |
| `MASAUSTU_VIDEO.bat` | Video yolu sorar; kiosku `--video` ile açar |
| `KAMERA_TESTI.bat` | Canlı kamera; durak ID sorar (boş = 4) |
| `VIDEO_TESTI.bat` | Video dosyası; durak ID sorar |
| `KAMERA_VIDEO_SUNUM.bat` | `VIDEO` env varsa döngülü video, yoksa kamera |
| `DURAKLAR.bat` | `--duraklar` ile listeyi yazdırır |

> **Port çakışması notu (14.12.2026):** Bu makinede 8000 portunu PID 4872
> (`uvicorn main:app --reload`) tutuyordu ve `/` ile `/api/saglik` 404
> dönüyordu; yani bu projenin güncel kodu değildi. Devralan kişi önce eski
> süreci kapatmalı veya başka port kullanmalıdır. Canlı doğrulama bu yüzden
> 8010'da yapıldı.

### 13.5 Sağlık kontrolü

```bat
curl http://127.0.0.1:8000/api/saglik
```

Beklenen:

```json
{"durum":"ok","surum":"1.5.0"}
```

`/api/saglik` 404 dönüyorsa yanlış süreç/yanlış dizin çalışıyordur.

---

## 14. Testler ve doğrulama

### 14.1 Komut

```bat
cd /d "C:\Users\MİRAÇ\Desktop\Kaynak Kodlar TEST"
py -3.12 -m pytest -q tests
```

Sonuç (14.12.2026): **90 passed** (~14 sn).

### 14.2 Test dağılımı

| Dosya | Test | Kapsam |
|---|---|---|
| `test_api.py` | 16 | Tespit, onay, yarış, istatistik, SSE payload |
| `test_filo.py` | 8 | Temsilî plaka, idempotent filo |
| `test_kamera_durak.py` | 6 | `--durak`/env/varsayılan/hata |
| `test_masaustu.py` | 19 | Ses, kiosk, olay fallback, panel metni |
| `test_olay_bus.py` | 2 | SSE formatı, kuyruk taşması |
| `test_sim_repository.py` | 6 | SQL repository |
| `test_simulasyon.py` | 12 | Durum makinesi, uçtan uca simülasyon |
| `test_video_ses.py` | 8 | VLC ses kontrolü |
| `test_yolo_filtre.py` | 13 | Sınıf/güven/geometri |

### 14.3 Testlerin sınırı

- `tests/conftest.py` sahte bir pyodbc bağlantısı kullanır; **gerçek SQL
  Server'a yazmaz**.
- Sahte veri setinde durak 1'in adı sentetik olarak `Atatürk Caddesi`'dir;
  gerçek DB'de `Soğuksu Hareket Amirliği` olabilir. Testler davranışı
  doğrular, gerçek adları değil.
- Canlı DB doğrulaması ayrıca yapılır (aşağıda).

### 14.4 Canlı doğrulamalar (geçmiş)

- `/sofor` CDP fixture denetimi: **6/6**.
- Canlı uvicorn + gerçek DB: onay akışı `COMPLETED` (simülasyon).
- SSE `tespit` olayı: `DurakID=25` → `DurakAdi="Türkiye"`, `Plaka="55 SBB 011"`.
- `--duraklar`: 97 durak listelendi.
- `compileall`: başarılı.

### 14.5 Doğrulanmayanlar

- Gerçek hoparlörde web + masaüstü eşzamanlı ses testi.
- Whisper ile geri yazma doğrulaması (`mkl_malloc` hatası).
- Gerçek video + VLC sessizleştirme + kameraya dönüşün canlı saha testi
  (birim testleri geçti).
- Fiziksel rampa (donanım yok).
- Gerçek saha kamerasıyla farklı duraklarda uzun süreli test.

---

## 15. Kararlar ve kısıtlar

1. **Varsayılan durak 4, araç 1.** İstekle override edilebilir.
2. **Simülasyon kayıtları gerçekten ayrıdır.** `Kaynak=1` gerçek, `Kaynak=2`
   simülasyon.
3. **Rampa fiziksel değildir.** Hiçbir yerde gerçek donanım gibi gösterilmez;
   mesajlar "(simülasyon)" içerir.
4. **Şoför onayı olmadan rampa açılmaz.** Onay yalnızca `/sofor` veya kioskta.
5. **`/api/rampa-onay` mesajı korunur:** `"Rampa açıldı (simülasyon)."`
6. **Parametreli SQL.** Kullanıcı değeri SQL metnine concatenasyonla girmez.
7. **Kayıt silinmez.** Ret `OnayDurumu=2` olarak saklanır.
8. **Tek süreç varsayımı.** SSE ve simülasyon görevleri bellek içidir.
9. **Auth yok.** Demo kapsamı; üretimde eklenmeli.
10. **Türkçe arayüz ve mesajlar.** Kod içi değişken adları da Türkçe.
11. **Commit mesajları Türkçe conventional prefix + ASCII.**
12. **Force push / `reset --hard` / geçmiş yazımı yok.**

---

## 16. Bilinen sorunlar ve riskler

| Risk | Etki | Öneri |
|---|---|---|
| Port 8000'de yabancı/eski uvicorn | Backend başlamaz, 404 | Süreci kapat veya port değiştir |
| Auth yok | Herkes onay verebilir | Üretimde oturum/rol |
| Tek worker | Çoklu worker'da SSE/oturum bozulur | Redis/DB tabanlı yayın |
| Temsilî plakalar | Gerçek filo sanılabilir | README'de açık; korunmalı |
| Model tek kamera açısı | Telefonda güven düşer | `MIN_GUVEN` ayarı / veri |
| VoiceStudio entegre değil | Uygulama Edge sesini kullanır | İstenirse WAV oynatma |
| Test fixture sentetik adlar | Gerçek adlarla birebir değil | Canlı DB doğrulaması |
| Eski kayıtlar durak 4'te | Raporlar çarpık görünebilir | `Kaynak`/tarih filtresi |
| VLC yok | Video sesi yok | VLC kur veya sessiz kabul et |

---

## 17. Açık işler / önerilen sıra

1. **VoiceStudio sesini uygulamaya bağla (opsiyonel).**
   - Seçilen ses: **Zarif Kadın** (`09e84c67`), hız `0.90`, model lisansı
     CC-BY-NC (ticari olmayan).
   - Örnek: `C:\Users\MİRAÇ\Desktop\ses_deneme_zarif_90.wav`.
   - Uygulama şu an Edge `speechSynthesis` kullanıyor; WAV oynatma yolu
     eklenirse lisans ve dosya boyutu gözetilmeli.
2. **Gerçek sahada durak bazlı doğrulama.**
   - `DURAKLAR.bat` ile durak seç, 2–3 farklı durakta tespit üret, sesin doğru
     adı söylediğini doğrula.
3. **Auth ve operasyonel gözlemlenebilirlik.**
   - `/sofor` ve `/api/rampa-onay` için oturum/rol; log ve metrik.
4. **Çoklu worker ihtiyacı.**
   - SSE ve simülasyon durumunu Redis/DB'ye taşı.
5. **Fiziksel rampa entegrasyonu (kapsam dışı).**
   - Röle/motor sürücüsü, güvenlik kilidi, geri bildirim sensörü.

---

## 18. Devir teslim kontrol listesi

- [ ] Depoyu klonla / mevcut kopyayı aç.
- [ ] Python 3.12, ODBC 17, SQL Server erişimini doğrula.
- [ ] `pip install -r backend\requirements.txt` ve `masaustu\requirements.txt`.
- [ ] Migration'ları uygula (idempotent).
- [ ] `py -3.12 -m pytest -q tests` → 90 passed.
- [ ] `BASLAT_BACKEND.bat` → `/api/saglik` `ok`.
- [ ] `/`, `/sofor`, `/rapor`, `/simulasyon` sayfalarını aç.
- [ ] `DURAKLAR.bat` ile durak listesini al.
- [ ] `KAMERA_TESTI.bat` ile durak seç, tespit üret.
- [ ] Sesin doğru durak adını söylediğini doğrula.
- [ ] `/sofor` veya kioskta onayla; `Rampa açıldı (simülasyon).` mesajını gör.
- [ ] `/rapor` ve `/api/son-tespitler?kaynak=gercek` ile kaydı doğrula.
- [ ] Simülasyon Merkezi'nde bir oturum başlat, onayla, `COMPLETED` gör.
- [ ] `git status` temiz; `main` → `origin/main` senkron.

---

## 19. Sözlük

| Terim | Anlam |
|---|---|
| **YOLO** | Görüntüdeki nesneleri tek geçişte tespit eden derin öğrenme modeli |
| **Güven skoru** | Modelin kutunun hedef sınıf olduğuna dair eminlik yüzdesi |
| **Ardışık kare** | Aynı nesnenin art arda gelen karelerde doğrulanması |
| **SSE** | Server-Sent Events; sunucudan tarayıcıya tek yönlü canlı akış |
| **Kiosk** | Tam ekran, tek işe odaklı uygulama |
| **Idempotent** | Aynı işlem tekrarlandığında sonucu çoğaltmayan |
| **mAP50** | %50 IoU eşiğinde ortalama kesinlik |
| **Simülasyon** | Gerçek donanım yerine yazılımsal "açıldı" bilgisi |

---

## 20. Commit geçmişi ve depo

Son commit'ler (bu belgeden önce):

```text
b18ffc5 feat(masaustu): video sesi ve kameraya don kontrolleri
e1ec8ce docs: README ve uygulama tanitimi
0b647de test: pytest paketi ve uctan uca dogrulama betikleri
54f7a5f feat(masaustu): ...
3ba77d3 feat(backend): ...
bb9c99e feat(yolo): ...
ce49338 chore: ...
```

- Uzak: `https://github.com/Owlz3n/samsun-rampa-uyari`
- Dal: `main`
- `.opencode/` gitignore'da; handoff dosyaları repoda görünmez.
- `.env`, `logs/`, `runs/`, `videos/`, yedek model ağırlıkları repoda yoktur.

---

## 21. Son not

Bu proje bir **prototiptir**, üretim sistemi değildir. En güçlü yanı; gerçek
YOLO modeli, gerçek hat/durak verisi, gerçek DB kayıtları ve iki farklı şoför
arayüzünü tek akışta birleştirmesidir. En önemli sınırı; rampanın fiziksel
olmaması ve kimlik doğrulamanın bulunmamasıdır. Sunumda bu iki sınırı açıkça
söylemek projenin güvenilirliğini artırır.

Sesli uyarı hatası bu devirde düzeltilmiştir: artık her tespit, seçilen durağın
kimliğiyle kaydedilir ve uyarı o durağın adını söyler. Yeni bir durakta test
etmek için `DURAKLAR.bat` → `KAMERA_TESTI.bat` sırasını izlemek yeterlidir.
