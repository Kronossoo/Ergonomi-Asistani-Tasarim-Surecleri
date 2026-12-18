"""Ayrıntılı günlük rapor (yerel gün, süreler, seri, saatlik ortalama) testleri."""

from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from src.database import LocalDatabase

DAY = "2024-12-04"


def _add(db: LocalDatabase, hh: int, mm: int, score: int, violation: str = "none",
         alert: int = 0, day: str = DAY) -> None:
    """Yerel saate göre verilen zamanda bir duruş kaydı ekler (uygulamanın yazdığı biçimde)."""
    local = datetime.strptime(f"{day} {hh:02d}:{mm:02d}", "%Y-%m-%d %H:%M").astimezone()
    utc = local.astimezone(timezone.utc)
    db._conn.execute(
        """INSERT INTO durus_loglari (zaman_damgasi, tarih, durus_skoru, burun_omuz_dusus,
           omuz_genislik_orani, omuz_egim_farki, ihlal_turu, uyari_gonderildi)
           VALUES (?, ?, ?, 0, 1, 0, ?, ?)""",
        (utc.isoformat(), utc.strftime("%Y-%m-%d"), score, violation, alert),
    )
    db._conn.commit()


@pytest.fixture
def db(tmp_path: Path):
    database = LocalDatabase(tmp_path / "report.db")
    yield database
    database.close()


def test_empty_day(db: LocalDatabase):
    s = db.get_daily_summary(DAY)
    assert s["kayit_sayisi"] == 0
    assert s["izleme_sn"] == 0 and s["duzgun_yuzde"] == 0
    assert s["tarih_tr"] == "04.12.2024"
    assert s["en_sik_ihlal"] == "none"


def test_durations_streak_and_violation_time(db: LocalDatabase):
    # 09:00–09:04 düzgün (5 dk), 09:05–09:06 kambur (2 dk), 09:07–09:09 düzgün (3 dk)
    for m in range(5):
        _add(db, 9, m, 90)
    _add(db, 9, 5, 40, "slouching", alert=1)
    _add(db, 9, 6, 45, "slouching")
    for m in range(7, 10):
        _add(db, 9, m, 85)

    s = db.get_daily_summary(DAY)
    assert s["kayit_sayisi"] == 10
    assert s["izleme_sn"] == 10 * 60
    assert s["duzgun_sn"] == 8 * 60
    assert s["duzgun_yuzde"] == 80
    assert s["en_uzun_seri_sn"] == 5 * 60
    assert s["ihlal_sureleri_sn"] == {"slouching": 2 * 60}
    assert s["en_sik_ihlal"] == "slouching"
    assert s["toplam_uyari"] == 1
    assert s["min_skor"] == 40


def test_gap_means_monitoring_stopped(db: LocalDatabase):
    # 10:00–10:02 izleme, 2 saat ara, 12:00–12:01 izleme: aradaki süre sayılmaz, seri kopar
    for m in range(3):
        _add(db, 10, m, 90)
    for m in range(2):
        _add(db, 12, m, 90)

    s = db.get_daily_summary(DAY)
    assert s["izleme_sn"] == 5 * 60
    assert s["en_uzun_seri_sn"] == 3 * 60


def test_records_with_same_timestamp(db: LocalDatabase):
    # Uyarı kaydı ile dakikalık kayıt aynı ana düşebilir
    _add(db, 9, 0, 90)
    _add(db, 9, 0, 40, "slouching", alert=1)
    s = db.get_daily_summary(DAY)
    assert s["kayit_sayisi"] == 2
    assert s["izleme_sn"] == 60


def test_hourly_average(db: LocalDatabase):
    _add(db, 9, 0, 90)
    _add(db, 9, 1, 70)
    _add(db, 14, 0, 50)
    s = db.get_daily_summary(DAY)
    assert s["saatlik_ortalama"] == {9: 80, 14: 50}


def test_day_is_split_by_local_midnight(db: LocalDatabase):
    # Yerel gece 00:30 kaydı UTC'de önceki güne düşebilir; yine de yerel güne sayılmalı
    next_day = (datetime.strptime(DAY, "%Y-%m-%d") + timedelta(days=1)).strftime("%Y-%m-%d")
    _add(db, 23, 50, 90)
    _add(db, 0, 30, 60, day=next_day)

    today = db.get_daily_summary(DAY)
    tomorrow = db.get_daily_summary(next_day)
    assert today["kayit_sayisi"] == 1 and today["min_skor"] == 90
    assert tomorrow["kayit_sayisi"] == 1 and tomorrow["min_skor"] == 60
    assert tomorrow["saatlik_ortalama"] == {0: 60}


def test_exercises_counted_by_local_day(db: LocalDatabase):
    local = datetime.strptime(f"{DAY} 00:30", "%Y-%m-%d %H:%M").astimezone()
    db._conn.execute(
        "INSERT INTO egzersiz_gecmisi (egzersiz_kodu, tamamlanma_tarihi) VALUES (?, ?)",
        ("EX-BOYUN-01", local.astimezone(timezone.utc).isoformat()),
    )
    db._conn.commit()
    assert db.get_daily_summary(DAY)["tamamlanan_egzersiz"] == 1


def test_report_tab_shows_details(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PyQt6.QtWidgets")
    from PyQt6.QtWidgets import QApplication

    from src.config import AppConfig
    from src.ui.main_window import MainWindow, _format_duration

    assert _format_duration(20) == "1 dakikadan az"
    assert _format_duration(25 * 60) == "25 dk"
    assert _format_duration(2 * 3600) == "2 sa"
    assert _format_duration(2 * 3600 + 25 * 60) == "2 sa 25 dk"

    app = QApplication.instance() or QApplication([])
    win = MainWindow(AppConfig(db_path=tmp_path / "ui.db"), demo_mode=True)
    try:
        assert "henüz duruş kaydı yok" in win.report_label.text()

        now = datetime.now()
        for i in range(3):
            _add(win.db, now.hour, i, 90 - 30 * i, "slouching" if i else "none",
                 day=now.strftime("%Y-%m-%d"))
        win.centralWidget().setCurrentIndex(2)  # Rapor sekmesine geçince kendiliğinden yenilenir
        text = win.report_label.text()
        assert "Düzgün Duruş:</b> 1 dk (%33)" in text
        assert "Kamburlaşma / Öne Eğilme: 2 dk" in text
        assert f"{now.hour:02d}:00" in text
    finally:
        win.tray.hide()
        win.close()
        app.processEvents()
