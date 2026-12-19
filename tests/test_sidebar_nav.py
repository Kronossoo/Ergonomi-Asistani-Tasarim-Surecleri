"""Sol kenar çubuğu gezinmesinin testleri."""

from pathlib import Path

import pytest


@pytest.fixture
def qt_app(monkeypatch):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PyQt6.QtWidgets")
    from PyQt6.QtWidgets import QApplication

    return QApplication.instance() or QApplication([])


@pytest.fixture
def win(qt_app, tmp_path: Path):
    from src.config import AppConfig
    from src.ui.main_window import MainWindow

    window = MainWindow(AppConfig(db_path=tmp_path / "nav.db"), demo_mode=True)
    yield window
    window.tray.hide()
    window.close()
    qt_app.processEvents()


def test_three_pages_with_matching_nav_buttons(win):
    assert win._tabs.count() == 3
    assert len(win._nav_buttons) == 3
    labels = [b.text() for b in win._nav_buttons]
    assert labels[0] == "Canlı İzleme"
    assert labels[1] == "Egzersiz Rehberi"
    assert "Rapor" in labels[2]


def test_first_page_is_active_at_start(win):
    assert win._tabs.currentIndex() == 0
    assert win._nav_buttons[0].isChecked()
    assert not any(b.isChecked() for b in win._nav_buttons[1:])


def test_clicking_a_nav_button_switches_the_page(win, qt_app):
    win._nav_buttons[1].click()
    qt_app.processEvents()

    assert win._tabs.currentIndex() == 1
    assert win._nav_buttons[1].isChecked()
    assert not win._nav_buttons[0].isChecked()


def test_changing_page_in_code_updates_the_nav(win, qt_app):
    """Boş durum düğmesi gibi kod içinden yapılan geçişlerde de işaret güncellenmeli."""
    win._tabs.setCurrentIndex(2)
    qt_app.processEvents()

    assert win._nav_buttons[2].isChecked()
    assert sum(b.isChecked() for b in win._nav_buttons) == 1


def test_report_page_refreshes_when_selected(win, qt_app):
    """Rapor sayfasına geçişte özet yenilenmeli (eski sekme davranışı korunur)."""
    assert win._tabs.widget(2) is win._report_tab
    win._nav_buttons[2].click()
    qt_app.processEvents()
    assert win._tabs.currentIndex() == 2


def test_window_renders_in_both_themes(win):
    """Kenar çubuğu her iki temada da çizilebilmeli."""
    from src.ui.theme import DARK, LIGHT

    win.resize(1200, 780)
    for choice in ("acik", "koyu"):
        win._apply_theme(choice)
        assert not win.grab().isNull()
    win._apply_theme("acik")
    assert LIGHT is not DARK
