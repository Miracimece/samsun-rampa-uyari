import os
import pyodbc
from fastapi import HTTPException

from loglama import al

logger = al("veritabani")

CONNECTION_STRING = os.getenv(
    "DB_CONNECTION_STRING",
    "DRIVER={ODBC Driver 17 for SQL Server};"
    "SERVER=.\\SQLEXPRESS;"
    "DATABASE=SamsunRampaOtomasyonDB;"
    "Trusted_Connection=yes;"
)


def baglanti_olustur():
    """Arka plan görevleri için get_db() dışında bağlantı açar.

    FastAPI bağımlılığı istek ömrüne bağlı olduğu için SSE/uzun süren
    simülasyon görevleri kendi bağlantısını açıp kapatır.
    """
    return pyodbc.connect(CONNECTION_STRING, timeout=5)


def get_db():
    try:
        conn = baglanti_olustur()
    except pyodbc.Error as e:
        logger.error("Veritabanına bağlanılamadı: %s", e)
        raise HTTPException(
            status_code=503,
            detail="Veritabanı bağlantısı kurulamadı. Lütfen daha sonra tekrar deneyin.",
        )

    try:
        yield conn
    finally:
        conn.close()
