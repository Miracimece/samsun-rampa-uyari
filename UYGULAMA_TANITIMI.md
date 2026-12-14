# Samsun Ulaşım — Engelli Yolcu Tespit ve Rampa Uyarı Sistemi
### Uygulamanın Detaylı Tanıtımı

---

## 1. Tek cümlede sistem

Otobüs durağındaki kameradan gelen görüntüyü yapay zekâ ile analiz eden, **tekerlekli sandalye veya engelli aracı** tespit ettiğinde bunu şoförün ekranına canlı olarak düşüren ve şoförün onayıyla rampanın açılmasını sağlayan bir yazılım sistemi.

Sistem; gerçek SAMULAŞ hat/sefer verisi, gerçek bir YOLO modeli, bir web kontrol paneli, bir şoför onay ekranı ve bir Windows masaüstü kiosk uygulamasından oluşur. Rampanın fiziksel olarak açılması bu sürümde **simülasyondur**; çünkü elde fiziksel rampa donanımı yoktur. Yazılımın ürettiği sinyal ve kayıt zinciri gerçektir.

---

## 2. Hangi problemi çözüyor?

Toplu taşımada tekerlekli sandalye kullanan bir yolcu durakta beklediğinde şoförün onu fark etmesi gerekir. Ancak:

- Şoför aynaya ve yoğun trafiğe aynı anda bakar; duraktaki yolcuyu gözden kaçırabilir.
- Yolcunun rampa talebini iletmesi için standart bir kanal yoktur.
- Hangi durakta kaç kez rampa ihtiyacı doğduğu kayıt altına alınmaz.

Bu sistem üç şeyi yapar:

1. **Tespit eder:** Kameradaki engelli yolcu/aracı yapay zekâ ile bulur.
2. **Bildirir:** Şoförün ekranına sesli ve görsel uyarı gönderir.
3. **Kaydeder:** Onay/red kararını, güven skorunu, durak ve aracı veritabanına yazar; raporlanabilir hâle getirir.

---

## 3. Sistemin bileşenleri

Sistem beş ana parçadan oluşur:

| # | Bileşen | Teknoloji | Görevi |
|---|---|---|---|
| 1 | **YOLO tespit istemcisi** | Python + Ultralytics YOLO + OpenCV | Kamera/video karesini analiz eder, filtrelerden geçirir, doğrulanan tespiti API'ye gönderir |
| 2 | **Backend / API** | Python 3.12 + FastAPI + Uvicorn | Tespitleri kaydeder, onayları işler, SSE ile canlı olay yayınlar, sayfaları sunar |
| 3 | **Veritabanı** | Microsoft SQL Server (SQLEXPRESS) | `Duraklar`, `Otobusler`, `TespitLoglari` tablolarını tutar |
| 4 | **Web arayüzleri** | HTML + CSS + JavaScript | `/` kontrol paneli, `/sofor` şoför onay ekranı, `/rapor` istatistik sayfası |
| 5 | **Masaüstü kiosk** | Python + CustomTkinter + VLC | Şoför kabinindeki tam ekran onay uygulaması; video + YOLO önizlemesi ve ses |

### 3.1 Web kontrol paneli — `/`

Merkezî izleme ekranıdır. Görevleri:

- Son tespitleri canlı listeler (durak, plaka, saat, güven skoru, onay durumu).
- Sistemin "Normal Seyir Modu" / uyarı durumunu gösterir.
- **SAMULAŞ'ın resmî 83 hattını**, güzergâh uçlarını ve kalkış saatlerini gösterir.
- Raporlama ve test amaçlıdır.
- **Onay butonu burada yoktur.** Onay yalnızca şoför ekranındadır; bu bilinçli bir yetki ayrımıdır.

### 3.2 Şoför onay ekranı — `/sofor`

Araç seçiminin ve rampa kararının verildiği web ekranıdır:

- Şoför kendi aracını plakadan seçer.
- Bekleyen rampa talebi geldiğinde durak adı, plaka, saat ve güven skoru gösterilir.
- **Evet** → rampa açılır (simülasyon), kayıt onaylandı olarak işaretlenir.
- **Hayır** → talep reddedilir, kayıt reddedildi olarak işaretlenir.
- Geri sayım süresi dolduğunda karar beklemeye devam eder; kayıt kaybolmaz.

### 3.3 Masaüstü kiosk — `masaustu/sofor_masaustu.py`

Web ekranının yanına eklenen, kabinde çalışan tam ekran uygulamadır. Web ekranı **kaldırılmadı**, korunuyor. Kiosk şunları yapar:

- Web ile **aynı** `/api/otobusler` listesini kullanır; iki tarafta aynı 85 araç görünür.
- SSE (`/api/olaylar`) ile canlı tespit ve onay olaylarını dinler.
- Kamera önizlemesinde video oynatabilir, üzerine YOLO kutularını çizebilir.
- `Başlat / Durdur`, `Video seç` düğmeleriyle sunum videosunu kontrol eder.
- Web ile aynı ses ritmini kullanır: **3 bip + Türkçe konuşma**.
- Görünür **Ses aç / Ses kapat** düğmesi vardır; tercih `sofor_config.json` içinde saklanır.
- Video oynarken **dosyanın kendi sesi** de çalar (VLC ile); görüntü OpenCV/YOLO tarafında kalır.

### 3.4 YOLO tespit istemcisi — `yolo/kamera_istemci.py`

Sistemin "gözü"dür. Webcam veya video dosyasını kare kare işler:

```bash
py -3.12 yolo/kamera_istemci.py --video "video.mp4" --dongu --durak 25
```

- `--video` → dosyadan oynatır.
- `--dongu` → video bitince başa döner (sunumda pencere kapanmasın diye).
- `--durak` → tespitin kaydedileceği durağı seçer; verilmezse `DURAK_ID` ortam değişkeni, o da yoksa `4` kullanılır.
- `--otobus` → araç kimliği (varsayılan `1`).
- `--duraklar` → backend'deki durak listesini ID ve adla yazdırır.
- `--sadece-goruntu` → API'ye yazmadan yalnızca YOLO penceresi gösterir (çift tespiti önlemek için).

Her tespit, seçilen durağın kimliğiyle gönderilir; sesli uyarı da o durağın adını söyler. Windows'ta `DURAKLAR.bat` listeyi, `KAMERA_TESTI.bat` / `VIDEO_TESTI.bat` ise durak ID'sini sorarak çalıştırmayı kolaylaştırır.

---

## 4. Veri akışı — bir tespitin yolculuğu

```
Kamera / video karesi
        │
        ▼
┌─────────────────────────────┐
│ YOLO modeli (best.pt)       │
│ 5 sınıf: insan,             │
│ tekerleklisandalye,         │
│ engelli_araci,              │
│ bebek_arabasi,              │
│ market_arabasi              │
└─────────────┬───────────────┘
              │ ham kutular
              ▼
┌─────────────────────────────┐
│ KARAR ZİNCİRİ               │
│ 1) Sınıf kabul/red          │
│ 2) Güven ≥ %80              │
│ 3) İnsan silueti geometrisi │
│ 4) 5 ardışık doğrulanmış kare│
└─────────────┬───────────────┘
              │ doğrulanmış tespit
              ▼
   POST /api/tespit  {DurakID, OtobusID, YoloGuvenSkoru}
              │
              ▼
   SQL Server → TespitLoglari (OnayDurumu = 0)
              │
              ▼
   SSE "tespit" olayı  ──────────────►  /sofor + masaüstü kiosk
   {LogID, DurakID, DurakAdi, Plaka}          │
                                    3 bip + "<durak adı> durağında
                                    engelli yolcu bekliyor…"
                                              │
                                        Şoför kararı
                                       ┌──────┴──────┐
                                     Evet           Hayır
                                       │              │
                          POST /api/rampa-onay   POST /api/rampa-onay
                             {Onay: true}         {Onay: false}
                                       │              │
                          OnayDurumu=1,         OnayDurumu=2,
                          RampaAktifEdildi=1    RampaAktifEdildi=0
                                       │              │
                          SSE "onay" → "Rampa açıldı (simülasyon)"
```

### Önemli tasarım kararları

- **Onay yarışı güvenli:** `UPDATE ... WHERE LogID = ? AND OnayDurumu = 0` kullanılır. Aynı talep iki kez onaylanamaz; ikinci istek `409` alır veya "zaten aynı durumda" cevabı döner.
- **Kayıt silinmez:** Reddedilen talepler silinmez, `OnayDurumu = 2` yapılır. Böylece denetim izi korunur.
- **Parametreli SQL:** Tüm sorgular `?` parametreleriyle çalışır; string birleştirme yoktur.
- **Defansif hata yönetimi:** Veritabanı, ağ ve API hataları yakalanır; kullanıcıya Türkçe mesaj döner, sunucu çökmez.
- **Tüm istemciler aynı kaynağı kullanır:** Web ve masaüstü aynı `/api/otobusler` ve `/api/son-tespitler` verisini okur.

---

## 5. YOLO karar zinciri — neden her kutu kabul edilmiyor?

Model beş sınıf tanır:

| Sınıf | Karar | Gerekçe |
|---|---|---|
| `tekerleklisandalye` | ✅ Kabul | Hedef sınıf |
| `engelli_araci` | ✅ Kabul | Hedef sınıf |
| `insan` | ❌ Red | Yaya, şoför, durakta bekleyen herhangi biri olabilir |
| `bebek_arabasi` | ❌ Red | Engelli aracı değil |
| `market_arabasi` | ❌ Red | Engelli aracı değil |

Bir kutunun kabul edilmesi için dört kapıdan geçmesi gerekir:

1. **Sınıf kapısı:** Kutu, kabul edilen sınıflardan birine ait olmalı. Sınıf kimliğine güvenilmez; Türkçe/İngilizce ad normalize edilerek eşleştirilir. Bilinmeyen sınıf varsayılan olarak reddedilir.
2. **Güven kapısı:** Skor **≥ %80** olmalı (`MIN_GUVEN`, varsayılan `0.80`).
3. **Geometri kapısı:** Sandalye benzeri sınıflarda kutu, **dar ve dikey insan silueti** ise elenir. Ölçüt: yükseklik/genişlik oranı `0.55 – 3.5` aralığı. Böylece ayakta duran bir insanın gövdesi sandalye sanılmaz.
4. **Süreklilik kapısı:** Aynı nesne **5 ardışık karede** doğrulanmalı. Tek karelik yanlış pozitifler elenir.

Sadece bu dört kapıyı geçen kutu **çizilir** ve API'ye gönderilir. Yani ekranda gördüğünüz kutu "modelin gördüğü her şey" değil, **sistemin kabul ettiği engelli aracı**dır.

### Ayarlanabilir parametreler

| Parametre | Varsayılan | Açıklama |
|---|---|---|
| `MIN_GUVEN` | `0.80` | Minimum güven eşiği |
| `ARDISIK_KARE_ESIGI` | `5` | Gereken ardışık doğrulanmış kare |
| `BEKLEME_SANIYE` | `10` sn | Aynı video için tekrar gönderim aralığı |
| Kiosk gönderim aralığı | `30` sn | Masaüstünde çift tespiti önleyen sabit bekleme |

`KAMERA_VIDEO_SUNUM.bat` videoyu döngüde oynatır; farklı bir eşik için çalıştırmadan önce `MIN_GUVEN` ortam değişkeni ayarlanabilir.

---

## 6. Sesli uyarı — web ve masaüstü aynı ritimde

Şoförün dikkatini çekmek için iki arayüz de **aynı uyarı ritmini** kullanır:

1. **3 kısa bip** (web: `bipCal`, masaüstü: `winsound`)
2. Kısa bir gecikme
3. **Türkçe konuşma:** "Dikkat! *durak adı* durağında engelli yolcu bekliyor. Şoför ekranında onay bekleniyor."

Konuşmadaki durak adı, tespitin kaydedildiği durağa göredir; SSE `tespit` olayı `DurakAdi` alanını taşır. Konuşma, Windows Edge'in `speechSynthesis` motoruyla `tr-TR` dilinde üretilir. Masaüstü bunun için görünmez bir Edge penceresi (`ses.html`) açar; ek paket gerekmez.

- **Web'de ses varsayılan olarak kapalıdır**; şoför düğmeyle açar.
- **Masaüstünde varsayılan olarak açıktır** ve tercih `%APPDATA%\SamsunRampa\sofor_config.json` içinde saklanır.
- Düğme üç durumu gösterir: `● Ses açık`, `○ Ses kapalı`, `● Ses çalıyor`.
- Ses kapalıyken **tespit uyarısı ve sonuç bipi çalmaz**; video sesi de susar.

### Video sesi

Sunum videosunun kendi sesi VLC ile çalınır:

```bash
vlc --no-video --vout=dummy --no-osd --repeat video.mp4
```

Görüntü OpenCV/YOLO'da, ses VLC'de akar. Böylece videoyu izlerken hem YOLO kutularını hem de videonun sesini aynı anda görür/duyarsınız. Üstteki Ses düğmesi videoyu da susturur.

---

## 7. Gerçek veri: SAMULAŞ hatları ve filo

- **83 resmî hat** SAMULAŞ'ın açık API'sinden (`/api/v1/lines/list_v2`) alınır; erişilemezse yerel `samulas_hatlar.json` snapshot'ı kullanılır. Hat adları, güzergâh uçları ve kalkış saatleri gerçektir.
- SAMULAŞ API'si **plaka yayınlamıyor** (araç/filo ucu 404 döndü). Bu yüzden:
  - Mevcut 2 gerçek kayıt (`55 SBB 011`, `55 SBB 002`) korunur.
  - Her hat için bir entegre araç eklenir; plakalar **`55 SBB 100 … 55 SBB 182`** biçiminde **temsilî** üretilir.
  - Bu plakaların gerçek olduğu iddia edilmez; README'de açıkça belirtilir.
- Toplam **85 araç** Web ve masaüstünde aynı listede görünür.
- Filo güncelleme **idempotenttir**: `filo_yenile.py` tekrar çalıştırıldığında "Eklenecek: 0" der, var olanı çoğaltmaz.

```bash
py -3.12 backend/filo_yenile.py --dry-run   # plan
py -3.12 backend/filo_yenile.py             # eksikleri ekle
```

> Not: Tüm kayıtlar aynı SQL Server veritabanında tutulur; filo güncellemesi panel ve şoför ekranına anında yansır.

---

## 8. API sözleşmesi

Backend `1.5.0` sürümündedir; varsayılan adres `http://127.0.0.1:8000`.

| Metot | Yol | Görev |
|---|---|---|
| `GET` | `/` | Kontrol paneli |
| `GET` | `/sofor` | Şoför onay ekranı |
| `GET` | `/rapor` | İstatistik/rapor sayfası |
| `GET` | `/simulasyon` | Simülasyon Merkezi (yazılımsal test arayüzü) |
| `GET` | `/api/saglik` | Sağlık kontrolü (`{"durum":"ok"}`) |
| `GET` | `/api/samulas-hatlar` | Resmî hat verisi |
| `POST` | `/api/tespit` | Yeni tespit kaydı (201) |
| `GET` | `/api/son-tespitler` | Son 10 tespit (`?kaynak=tumu\|gercek\|simulasyon`) |
| `GET` | `/api/duraklar` | Durak listesi |
| `GET` | `/api/otobusler` | Araç listesi (85 kayıt) |
| `POST` | `/api/rampa-onay` | Onay/red işlemi (mesaj: `Rampa açıldı (simülasyon).`) |
| `GET` | `/api/olaylar` | SSE canlı olay akışı |
| `GET` | `/api/istatistikler` | Günlük/durak bazlı özet (`?gun=7&kaynak=tumu\|gercek\|simulasyon`) |
| `GET` | `/api/simulasyon/senaryolar` | Kullanılabilir simülasyon senaryoları |
| `POST` | `/api/simulasyon/baslat` | Simülasyon oturumu başlatır (201; `IdempotencyKey` ile çift üretim koruması) |
| `GET` | `/api/simulasyon/durum/{id}` | Oturum durumu, geçiş geçmişi ve sanal rampa fazı |
| `GET` | `/api/simulasyon/gecmis` | Geçmiş simülasyon oturumları (`?otobus_id=&durum=&limit=`) |
| `POST` | `/api/simulasyon/iptal/{id}` | Bekleyen oturumu iptal eder |
| `GET` | `/api/simulasyon/olaylar/{id}` | Oturuma özel SSE akışı (`Last-Event-ID` ile replay) |
| `GET` | `/api/simulasyon/istatistikler` | Yalnızca simülasyon kayıtlarının özeti |

Tespit isteği:

```json
{ "DurakID": 1, "OtobusID": 1, "YoloGuvenSkoru": 0.92 }
```

Onay isteği:

```json
{ "LogID": 100, "Onay": true }
```

`YoloGuvenSkoru` hem `0–1` hem `0–100` biçiminde kabul edilir; `≤ 1.0` ise 100 ile çarpılıp yüzdeye çevrilir. Böylece eski istemciler bozulmaz.

### 8.1 Simülasyon Merkezi — `/simulasyon`

Kamera ve fiziksel rampa olmadan tüm zinciri (tespit → şoför onayı → sanal rampa → rapor) çalıştıran yazılımsal test akışıdır. **Gerçek donanım kontrol edilmez**; arayüz bunu her ekranda açıkça yazar.

Başlatma isteği:

```json
{ "SenaryoKodu": "tekerleklisandalye_011", "DurakID": 4, "OtobusID": 1, "IdempotencyKey": "demo-2026-001" }
```

- `SenaryoKodu`, `DurakID`, `OtobusID` ve `GuvenSkoru` isteğe bağlıdır; varsayılan senaryo `tekerleklisandalye_011` (55 SBB 011, güven `0.92`), varsayılan durak `4` (Canik Belediyesi), varsayılan araç `1`'dir.
- Aynı `IdempotencyKey` ile ikinci istek yeni oturum üretmez; mevcut oturum `Idempotent: true` ile döner. Aynı araçta ikinci **aktif** oturum DB'deki filtreli benzersiz indeksle engellenir.
- Kayıt gerçek YOLO tespitinden ayrılır: `TespitLoglari.Kaynak = 2` (gerçek tespit `1`). Rapor ve son tespitler varsayılan olarak tümünü gösterir, `kaynak` parametresiyle filtrelenir.

Durum akışı:

```
CREATED → DETECTING → DETECTED → WAITING_DRIVER
  onay → APPROVED → RAMP_OPENING → RAMP_OPEN → RAMP_CLOSING → COMPLETED
  ret  → REJECTED → COMPLETED
  iptal → CANCELLED   ·   süre aşımı → TIMEOUT   ·   hata → HATA
```

Şoför onayı mevcut `/sofor` ekranındaki `POST /api/rampa-onay` ile verilir; simülasyon oturumu cevabı bu istekle eşleşir. Onay gelmeden sanal rampa açılmaz. Rampa fazları varsayılan `1/4/1 sn`, onay bekleme süresi `60 sn`'dir; `SIM_*` ortam değişkenleri veya Ayarlar ile kısaltılabilir. Sunucu yeniden başlarsa yarım kalan oturumlar `HATA` olarak güvenli biçimde kapatılır.

---

## 9. Doğrulama ve başarı durumu

### Model

- Başlangıç modeli: `yolo11n.pt`
- 5 sınıf, **25 epoch**, `imgsz=320`, `batch=16`
- Precision: **0.817** · Recall: **0.777**
- **mAP50: 0.823** · mAP50-95: **0.594**
- Aktif ağırlık: `best.pt` (SHA-256 `6bfa1672…c9c9c0`); yedek ağırlıklar repoda tutulmaz.

Veri seti kaynakları (lisanslarıyla): wheelchair-stroller (CC BY 4.0), shopping-cart (CC BY 4.0), mobility-scooter (Public Domain), walker (CC BY 4.0).

### Roboflow doğrulama seti (434 görsel)

| Ölçüt | Eski model | Yeni model |
|---|---|---|
| Doğru tespit | 263 / 434 | **335 / 434** |
| Yanlış kabul | — | **2 / 434** |

Yeni model, eski modele göre **+72 doğru tespit** yaparken yanlış kabulü 2 görselde tutuyor.

### Testler

```bash
py -3.12 -m pytest -q tests
# 90 passed
```

- 90 testin tamamı geçiyor (API, filo, kamera durak seçimi, masaüstü, olay bus, video ses, YOLO filtre, simülasyon repository ve uçtan uca simülasyon akışı).
- `compileall` hatasız.
- Simülasyon testleri SQL Server'a dokunmaz; `tests/conftest.py` içindeki sahte bağlantı kullanılır.
- Test fixture'ında durak adları sentetiktir; gerçek adlar canlı DB doğrulamasında kontrol edilir.
- Uçtan uca doğrulama: `py -3.12 scripts/rampa_ucdan_uca_dogrula.py`
  - `sse=ONAY_TALEBI LogID=100`
  - `rampa=ACILDI`
  - `tk_hatalari=0`

### Canlı sistem kontrolü

- `GET http://127.0.0.1:8000/api/saglik` → `200`
- `GET http://127.0.0.1:8000/api/otobusler` → `200`, **85 araç**
- Backend, kiosk, video istemcisi, Edge paneli ve `/sofor` birlikte çalıştırıldı.

---

## 10. Sınırlamalar — dürüst notlar

Bunları sunumda açıkça söylemek projenin güvenilirliğini artırır:

1. **Rampa donanımı yok.** "Rampa açıldı" mesajı simülasyondur; gerçek röle/motor sürülmez. Yazılım tarafındaki sinyal ve kayıt zinciri gerçektir.
2. **Kimlik doğrulama yok.** `/sofor` ve `/api/rampa-onay` şu an auth'suzdur; üretimde oturum/rol kontrolü eklenmelidir.
3. **Plakaların bir kısmı temsilî.** SAMULAŞ plaka yayınlamadığı için 83 plaka `55 SBB 100–182` olarak üretildi; gerçek plaka değildir.
4. **Model tek kamera açısına bağlı.** Telefonda sandalye karede ~280 px'e küçülünce güven %77–78'e düşer ve %80 eşiğinde reddedilir; testlerde `MIN_GUVEN` düşürülebilir.
5. **Fiziksel ses testi yapılmadı.** Web ve masaüstünün ses ritmi kod düzeyinde aynı; gerçek hoparlörde eşzamanlı test edilmedi.
6. **Sürükle-bırak yok.** `tkinterdnd2` kurulu olmadığı için videolar "Video seç" düğmesiyle alınır.
7. **VoiceStudio henüz uygulamaya bağlı değil.** VoiceStudio kuruldu; dört kadın ses profili denendi ve **Zarif Kadın** (`09e84c67`, hız `0.90`) aday olarak seçildi. Örnek: `C:\Users\MİRAÇ\Desktop\ses_deneme_zarif_90.wav`. Uygulama şu an Edge `speechSynthesis` kullanıyor; VoiceStudio modelinin lisansı CC-BY-NC (ticari olmayan) olduğu için entegrasyon ayrıca değerlendirilmeli.
8. **Simülasyon Merkezi de auth'suzdur ve tek süreç varsayar.** Oturum durumu bellekte tutulur; SSE ve zamanlayıcılar aynı süreçte çalışır. Birden çok uvicorn worker'ı veya farklı makineden erişim için Redis/DB tabanlı bir yayın katmanı gerekir.

---

## 11. Sunum için önerilen 5 dakikalık akış

1. **Problem (30 sn):** Şoför duraktaki tekerlekli sandalyeli yolcuyu gözden kaçırabilir; standart bir talep kanalı yok.
2. **Mimari (45 sn):** Kamera → YOLO → FastAPI → SQL Server → SSE → şoför ekranı. Beş bileşeni tek slaytta göster.
3. **Canlı tespit (90 sn):** `KAMERA_VIDEO_SUNUM.bat` ile videoyu başlat. YOLO kutusunun yalnızca doğrulanmış sandalyeye çizildiğini, insan/bebek arabası/market arabasının elendiğini göster.
4. **Onay ve rampa (60 sn):** Şoför ekranında talebin belirdiğini, sesli uyarıyı ve **Evet → "Rampa açıldı (simülasyon)"** akışını göster. Aynı talebi ikinci kez onaylamayı dene; `409` / "zaten işlendi" cevabını göster.
5. **Rapor ve veri (45 sn):** `/rapor` sayfasında onay/red sayılarını, ortalama güveni ve durak bazlı dağılımı göster. 83 gerçek hat ve 85 araçlık filoyu hatırlat.
6. **Sınırlamalar ve gelecek (30 sn):** Donanım simülasyonu, auth eksikliği, VoiceStudio planı.

### Sunum öncesi kontrol listesi

- [ ] Backend 8000'de ayakta (`/api/saglik` → `ok`)
- [ ] Kiosk açık, doğru plaka seçili
- [ ] Video istemcisi `--dongu` ile çalışıyor ve doğru `--durak` seçili
- [ ] Edge'de `/sofor` açık
- [ ] Ses düğmesi açık, hoparlör sesi duyuluyor
- [ ] Bekleyen log sayısı kontrol edildi (sunumda karışıklık olmasın)
- [ ] İnternet/SAMULAŞ API'si yavaşsa yerel snapshot'ın kullanıldığı biliniyor

---

## 12. Dosya haritası

```
samsun-rampa-uyari/
├── backend/
│   ├── main.py              FastAPI rotaları, SSE, onay mantığı
│   ├── database.py          SQL Server bağlantısı
│   ├── schemas.py           Pydantic istek/cevap modelleri
│   ├── filo.py              SAMULAŞ hat çekimi + temsilî plaka üretimi
│   ├── filo_yenile.py       Idempotent filo güncelleme CLI'si
│   ├── olay_bus.py          SSE olay yayını
│   ├── simulation_repository.py  Simülasyon SQL'i (parametreli)
│   ├── simulation/          Durum makinesi, motor, manager, SSE, senaryolar
│   ├── routers/simulation_router.py  6 simülasyon API'si
│   ├── migrations/          Idempotent SQL göçleri (001 onay, 002 simülasyon)
│   ├── panel.html           Kontrol paneli
│   ├── sofor.html           Şoför onay ekranı
│   ├── rapor.html           İstatistik sayfası
│   ├── simulasyon.html      Simülasyon Merkezi
│   └── veriler/samulas_hatlar.json   83 resmî hat
├── masaustu/
│   ├── sofor_masaustu.py    Kiosk: video + YOLO + onay + ses
│   ├── video_ses.py         VLC tabanlı video sesi
│   └── ses.html             Edge speechSynthesis köprüsü
├── yolo/
│   ├── kamera_istemci.py    Tespit, filtreler, --video/--dongu
│   ├── filtreler.py         Ortak karar zinciri (sınıf/güven/geometri)
│   ├── egitim_v2_ozet.json  25 epoch eğitim metrikleri
│   └── egitim_cpu.py        CPU eğitim betiği
├── scripts/                 Doğrulama ve tanı betikleri
├── tests/                   77 test
├── BASLAT_BACKEND.bat       Backend başlatıcı (8000)
├── BASLAT_MASAUSTU.bat      Kiosk başlatıcı
├── KAMERA_TESTI.bat         Kamera istemcisi başlatıcı
├── KAMERA_VIDEO_SUNUM.bat   Sunum video istemcisi
├── MASAUSTU_VIDEO.bat       Kiosk + video başlatıcı
├── VIDEO_TESTI.bat          Video dosyasıyla tespit testi
├── README.md                Proje özeti ve hızlı başlangıç
├── UYGULAMA_TANITIMI.md     Bu doküman
└── best.pt                  Aktif YOLO model ağırlığı
```

Eğitim çıktıları (`yolo/runs/`), yedek model ağırlıkları, yerel loglar ve veri seti bu repoda tutulmaz; `.gitignore` ile hariç bırakılır.

---

## 13. Kısa sözlük

| Terim | Anlamı |
|---|---|
| **YOLO** | Görüntüdeki nesneleri tek geçişte tespit eden derin öğrenme modeli |
| **Güven skoru** | Modelin "bu kutu hedef sınıftır" eminlik yüzdesi |
| **Ardışık kare** | Aynı nesnenin art arda gelen karelerde doğrulanması |
| **SSE** | Server-Sent Events; sunucudan tarayıcıya tek yönlü canlı akış |
| **Kiosk** | Tam ekran, sadece tek işe odaklı çalışan uygulama |
| **Idempotent** | Aynı işlem tekrar çalıştırıldığında sonucu çoğaltmayan |
| **mAP50** | Ortalama kesinlik; %50 IoU eşiğinde model başarımı |
| **Simülasyon** | Gerçek donanım yerine yazılımsal olarak "açıldı" bilgisinin üretilmesi |

---

### Özet

Bu proje; **gerçek hat verisi**, **eğitilmiş bir YOLO modeli**, **canlı API**, **iki farklı şoför arayüzü** ve **denetlenebilir bir veritabanı**nı tek bir akışta birleştirir. Yapay zekâ yalnızca "kutu çizen" bir demo değil; filtrelerden geçen, şoför onayıyla sonuçlanan ve kayıt bırakan bir karar zincirinin parçasıdır. Fiziksel rampa ve kimlik doğrulama eksikleri bilinçli olarak açıkça belirtilmiştir; yazılım tarafındaki tespit → bildirim → onay → kayıt döngüsü uçtan uca çalışmaktadır.
