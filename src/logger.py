"""
KVKK uyumlu yerel olay ve hata günlüğü (Monitor / Logging).

Gizlilik ilkeleri (NFR-02 / FR-06):
- Günlüğe ASLA kamera görüntüsü, vücut nokta koordinatları, duruş oranları veya kişisel
  kimlik verisi yazılmaz.
- Yalnızca uygulama başlangıcı, kamera açılış/hata durumu, kalibrasyon sonucu, CSV dışa
  aktarma ve beklenmedik teknik istisnalar kaydedilir.
- Boyut sınırı: RotatingFileHandler ile en fazla 512 KB + 2 yedek dosya.
- KVKK veri silme (wipe_log_files) çağrıldığında açık dosya tanıtıcıları kapatılıp
  tüm günlük dosyaları diskten kalıcı olarak temizlenir (Windows dosya kilidi uyumlu).
"""

from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import List, Optional

from src.config import default_db_path

LOGGER_NAME = "ergonomi_asistani"
LOG_FILENAME = "ergonomi.log"
MAX_LOG_BYTES = 512 * 1024  # 512 KB
BACKUP_COUNT = 2


def _ensure_null_handler(logger: logging.Logger) -> None:
    if not any(isinstance(h, logging.NullHandler) for h in logger.handlers):
        logger.addHandler(logging.NullHandler())


def get_logger() -> logging.Logger:
    """Uygulama günlüğünü döndürür (yapılandırılmadıysa sessiz NullHandler ile çalışır)."""
    logger = logging.getLogger(LOGGER_NAME)
    logger.propagate = False
    _ensure_null_handler(logger)
    return logger


def log_file_paths(log_dir: Path) -> List[Path]:
    """Belirtilen klasördeki ana günlük ve rotasyon yedeklerinin yollarını döndürür."""
    base = Path(log_dir) / LOG_FILENAME
    candidates = [base] + [Path(f"{base}.{i}") for i in range(1, BACKUP_COUNT + 1)]
    return [p for p in candidates if p.exists()]


def close_log_handlers(log_dir: Optional[Path] = None) -> None:
    """Açık RotatingFileHandler tanıtıcılarını kapatıp ayırır (Windows silme kilidi önlemi)."""
    logger = logging.getLogger(LOGGER_NAME)
    target_dir = Path(log_dir).resolve() if log_dir is not None else None

    for handler in list(logger.handlers):
        if isinstance(handler, logging.FileHandler):
            try:
                handler_dir = Path(handler.baseFilename).resolve().parent
            except Exception:
                handler_dir = None
            if target_dir is None or handler_dir == target_dir:
                logger.removeHandler(handler)
                try:
                    handler.flush()
                    handler.close()
                except Exception:
                    pass
    _ensure_null_handler(logger)


def setup_logger(log_dir: Optional[Path] = None) -> logging.Logger:
    """
    Veri tabanı ile aynı kullanıcı veri klasöründe (ergonomi.log) döngüsel günlük kurar.
    Salt-okunur veya erişilemeyen bir dizinde hata fırlatmadan sessiz moda düşer.
    """
    logger = get_logger()
    logger.setLevel(logging.INFO)

    resolved_dir = Path(log_dir) if log_dir is not None else default_db_path().parent
    close_log_handlers()

    try:
        resolved_dir.mkdir(parents=True, exist_ok=True)
        log_path = resolved_dir / LOG_FILENAME
        handler = RotatingFileHandler(
            filename=str(log_path),
            maxBytes=MAX_LOG_BYTES,
            backupCount=BACKUP_COUNT,
            encoding="utf-8",
        )
        formatter = logging.Formatter(
            fmt="%(asctime)s | %(levelname)s | %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )
        handler.setFormatter(formatter)
        logger.addHandler(handler)
    except OSError:
        # Yazılamayan ortamda uygulamayı durdurma; NullHandler devrede kalır
        pass

    return logger


def wipe_log_files(log_dir: Optional[Path] = None) -> None:
    """KVKK veri silme kapsamında günlük tanıtıcılarını kapatır ve ergonomi.log* dosyalarını siler."""
    target_dir = Path(log_dir) if log_dir is not None else default_db_path().parent
    close_log_handlers(target_dir)
    base = target_dir / LOG_FILENAME
    for candidate in [base] + [Path(f"{base}.{i}") for i in range(1, BACKUP_COUNT + 1)]:
        try:
            candidate.unlink(missing_ok=True)
        except OSError:
            pass
