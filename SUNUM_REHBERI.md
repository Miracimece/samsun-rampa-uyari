# Sunum için hızlı rehber

## Sunumdan önce

1. Bu bilgisayarda SQL Server çalışıyor olmalı. Proje klasöründeki
   `SUNUM_BASLAT.bat` dosyasını açın.
2. Açılan pencereden **Tam ekran**
   veya **Ayarlanabilir pencere** seçin. Ayarlanabilir pencere seçilirse şoför penceresinde
   `Windows + Sağ Ok`, panel penceresinde `Windows + Sol Ok` ile yan yana
   yerleştirebilir, pencere kenarlarını sürükleyerek boyutu değiştirebilirsiniz.
   Şoför ekranında `F11` tam ekranı açar/kapatır.
   Masaüstü ekranındaki **Ayarlar** ile pencere boyutunu ve yazı ölçeğini
   değiştirebilirsiniz. Dar görünümde video ve onay alanları için kaydırın.
   Betik paneli açar ve
   masaüstü şoför ekranını başlatır. Sunum videosunu masaüstü ekranından başlatın.
   Video başlamadan önce web panelindeki **Hedef Durak** veya masaüstündeki
   **Durak** listesinden seçim yapın. İki ekran aynı seçimi paylaşır; video
   görüntüsünden durak otomatik belirlenmez.
3. **Önemli:** Sunum başlatıcısı, masaüstü ekranında yalnızca başlatma
   sonrasındaki yeni talepleri gösterir. Önceden bekleyen talepler silinmez,
   değiştirilmez; bu yüzden bu mod gerçek operasyon için kullanılmamalıdır.
   Panelin üst uyarısı da masaüstünde seçili aracı ve aynı başlangıç sınırını
   izler. Eski veya başka araçlara ait bekleyen kayıt sayısı panelde belirtilir;
   kayıtlar listede ve raporlarda korunur.
4. Sesli uyarı ve video sesini hoparlörden önceden kontrol edin. Web panelinde
   ses varsayılan olarak kapalı olabilir; düğmeyle açın.
5. 8000 portunda başka bir uygulama varsa, yalnızca başka bir Rampa backend'i
   olmadığına eminseniz açılan onay penceresinde devam edin. Diğer uygulama
   kapatılmaz. Rampa backend'i zaten çalışıyorsa ikinci örnek başlatılmaz.

## Gösterim sırası

1. **Problem:** Durakta bekleyen tekerlekli sandalyeli yolcunun fark edilmesi
   ve şoföre bildirilmesi.
2. **Tespit:** Video/kamera görüntüsü YOLO ile işlenir; uygun tespit API'ye
   gönderilir. Sunumda video kaydı test kaynağı olarak işaretlenir.
3. **Bildirim:** Panel ve şoför ekranında durak ve araç bilgisi gösterilir;
   ses açıksa uyarı duyulur.
4. **Şoför kararı:** Şoför talebi onaylar veya reddeder. Onaydan sonra
   gösterilen rampa açılışı **yalnızca simülasyondur**.
5. **Rapor:** `/rapor` ekranında kayıtları ve kaynak filtrelerini gösterin.
   İsterseniz `/simulasyon` ekranında kamerasız akışı da gösterin.

## Açıkça söylenecek sınırlar

- Fiziksel rampa, motor veya röle kontrol edilmiyor.
- Bu sürüm prototiptir; kimlik doğrulama ve gerçek saha güvenlik
  entegrasyonu henüz yoktur.
- Videodan yapılan tespit gerçek yolcu/saha tespiti değildir.
- Web yazı tipleri ve simgeleri yereldir; resmî SAMULAŞ bağlantısını açmak
  ise internet gerektirir.

## Son kontrol sonuçları

18 Aralık 2026: `98 passed, 1 skipped`; atlanan video provası ayrıca gerçek
model ve mevcut sunum videosuyla çalıştırıldı: `1 passed`, 5. karede tespit.
Arayüz testleri: 3/3. SQL bağlantısı, gerekli 003 geçişi ve panel/API
adresleri kontrol edildi. Gerçek hoparlör, kamera ve kullanıcı arayüzüyle
uçtan uca sunum bu kontrolde fiziksel olarak denenmedi.
