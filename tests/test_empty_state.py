"""Veri yokken gösterilen yönlendirici blokların testleri."""

from datetime import datetime, timezone
from pathlib import Path

import pytest


@pytest.fixture
def qt_app(monkeypatch):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PyQt6.QtWidgets")
    from PyQt6.QtWidgets import QApplication

    return QApplication.instance() or QApplication([])


def test_empty_state_widget_has_glyph_title_and_action(qt_app):
    from src.ui.widgets import EmptyState

    block = EmptyState("◴", "Başlık", "Açıklama metni", action_text="Başlat")
    assert block.action_btn is not None
    assert block.action_btn.text() == "Başlat"

    without_action = EmptyState("◴", "Başlık", "Açıklama")
    assert without_action.action_btn is None


def _window(tmp_path: Path, name: str = "bos.db"):
    from src.config import AppConfig
    from src.ui.main_window import MainWindow

    return MainWindow(AppConfig(db_path=tmp_path / name), demo_mode=True)


def test_report_tab_shows_empty_state_without_records(qt_app, tmp_path: Path):
    win = _window(tmp_path)
    try:
        # Sekme o an açık olmadığından isVisibleTo işe yaramaz; isHidden açıkça
        # setVisible ile gizlenip gizlenmediğini söyler
        assert not win.report_empty.isHidden()
        assert win.report_label.isHidden()
        assert win._weekly_card.isHidden()
    finally:
        win.tray.hide()
        win.close()
        qt_app.processEvents()


def test_records_replace_the_empty_state(qt_app, tmp_path: Path):
    win = _window(tmp_path, "dolu.db")
    try:
        now = datetime.now()
        utc = now.astimezone(timezone.utc)
        win.db._conn.execute(
            """INSERT INTO durus_loglari (zaman_damgasi, tarih, durus_skoru,
               burun_omuz_dusus, omuz_genislik_orani, omuz_egim_farki, ihlal_turu,
               uyari_gonderildi) VALUES (?, ?, 85, 0, 1, 0, 'none', 0)""",
            (utc.isoformat(), utc.strftime("%Y-%m-%d")),
        )
        win.db._conn.commit()

        win._refresh_reports()
        assert win.report_empty.isHidden()
        assert not win.report_label.isHidden()
        assert not win._weekly_card.isHidden()
    finally:
        win.tray.hide()
        win.close()
        qt_app.processEvents()


def test_empty_state_button_starts_monitoring(qt_app, tmp_path: Path):
    """Boş durumdaki düğme canlı sekmeye geçip izlemeyi başlatmalı."""
    win = _window(tmp_path, "baslat.db")
    try:
        win.db.set_kvkk_consent(True)
        win._tabs.setCurrentIndex(2)

        win.report_empty.action_btn.click()
        qt_app.processEvents()

        assert win._tabs.currentIndex() == 0
        assert win.is_monitoring
    finally:
        win.stop_monitoring()
        win.tray.hide()
        win.close()
        qt_app.processEvents()
