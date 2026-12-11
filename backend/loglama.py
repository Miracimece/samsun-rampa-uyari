"""Rotating file logger used by the API and the database dependency."""

import logging
from pathlib import Path
from logging.handlers import RotatingFileHandler

LOG_DOSYASI = Path(__file__).resolve().parent / "logs" / "sistem.log"

_logger = logging.getLogger("rampa")
if not _logger.handlers:
    LOG_DOSYASI.parent.mkdir(parents=True, exist_ok=True)
    _dosya_isleyici = RotatingFileHandler(
        LOG_DOSYASI, maxBytes=1024 * 1024, backupCount=3, encoding="utf-8"
    )
    _dosya_isleyici.setFormatter(
        logging.Formatter("%(asctime)s | %(levelname)s | %(name)s | %(message)s")
    )
    _logger.addHandler(_dosya_isleyici)
    _logger.setLevel(logging.INFO)


def al(ad: str) -> logging.Logger:
    return logging.getLogger(f"rampa.{ad}")
