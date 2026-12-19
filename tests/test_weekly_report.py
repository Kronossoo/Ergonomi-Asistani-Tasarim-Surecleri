"""Haftalık özet (7 günlük eğilim, ağırlıklı ortalama, toplamlar) testleri."""

from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from src.database import LocalDatabase

END_DAY = "2024-12-06"  # Cuma


def _add(db: LocalDatabase, day: str, hh: int, mm: int, score: int,
         violation: str = "none", alert: int = 0) -> None:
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
    database = LocalDatabase(tmp_path / "hafta.db")
    yield database
    database.close()


def test_empty_week(db: LocalDatabase):
    w = db.get_weekly_summary(END_DAY)

    assert len(w["gunler"]) == 7
    assert w["izlenen_gun"] == 0
    assert w["ortalama_skor"] == 0.0
    assert w["en_iyi_gun"] is None
    assert w["baslangic"] == "2024-11-30"
    assert w["bitis"] == END_DAY


def test_days_are_ordered_oldest_to_newest_and_include_empty_days(db: LocalDatabase):
    _add(db, END_DAY, 9, 0, 80)

    w = db.get_weekly_summary(END_DAY)
    tarihler = [d["tarih"] for d in w["gunler"]]

    assert tarihler == sorted(tarihler)
    assert tarihler[-1] == END_DAY
    # Kayıt bulunmayan günler listeden düşmemeli (grafik boşlukları atlamasın)
    assert sum(1 for d in w["gunler"] if d["kayit_sayisi"] == 0) == 6


def test_average_is_weighted_by_record_count(db: LocalDatabase):
    """Kısa bir gün, uzun bir günle aynı ağırlığı almamalı."""
    short_day = (datetime.strptime(END_DAY, "%Y-%m-%d") - timedelta(days=1)).strftime("%Y-%m-%d")
    _add(db, short_day, 9, 0, 40)  # tek kayıt
    for minute in range(9):
        _add(db, END_DAY, 10, minute, 90)  # dokuz kayıt

    w = db.get_weekly_summary(END_DAY)

    # Gün ortalamalarının düz ortalaması 65 olurdu; ağırlıklı ortalama 85 olmalı
    assert w["ortalama_skor"] == 85.0
    assert w["izlenen_gun"] == 2


def test_totals_best_and_worst_day(db: LocalDatabase):
    worst = (datetime.strptime(END_DAY, "%Y-%m-%d") - timedelta(days=2)).strftime("%Y-%m-%d")
    _add(db, worst, 9, 0, 30, violation="slouching", alert=1)
    _add(db, END_DAY, 9, 0, 95, alert=1)
    # Egzersiz kaydı, haftalık pencerenin içinde bir tarihle eklenir
    done_at = datetime.strptime(f"{END_DAY} 12:00", "%Y-%m-%d %H:%M").astimezone()
    db._conn.execute(
        "INSERT INTO egzersiz_gecmisi (egzersiz_kodu, tamamlanma_tarihi) VALUES (?, ?)",
        ("EX-BOYUN-01", done_at.astimezone(timezone.utc).isoformat()),
    )
    db._conn.commit()

    w = db.get_weekly_summary(END_DAY)

    assert w["en_kotu_gun"] == worst
    assert w["en_iyi_gun"] == END_DAY
    assert w["toplam_uyari"] == 2
    assert w["ihlal_sureleri_sn"]["slouching"] > 0
    assert w["tamamlanan_egzersiz"] == 1


def test_custom_span(db: LocalDatabase):
    w = db.get_weekly_summary(END_DAY, days=3)
    assert len(w["gunler"]) == 3
    assert w["baslangic"] == "2024-12-04"


def test_date_indexes_exist(db: LocalDatabase):
    names = {
        r["name"]
        for r in db._conn.execute("SELECT name FROM sqlite_master WHERE type = 'index'").fetchall()
    }
    assert "idx_durus_loglari_tarih" in names
    assert "idx_egzersiz_gecmisi_tarih" in names


def test_report_tab_shows_weekly_trend(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PyQt6.QtWidgets")
    from PyQt6.QtWidgets import QApplication

    from src.config import AppConfig
    from src.ui.main_window import MainWindow

    app = QApplication.instance() or QApplication([])
    win = MainWindow(AppConfig(db_path=tmp_path / "ui.db"), demo_mode=True)
    try:
        assert "henüz kayıt yok" in win.weekly_label.text()

        today = datetime.now()
        for minute in range(4):
            _add(win.db, today.strftime("%Y-%m-%d"), today.hour, minute, 88)
        win.centralWidget().setCurrentIndex(2)

        text = win.weekly_label.text()
        assert "Son 7 Gün" in text
        assert "Haftalık Ortalama:</b> 88.0 / 100" in text
        assert "İzlenen Gün:</b> 1 / 7" in text

        # Eğilim grafiği yedi günü de almalı; yalnızca bugünün skoru dolu olmalı
        days = win.trend_chart.days
        assert len(days) == 7
        assert days[-1][1] == 88.0
        assert [score for _, score in days[:-1]] == [None] * 6
        assert not win.trend_chart.grab().isNull()
    finally:
        win.tray.hide()
        win.close()
        app.processEvents()
