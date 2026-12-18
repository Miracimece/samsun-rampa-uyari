"""API contract tests for detection, driver confirmation and reporting."""

TESPIT = {"DurakID": 4, "OtobusID": 1, "YoloGuvenSkoru": 0.92}


def tespit_olustur(client):
    cevap = client.post("/api/tespit", json=TESPIT)
    assert cevap.status_code == 201, cevap.text
    return cevap.json()["LogID"]


def test_tespit_bekleyen_durumda_kaydedilir(client, conn):
    cevap = client.post("/api/tespit", json=TESPIT)

    assert cevap.status_code == 201
    govde = cevap.json()
    assert govde["basarili"] is True
    assert govde["mesaj"] == "Sürücü onayı bekleniyor"
    assert govde["LogID"] == 1

    kayit = conn.kayitlar[1]
    assert kayit["YoloGuvenSkoru"] == 92.0
    assert kayit["OnayDurumu"] == 0
    assert kayit["RampaAktifEdildi"] == 0

    # Açılış kurtarması önce bir SELECT çalıştırır; INSERT'i ada göre bul.
    insert = next(
        s
        for s, _ in conn.sorgular
        if s.upper().startswith("INSERT INTO TESPITLOGLARI")
    )
    assert "VALUES (?, ?, GETDATE(), ?, 0, 0, ?)" in insert


def test_yuzde_skor_donusume_ugramaz(client, conn):
    client.post("/api/tespit", json={**TESPIT, "YoloGuvenSkoru": 87.5})
    assert conn.kayitlar[1]["YoloGuvenSkoru"] == 87.5


def test_tespit_olayi_durak_adini_tasir(client, monkeypatch):
    import main as backend_main

    olaylar = []
    monkeypatch.setattr(
        backend_main.olay_bus,
        "yayinla",
        lambda tur, veri: olaylar.append((tur, veri)),
    )

    cevap = client.post("/api/tespit", json=TESPIT)
    assert cevap.status_code == 201

    tur, veri = olaylar[-1]
    assert tur == "tespit"
    assert veri["DurakID"] == 4
    assert veri["DurakAdi"] == "Canik Belediyesi"
    assert veri["Plaka"] == "55 SBB 011"


def test_baska_durak_icin_dogru_ad_yayinlanir(client, monkeypatch):
    import main as backend_main

    olaylar = []
    monkeypatch.setattr(
        backend_main.olay_bus,
        "yayinla",
        lambda tur, veri: olaylar.append((tur, veri)),
    )

    cevap = client.post("/api/tespit", json={**TESPIT, "DurakID": 1})
    assert cevap.status_code == 201

    _, veri = olaylar[-1]
    assert veri["DurakID"] == 1
    assert veri["DurakAdi"] == "Atatürk Caddesi"


def test_gecersiz_skor_red_edilir(client):
    cevap = client.post("/api/tespit", json={**TESPIT, "YoloGuvenSkoru": 101})
    assert cevap.status_code == 422


def test_onay_rampayi_simule_eder_ve_idempotenttir(client, conn):
    log_id = tespit_olustur(client)

    cevap = client.post("/api/rampa-onay", json={"LogID": log_id, "Onay": True})
    assert cevap.status_code == 200, cevap.text
    assert cevap.json()["OnayDurumu"] == 1
    assert "simülasyon" in cevap.json()["mesaj"].lower()
    assert conn.kayitlar[log_id]["RampaAktifEdildi"] == 1
    assert conn.kayitlar[log_id]["OnayZamani"] is not None

    tekrar = client.post("/api/rampa-onay", json={"LogID": log_id, "Onay": True})
    assert tekrar.status_code == 200
    assert "zaten" in tekrar.json()["mesaj"]

    carpisma = client.post("/api/rampa-onay", json={"LogID": log_id, "Onay": False})
    assert carpisma.status_code == 409


def test_reddetme_rampayi_acmaz(client, conn):
    log_id = tespit_olustur(client)

    cevap = client.post("/api/rampa-onay", json={"LogID": log_id, "Onay": False})

    assert cevap.status_code == 200
    assert cevap.json()["OnayDurumu"] == 2
    assert conn.kayitlar[log_id]["RampaAktifEdildi"] == 0


def test_olmayan_log_onayi_404_doner(client):
    cevap = client.post("/api/rampa-onay", json={"LogID": 999, "Onay": True})
    assert cevap.status_code == 404


def test_son_tespitler_onay_durumunu_tasir(client):
    log_id = tespit_olustur(client)
    client.post("/api/rampa-onay", json={"LogID": log_id, "Onay": True})

    cevap = client.get("/api/son-tespitler")

    assert cevap.status_code == 200
    kayit = cevap.json()[0]
    assert kayit["LogID"] == log_id
    assert kayit["OnayDurumu"] == 1
    assert kayit["RampaAktifEdildi"] is True
    assert kayit["OnayZamani"] is not None


def test_istatistikler_ogrup_doner(client):
    birinci = tespit_olustur(client)
    ikinci = tespit_olustur(client)
    client.post("/api/rampa-onay", json={"LogID": birinci, "Onay": True})
    client.post("/api/rampa-onay", json={"LogID": ikinci, "Onay": False})

    cevap = client.get("/api/istatistikler?gun=7")

    assert cevap.status_code == 200
    govde = cevap.json()
    assert govde["gun"] == 7
    assert govde["toplamTespit"] == 2
    assert govde["onaylanan"] == 1
    assert govde["reddedilen"] == 1
    assert govde["bekleyen"] == 0
    assert govde["ortalamaGuven"] == 92.0
    assert govde["gunlukSeri"][0]["Onaylanan"] == 1
    assert govde["durakBazli"][0]["DurakAdi"] == "Atatürk Caddesi"


def test_istatistik_gun_siniri(client):
    assert client.get("/api/istatistikler?gun=0").status_code == 422
    assert client.get("/api/istatistikler?gun=366").status_code == 422


def test_saglik_ve_sse_rotasi(client):
    assert client.get("/api/saglik").json()["durum"] == "ok"
    yollar = client.get("/openapi.json").json()["paths"]
    assert "/api/olaylar" in yollar
    assert "/api/rampa-onay" in yollar
    assert "/sofor" in yollar
    assert "/hatlar" in yollar
    assert "/api/samulas-hatlar" in yollar


def test_sofor_ekrani_ayri_sayfa(client):
    cevap = client.get("/sofor")

    assert cevap.status_code == 200
    assert "Şoför Rampa Onay Ekranı" in cevap.text
    assert "/api/rampa-onay" in cevap.text


def test_hatlar_kisayolu_ana_paneldeki_bolume_gider(client):
    cevap = client.get("/hatlar", follow_redirects=False)

    assert cevap.status_code == 307
    assert cevap.headers["location"] == "/#hatlar"


def test_resmi_samulas_hatlari(client):
    cevap = client.get("/api/samulas-hatlar")

    assert cevap.status_code == 200, cevap.text
    govde = cevap.json()
    assert govde["kaynak"] == "https://samulas.com.tr/otobusler"
    assert len(govde["hatlar"]) >= 80
    assert all("ad" in h and "saatler" in h for h in govde["hatlar"])


def test_simulasyon_formu_resmi_hatlari_secenek_olarak_ekliyor(client):
    cevap = client.get("/")

    assert cevap.status_code == 200
    assert "SAMULAŞ resmi hatlar" in cevap.text
    assert "plakalar temsili" in cevap.text
    assert "simulasyonSecenekleriniCiz" in cevap.text
    assert 'id="secimNotu"' in cevap.text


def test_bekleyen_arac_filtreleri_limitten_once_uygulanir(client, conn):
    ilk = tespit_olustur(client)
    for _ in range(11):
        conn.kayitlar[tespit_olustur(client)]["OnayDurumu"] = 1
    for _ in range(11):
        client.post("/api/tespit", json={**TESPIT, "OtobusID": 2}).raise_for_status()
    url = "/api/son-tespitler"
    assert len(client.get(url).json()) == 10
    assert client.get(url + "?otobus_id=1").json()[0]["LogID"] == 12
    filtre = "?otobus_id=1&bekleyen=true&kaynak="
    assert [r["LogID"] for r in client.get(url + filtre + "gercek").json()] == [ilk]
    assert client.get(url + filtre + "simulasyon").json() == []


def test_gecersiz_arac_filtresi(client):
    assert client.get("/api/son-tespitler?otobus_id=0").status_code == 422


def test_gecersiz_tur_ve_esik(client, conn):
    for alan, deger in [('OtobusID', True), ('DurakID', 2**31), ('Kaynak', 2),
                        ('YoloGuvenSkoru', True), ('YoloGuvenSkoru', 0.79999),
                        ('YoloGuvenSkoru', 1.01)]:
        assert client.post('/api/tespit', json={**TESPIT, alan: deger}).status_code == 422
    assert not conn.kayitlar
    for log, onay in [(True, True), (1, 'off')]:
        assert client.post('/api/rampa-onay', json={'LogID': log, 'Onay': onay}).status_code == 422


def test_kaynaklar_ve_sayac(client, conn):
    conn.next_id = 25
    for kaynak, ad, skor in [(3, 'manuel', 80), (4, 'video', 0.75)]:
        client.post('/api/tespit', json={**TESPIT, 'Kaynak': kaynak,
                                         'YoloGuvenSkoru': skor}).raise_for_status()
        assert client.get('/api/son-tespitler?kaynak='+ad).json()[0]['Kaynak'] == kaynak
        assert client.get('/api/istatistikler?kaynak='+ad).json()['toplamTespit'] == 1
    assert client.get('/api/tespit-sayisi').json()['toplam'] == 2
    assert client.get('/api/son-tespitler?kaynak=gercek').json() == []


def test_bekleyen_kayitlar_on_ile_sinirlanmaz(client):
    for _ in range(13):
        tespit_olustur(client)
    assert len(client.get('/api/son-tespitler?bekleyen=true').json()) == 13


def test_eksik_gecis_mesaji(client, conn, monkeypatch):
    import pyodbc
    from unittest.mock import Mock
    cursor = Mock()
    cursor.execute.side_effect = pyodbc.IntegrityError("CK_TespitLoglari_Kaynak")
    monkeypatch.setattr(conn, "cursor", lambda: cursor)
    cevap = client.post("/api/tespit", json={**TESPIT, "Kaynak": 3})
    assert cevap.status_code == 503
    assert "003_test_kaynaklari.sql" in cevap.json()["detail"]
    monkeypatch.undo()
