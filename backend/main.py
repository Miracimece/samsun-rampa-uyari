import asyncio
from contextlib import asynccontextmanager
import json
from pathlib import Path
from typing import List
from pydantic import BaseModel, Field

import pyodbc
from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import (
    HTMLResponse,
    JSONResponse,
    RedirectResponse,
    StreamingResponse,
)

import olay_bus
from database import get_db
from loglama import al
from routers.simulation_router import router as simulation_router
from schemas import (
    DurakBilgi,
    DurakIstatistik,
    GunlukIstatistik,
    IstatistikCevap,
    OtobusBilgi,
    RampaOnayCevap,
    RampaOnayIstek,
    SonTespit,
    TespitCevap,
    TespitIstek,
)
from simulation.detection_service import skor_normalize
from yolo.filtreler import MIN_GUVEN
from simulation.manager import SimulasyonHatasi, yonetici

logger = al("api")


def _simulasyon_kararini_ilet(log_id: int, onay: bool) -> None:
    """Şoför kararını simülasyon motoruna iletir; onay cevabını asla bozmaz."""
    try:
        yonetici.surucu_karari_ulate(log_id, onay)
    except Exception:  # noqa: BLE001 - simülasyon arızası onay akışını düşürmemeli
        logger.exception("Simülasyon kararı iletilemedi (LogID=%s)", log_id)


def _tespit_bilgisi(
    conn: pyodbc.Connection, durak_id: int, otobus_id: int
) -> tuple[str | None, str | None]:
    """Tespit olayına durak adı ve plaka ekler.

    Sesli uyarı olayın kendisinden doğru durağı okuyabilsin diye ad yayında
    taşınır; arayüzler ayrıca `/api/son-tespitler` çağırmak zorunda kalmaz.
    """
    imlec = conn.cursor()
    try:
        imlec.execute(
            "SELECT d.DurakAdi, o.Plaka FROM Duraklar AS d, Otobusler AS o "
            "WHERE d.DurakID = ? AND o.OtobusID = ?",
            durak_id,
            otobus_id,
        )
        satir = imlec.fetchone()
        if satir is None:
            return None, None
        return str(satir[0]), str(satir[1])
    except pyodbc.Error:
        logger.warning("Tespit olayı için durak/plaka okunamadı", exc_info=True)
        return None, None
    finally:
        imlec.close()


BASE_DIR = Path(__file__).resolve().parent
PANEL_HTML_PATH = BASE_DIR / "panel.html"
RAPOR_HTML_PATH = BASE_DIR / "rapor.html"
SOFOR_HTML_PATH = BASE_DIR / "sofor.html"
SIMULASYON_HTML_PATH = BASE_DIR / "simulasyon.html"
HATLAR_JSON_PATH = BASE_DIR / "veriler" / "samulas_hatlar.json"


@asynccontextmanager
async def yasam_dongusu(app: FastAPI):
    """Capture the loop so sync DB handlers can publish SSE events."""
    olay_bus.donguyu_ayarla(asyncio.get_running_loop())
    await yonetici.acilislari_kurtar()
    try:
        yield
    finally:
        await yonetici.kapat()


app = FastAPI(
    title="Rampa Uyarı Sistemi API",
    description=(
        "YOLO tespitlerini kaydeder, şoför arayüzüne rampa bilgisi iletir "
        "ve gerçek donanıma dokunmayan Simülasyon Merkezi sunar."
    ),
    version="1.5.0",
    lifespan=yasam_dongusu,
)

app.include_router(simulation_router)
app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")

class DurakSecimi(BaseModel):
    DurakID: int = Field(gt=0, le=2147483647, strict=True)


class SunumAracSecimi(BaseModel):
    OtobusID: int = Field(gt=0, le=2147483647, strict=True)


@app.get("/api/sunum-baglami")
def sunum_baglami_getir():
    return getattr(app.state, "sunum_baglami", None)


@app.put("/api/sunum-baglami/arac")
def sunum_araci_degistir(secim: SunumAracSecimi, conn=Depends(get_db)):
    baglam = getattr(app.state, "sunum_baglami", None)
    if baglam is None:
        raise HTTPException(status_code=409, detail="Sunum modu etkin değil.")
    cursor = conn.cursor()
    try:
        cursor.execute("SELECT COUNT(*) FROM Otobusler WHERE OtobusID = ?", secim.OtobusID)
        if not cursor.fetchone()[0]:
            raise HTTPException(status_code=404, detail="Araç bulunamadı.")
        if baglam["OtobusID"] == secim.OtobusID:
            return baglam
        yeni = {**baglam, "OtobusID": secim.OtobusID}
        app.state.sunum_baglami = yeni
        olay_bus.yayinla("sunum_baglami", yeni)
        return yeni
    finally:
        cursor.close()


@app.get("/api/secili-durak")
def secili_durak_getir():
    return {"DurakID": getattr(app.state, "secili_durak_id", None)}


@app.put("/api/secili-durak")
def secili_durak_degistir(secim: DurakSecimi, conn=Depends(get_db)):
    cursor = conn.cursor()
    try:
        cursor.execute("SELECT COUNT(*) FROM Duraklar WHERE DurakID = ?", secim.DurakID)
        if not cursor.fetchone()[0]:
            raise HTTPException(status_code=404, detail="Durak bulunamadı.")
        app.state.secili_durak_id = secim.DurakID
        return {"DurakID": secim.DurakID}
    finally:
        cursor.close()


@app.exception_handler(SimulasyonHatasi)
async def simulasyon_hatasi(request: Request, exc: SimulasyonHatasi):
    return JSONResponse(status_code=exc.kod, content={"detail": exc.mesaj})

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/", response_class=HTMLResponse)
def panel():
    if not PANEL_HTML_PATH.exists():
        return HTMLResponse(
            content="<h2>panel.html bulunamadı!</h2>",
            status_code=500,
        )
    html_content = PANEL_HTML_PATH.read_text(encoding="utf-8")
    return HTMLResponse(content=html_content)


@app.get("/rapor", response_class=HTMLResponse)
def rapor():
    if not RAPOR_HTML_PATH.exists():
        return HTMLResponse(
            content="<h2>rapor.html bulunamadı!</h2>",
            status_code=500,
        )
    return HTMLResponse(content=RAPOR_HTML_PATH.read_text(encoding="utf-8"))


@app.get("/hatlar")
def hatlar_sayfasi():
    """Shortcut to the official lines section on the monitoring panel."""
    return RedirectResponse(url="/#hatlar")


@app.get("/sofor", response_class=HTMLResponse)
def sofor_ekrani():
    if not SOFOR_HTML_PATH.exists():
        return HTMLResponse(
            content="<h2>sofor.html bulunamadı!</h2>",
            status_code=500,
        )
    return HTMLResponse(content=SOFOR_HTML_PATH.read_text(encoding="utf-8"))


@app.get("/simulasyon", response_class=HTMLResponse)
def simulasyon_ekrani():
    if not SIMULASYON_HTML_PATH.exists():
        return HTMLResponse(
            content="<h2>simulasyon.html bulunamadı!</h2>",
            status_code=500,
        )
    return HTMLResponse(content=SIMULASYON_HTML_PATH.read_text(encoding="utf-8"))


@app.get("/api/samulas-hatlar")
def samulas_hatlari():
    """Official SAMULAŞ lines, route ends and departure times (static snapshot)."""
    if not HATLAR_JSON_PATH.exists():
        raise HTTPException(status_code=503, detail="SAMULAŞ hat verisi bulunamadı.")
    try:
        return json.loads(HATLAR_JSON_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        logger.error("SAMULAŞ hat verisi okunamadı: %s", e)
        raise HTTPException(status_code=500, detail="Hat verisi okunamadı.")


@app.get("/api/saglik")
def saglik():
    return {"durum": "ok", "surum": "1.5.0"}


@app.post("/api/tespit", response_model=TespitCevap, status_code=201)
def tespit_kaydet(veri: TespitIstek, conn: pyodbc.Connection = Depends(get_db)):
    if veri.Kaynak == 2:
        raise HTTPException(422, "Simülasyon merkezi üzerinden başlatın.")
    ham = veri.YoloGuvenSkoru
    oran = ham if ham <= 1 else ham / 100
    esik = 0.75 if veri.Kaynak == 4 else MIN_GUVEN
    if oran < esik:
        raise HTTPException(422, f"Güven eşiği %{esik * 100:g}. 0–1 oran veya 1 üzeri yüzde girin.")
    skor_kaydedilecek = skor_normalize(ham)

    sorgu = """
        INSERT INTO TespitLoglari
            (DurakID, OtobusID, TespitZamani, YoloGuvenSkoru, RampaAktifEdildi, OnayDurumu, Kaynak)
        OUTPUT INSERTED.LogID
        VALUES (?, ?, GETDATE(), ?, 0, 0, ?)
    """
    cursor = conn.cursor()
    try:
        cursor.execute(sorgu, veri.DurakID, veri.OtobusID, skor_kaydedilecek, veri.Kaynak)
        yeni_log_id = int(cursor.fetchone()[0])
        conn.commit()

        durak_adi, plaka = _tespit_bilgisi(conn, veri.DurakID, veri.OtobusID)
        olay_bus.yayinla(
            "tespit",
            {
                "LogID": yeni_log_id,
                "DurakID": veri.DurakID,
                "DurakAdi": durak_adi,
                "OtobusID": veri.OtobusID,
                "Plaka": plaka,
                "YoloGuvenSkoru": skor_kaydedilecek,
                "Kaynak": veri.Kaynak,
            },
        )

        return TespitCevap(
            basarili=True,
            mesaj="Sürücü onayı bekleniyor",
            LogID=yeni_log_id,
        )

    except pyodbc.IntegrityError as exc:
        conn.rollback()
        if "ck_tespitloglari_kaynak" in str(exc).lower():
            raise HTTPException(
                status_code=503,
                detail="Test kaynağı desteklenmiyor. 003_test_kaynaklari.sql geçişi gerekli.",
            ) from exc
        raise HTTPException(
            status_code=400,
            detail="Geçersiz DurakID veya OtobusID: Kayıt bulunamadı.",
        )
    except pyodbc.Error as e:
        conn.rollback()
        logger.error("Veritabanı hatası (INSERT): %s", e)
        raise HTTPException(status_code=500, detail="Veritabanına kayıt sırasında hata oluştu.")
    except Exception as e:
        conn.rollback()
        logger.error("Beklenmeyen hata: %s", e)
        raise HTTPException(status_code=500, detail="Sunucuda beklenmeyen bir hata oluştu.")
    finally:
        cursor.close()


@app.get("/api/tespit-sayisi")
def tespit_sayisi(conn=Depends(get_db)):
    cursor = conn.cursor()
    try:
        cursor.execute("SELECT COUNT_BIG(*) FROM TespitLoglari")
        return {"toplam": int(cursor.fetchone()[0])}
    finally:
        cursor.close()


@app.get("/api/son-tespitler", response_model=List[SonTespit])
def son_tespitler(
    otobus_id: int | None = Query(default=None, ge=1, le=2147483647),
    bekleyen: bool = False,
    kaynak: str = Query(default="tumu", pattern="^(tumu|gercek|simulasyon|manuel|video)$"),
    conn: pyodbc.Connection = Depends(get_db),
):
    kaynak_id = {"gercek": 1, "simulasyon": 2, "manuel": 3, "video": 4}.get(kaynak)
    kosullar = []
    parametreler = []
    if kaynak_id:
        kosullar.append("t.Kaynak = ?")
        parametreler.append(kaynak_id)
    if otobus_id is not None:
        kosullar.append("t.OtobusID = ?")
        parametreler.append(otobus_id)
    if bekleyen:
        kosullar.append("t.OnayDurumu = 0")
    kosul = "WHERE " + " AND ".join(kosullar) if kosullar else ""
    sorgu = f"""
        SELECT {"TOP 10" if not bekleyen else ""}
            t.LogID,
            d.DurakAdi,
            o.Plaka,
            t.TespitZamani,
            t.YoloGuvenSkoru,
            t.RampaAktifEdildi,
            t.OnayDurumu,
            t.OnayZamani,
            t.Kaynak,
            CASE WHEN t.OnayDurumu = 2 AND EXISTS (
                SELECT 1 FROM SimulasyonOturumlari ss WHERE ss.LogID=t.LogID
                AND ss.Durum IN ('TIMEOUT','CANCELLED','HATA')
            ) THEN 1 ELSE 0 END AS SistemKapatti
        FROM TespitLoglari AS t
        INNER JOIN Duraklar  AS d ON t.DurakID  = d.DurakID
        INNER JOIN Otobusler AS o ON t.OtobusID = o.OtobusID
        {kosul}
        ORDER BY t.TespitZamani DESC, t.LogID DESC
    """
    cursor = conn.cursor()
    try:
        cursor.execute(sorgu, *parametreler)
        satirlar = cursor.fetchall()

        return [
            SonTespit(
                LogID=s.LogID,
                DurakAdi=s.DurakAdi,
                Plaka=s.Plaka,
                TespitZamani=s.TespitZamani,
                YoloGuvenSkoru=float(s.YoloGuvenSkoru),
                RampaAktifEdildi=bool(s.RampaAktifEdildi),
                OnayDurumu=int(s.OnayDurumu),
                OnayZamani=s.OnayZamani,
                SistemKapatti=bool(getattr(s, "SistemKapatti", False)),
                Kaynak=int(getattr(s, "Kaynak", 1) or 1),
            )
            for s in satirlar
        ]

    except pyodbc.Error as e:
        logger.error("Veritabanı hatası (SELECT): %s", e)
        raise HTTPException(status_code=500, detail="Kayıtlar veritabanından okunamadı.")
    except Exception as e:
        logger.error("Beklenmeyen hata: %s", e)
        raise HTTPException(status_code=500, detail="Sunucuda beklenmeyen bir hata oluştu.")
    finally:
        cursor.close()


@app.get("/api/duraklar", response_model=List[DurakBilgi])
def duraklari_getir(conn: pyodbc.Connection = Depends(get_db)):
    sorgu = "SELECT DurakID, DurakAdi, KonumIlce, Koordinat FROM Duraklar ORDER BY DurakAdi ASC"
    cursor = conn.cursor()
    try:
        cursor.execute(sorgu)
        satirlar = cursor.fetchall()
        return [
            DurakBilgi(
                DurakID=s.DurakID,
                DurakAdi=s.DurakAdi,
                KonumIlce=s.KonumIlce,
                Koordinat=s.Koordinat,
            )
            for s in satirlar
        ]
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Duraklar okunamadı: {e}")
    finally:
        cursor.close()


@app.get("/api/otobusler", response_model=List[OtobusBilgi])
def otobusleri_getir(conn: pyodbc.Connection = Depends(get_db)):
    sorgu = "SELECT OtobusID, Plaka, HatKodu FROM Otobusler ORDER BY OtobusID ASC"
    cursor = conn.cursor()
    try:
        cursor.execute(sorgu)
        satirlar = cursor.fetchall()
        return [
            OtobusBilgi(
                OtobusID=s.OtobusID,
                Plaka=s.Plaka,
                HatKodu=s.HatKodu,
            )
            for s in satirlar
        ]
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Otobüsler okunamadı: {e}")
    finally:
        cursor.close()


@app.post("/api/rampa-onay", response_model=RampaOnayCevap)
def rampa_onayla(
    veri: RampaOnayIstek, conn: pyodbc.Connection = Depends(get_db)
):
    onay_durumu = 1 if veri.Onay else 2
    rampa_aktif = 1 if veri.Onay else 0
    cursor = conn.cursor()
    try:
        cursor.execute(
            """
            UPDATE TespitLoglari
            SET OnayDurumu = ?, OnayZamani = GETDATE(), RampaAktifEdildi = ?
            WHERE LogID = ? AND OnayDurumu = 0
            """,
            onay_durumu,
            rampa_aktif,
            veri.LogID,
        )

        if cursor.rowcount == 0:
            cursor.execute(
                "SELECT OnayDurumu FROM TespitLoglari WHERE LogID = ?",
                veri.LogID,
            )
            satir = cursor.fetchone()
            if satir is None:
                raise HTTPException(status_code=404, detail="Log kaydı bulunamadı.")
            if int(satir[0]) == onay_durumu:
                _simulasyon_kararini_ilet(veri.LogID, veri.Onay)
                return RampaOnayCevap(
                    basarili=True,
                    mesaj="Bu kayıt zaten aynı durumda.",
                    LogID=veri.LogID,
                    OnayDurumu=onay_durumu,
                )
            raise HTTPException(
                status_code=409,
                detail="Bu kayıt daha önce farklı bir durumda işlendi.",
            )

        conn.commit()
        mesaj = (
            "Rampa açıldı (simülasyon)." if veri.Onay else "Rampa onayı reddedildi."
        )
        olay_bus.yayinla(
            "onay",
            {
                "LogID": veri.LogID,
                "OnayDurumu": onay_durumu,
                "RampaAktifEdildi": bool(rampa_aktif),
                "mesaj": mesaj,
            },
        )
        _simulasyon_kararini_ilet(veri.LogID, veri.Onay)
        return RampaOnayCevap(
            basarili=True,
            mesaj=mesaj,
            LogID=veri.LogID,
            OnayDurumu=onay_durumu,
        )
    except HTTPException:
        conn.rollback()
        raise
    except pyodbc.Error as e:
        conn.rollback()
        logger.error("Veritabanı hatası (ONAY): %s", e)
        raise HTTPException(status_code=500, detail="Onay kaydedilemedi.")
    except Exception as e:
        conn.rollback()
        logger.error("Beklenmeyen hata (ONAY): %s", e)
        raise HTTPException(status_code=500, detail="Sunucuda beklenmeyen bir hata oluştu.")
    finally:
        cursor.close()


@app.get("/api/olaylar")
async def olaylar():
    """Server-Sent Events stream for real-time driver notifications."""
    return StreamingResponse(
        olay_bus.olay_akisi(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@app.get("/api/istatistikler", response_model=IstatistikCevap)
def istatistikler(
    gun: int = Query(default=7, ge=1, le=365),
    kaynak: str = Query(default="tumu", pattern="^(tumu|gercek|simulasyon|manuel|video)$"),
    conn: pyodbc.Connection = Depends(get_db),
):
    kaynak_id = {"gercek": 1, "simulasyon": 2, "manuel": 3, "video": 4}.get(kaynak)
    ozet_ek = "AND Kaynak = ?" if kaynak_id else ""
    gunluk_ek = "AND Kaynak = ?" if kaynak_id else ""
    durak_ek = "AND t.Kaynak = ?" if kaynak_id else ""
    ozet_sorgu = f"""
        SELECT
            COUNT(*) AS Toplam,
            COALESCE(SUM(CASE WHEN OnayDurumu = 1 THEN 1 ELSE 0 END), 0) AS Onaylanan,
            COALESCE(SUM(CASE WHEN OnayDurumu = 2 THEN 1 ELSE 0 END), 0) AS Reddedilen,
            COALESCE(SUM(CASE WHEN OnayDurumu = 0 THEN 1 ELSE 0 END), 0) AS Bekleyen,
            COALESCE(AVG(YoloGuvenSkoru), 0) AS OrtalamaGuven,
            COUNT(CASE WHEN OnayDurumu=2 AND syslog.LogID IS NOT NULL THEN 1 END)
        FROM TespitLoglari t
        LEFT JOIN (SELECT DISTINCT LogID FROM SimulasyonOturumlari
                   WHERE Durum IN ('TIMEOUT','CANCELLED','HATA')) syslog ON syslog.LogID=t.LogID
        WHERE TespitZamani >= DATEADD(DAY, -?, GETDATE()) {ozet_ek}
    """
    gunluk_sorgu = f"""
        SELECT
            CAST(TespitZamani AS date) AS Tarih,
            COUNT(*) AS Toplam,
            SUM(CASE WHEN OnayDurumu = 1 THEN 1 ELSE 0 END) AS Onaylanan
        FROM TespitLoglari
        WHERE TespitZamani >= DATEADD(DAY, -?, GETDATE()) {gunluk_ek}
        GROUP BY CAST(TespitZamani AS date)
        ORDER BY Tarih ASC
    """
    durak_sorgu = f"""
        SELECT TOP 5
            d.DurakAdi,
            COUNT(*) AS Toplam,
            SUM(CASE WHEN t.OnayDurumu = 1 THEN 1 ELSE 0 END) AS Onaylanan
        FROM TespitLoglari AS t
        INNER JOIN Duraklar AS d ON t.DurakID = d.DurakID
        WHERE t.TespitZamani >= DATEADD(DAY, -?, GETDATE()) {durak_ek}
        GROUP BY d.DurakAdi
        ORDER BY Toplam DESC
    """
    sim_sorgu = """
        SELECT COUNT(*) FROM TespitLoglari
        WHERE Kaynak = 2 AND TespitZamani >= DATEADD(DAY, -?, GETDATE())
    """
    cursor = conn.cursor()
    try:
        if kaynak_id:
            cursor.execute(ozet_sorgu, gun, kaynak_id)
        else:
            cursor.execute(ozet_sorgu, gun)
        ozet = cursor.fetchone()
        if kaynak_id:
            cursor.execute(gunluk_sorgu, gun, kaynak_id)
        else:
            cursor.execute(gunluk_sorgu, gun)
        gunluk_satirlar = cursor.fetchall()
        if kaynak_id:
            cursor.execute(durak_sorgu, gun, kaynak_id)
        else:
            cursor.execute(durak_sorgu, gun)
        durak_satirlar = cursor.fetchall()
        cursor.execute(sim_sorgu, gun)
        simulasyon_sayisi = int(cursor.fetchone()[0])

        return IstatistikCevap(
            gun=gun,
            toplamTespit=int(ozet[0]),
            onaylanan=int(ozet[1]),
            reddedilen=int(ozet[2]) - int(ozet[5]),
            otomatikKapanan=int(ozet[5]),
            bekleyen=int(ozet[3]),
            ortalamaGuven=round(float(ozet[4]), 2),
            gunlukSeri=[
                GunlukIstatistik(
                    Tarih=(
                        s[0].isoformat()
                        if hasattr(s[0], "isoformat")
                        else str(s[0])
                    ),
                    Toplam=int(s[1]),
                    Onaylanan=int(s[2] or 0),
                )
                for s in gunluk_satirlar
            ],
            durakBazli=[
                DurakIstatistik(
                    DurakAdi=s[0],
                    Toplam=int(s[1]),
                    Onaylanan=int(s[2] or 0),
                )
                for s in durak_satirlar
            ],
            kaynak=kaynak,
            simulasyonSayisi=simulasyon_sayisi,
        )
    except pyodbc.Error as e:
        logger.error("Veritabanı hatası (İSTATİSTİK): %s", e)
        raise HTTPException(status_code=500, detail="İstatistikler okunamadı.")
    except Exception as e:
        logger.error("Beklenmeyen hata (İSTATİSTİK): %s", e)
        raise HTTPException(status_code=500, detail="Sunucuda beklenmeyen bir hata oluştu.")
    finally:
        cursor.close()
