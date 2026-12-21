# Windows Şoför Masaüstü Onay Ekranı

Web'deki `/sofor` ekranı kalır; bu uygulama ek bir **tam ekran kiosk**tur.
Arayüz CustomTkinter 6.0 ile sıfırdan tasarlanmış, `backend/panel.html`'in
varsayılan **açık kurumsal** temasını kullanır. Amaç operasyondur: tespit
gelince doğru veriyi göstermek ve tek net aksiyonu hızlıca aldırmaktır.

## Kurulum

```bat
py -3.12 -m pip install -r masaustu\requirements.txt
```

`requests` zaten `backend\requirements.txt` içindedir.

## Çalıştırma

Backend ayakta iken:

```bat
py -3.12 masaustu\sofor_masaustu.py
```

Üst çubuktaki **Ayarlar** düğmesinden pencere boyutu ve yazı/arayüz ölçeği
seçilebilir. Bu ayarlar Windows'un monitör çözünürlüğünü değiştirmez; pencere
boyutunu kullanılabilir ekranla sınırlar. Dar pencerede bölümler alt alta
geçer ve kaydırılabilir; gerekirse onay ve video alanlarına kaydırın.
Tam ekranı açıp kapatmak için `F11` kullanın.

Gerekirse ortam değişkenleri:

```bat
set API_URL=http://127.0.0.1:8000
set RAMPA_BEKLEME_SANIYE=10
py -3.12 masaustu\sofor_masaustu.py
```

## Tasarım

- Palet (`backend/panel.html` açık tema): `#f4f6fa` zemin, `#ffffff` yüzeyler,
  `#f8fafc` veri şeridi, `#e2e8f0` kenar, `#0f172a` başlık, `#334155` gövde,
  `#64748b` ikincil metin; ana mavi `#0284c7`, onay yeşili `#059669`,
  red `#dc2626`, uyarı `#d97706`.
- Tipografi: Windows sistem fontu **Segoe UI**; saat/sayaç ve kayıt no gibi
  sayısal alanlar **Consolas** (tabular rakamlar).
- Üst çubuk: beyaz zemin, mavi monogram, kurumsal wordmark, dijital saat ve
  bağlantı rozeti; altında 1px ayırıcı çizgi. Dekoratif gradyan yok.
- Sol ana panel: "Rampa onayı" başlığı, araç seçimi, durum alanı (simge +
  başlık + açıklama + dev sayaç), tek çerçeveli 5 sütunlu veri şeridi,
  ilerleme çubuklu bekleme süresi, dolu yeşil **Evet** / çerçeveli kırmızı
  **Hayır** butonları.
- Sağ panel: sistem durumu satırları, canlı kamera önizlemesi, kısayollar ve
  simülasyon uyarısı. Önizlemenin altında **Video seç**, **Başlat/Durdur**,
  **Sesi kıs/aç** ve **Kameraya dön** düğmeleri bulunur. **Sesi kıs** yalnızca
  video akışının sesini kapatır (uyarı bipi ve konuşma etkilenmez); **Kameraya
  dön** videoyu durdurup canlı kamera görüntüsüne geçer. Gruplama boşluk ve
  hizalama ile yapılır; gereksiz kart ve rozet yoktur.
- Durumlar: talep yok / talep var / gönderiliyor / açıldı / reddedildi /
  gönderilemedi / API yok; renk tek başına anlam taşımaz, simge ve yazı da
  değişir. Nabız animasyonu kaldırıldı.
- Tam ekran kiosk; **F11** ile aç/kapat, **Ctrl+Q** ile çık.
- Klavye: **Enter** onaylar, **Esc** reddeder.

## Davranış

- SSE (`/api/olaylar`) üzerinden `tespit` olayı gelir; seçili araca aitse
  pencere öne çıkar ve `backend/panel.html` ile **aynı uyarı** çalar:
  3 x 1000 Hz / 180 ms bip (0.3 sn aralık) + 1 sn sonra aynı Türkçe metin
  ("Dikkat! … durağında engelli yolcu bekliyor. Şoför ekranında onay
  bekleniyor."). Konuşma, sitenin kullandığı **Edge `speechSynthesis`**
  motorunda `tr-TR` ile yapılır (`masaustu/ses.html`); gizli Edge penceresi
  kullanılır, yeni pip paketi gerekmez. Ses listesi gecikirse konuşma
  sesler hazır olunca başlar. Onay gönderilemediğinde ve
  sonuç gösterildiğinde tek kısa bip çalar; konuşma tekrarlanmaz.
- Şoför **Evet · Rampayı aç** veya **Hayır · Rampayı açma** seçer.
- EVET sonrası **RAMPA AÇILDI (SİMÜLASYON)** ve geri sayım görünür;
  süre bitince ekran "Rampa talebi bekleniyor" durumuna döner.
- HAYIR sonrası red mesajı ve geri sayım görünür.
- Onay aynı `POST /api/rampa-onay` endpoint'ine gider; web ekranı ile aynı
  veritabanı kaydı kullanılır.
- Video önizlemesi: **Video seç** ile dosya alınır, **Başlat** ile YOLO
  işaretlemesi ve VLC ses akışı başlar. **Durdur** oynatmayı bitirir;
  **Sesi kıs/aç** yalnızca videonun sesini yönetir; **Kameraya dön** ise
  videoyu durdurup canlı kamera önizlemesini yeniden başlatır. Kamera yoksa
  panel bunu açıkça belirtir ve uygulama çalışmaya devam eder. Kamera
  önizlemesi yalnızca görsel bilgidir; tespit yine `yolo/kamera_istemci.py`
  tarafından yapılır.
- Rampa açılması simülasyondur; gerçek donanım kontrol edilmez.

Araç seçimi `%APPDATA%\SamsunRampa\sofor_config.json` dosyasında saklanır.

## Otomatik test

Gerçek kullanıcı etkileşimi olmadan akışı doğrulamak için:

```bat
py -3.12 masaustu\sofor_masaustu.py --otomatik-onay
```

Bu mod yalnızca test içindir; talep gelince EVET seçer.
