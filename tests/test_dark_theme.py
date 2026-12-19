"""Açık/koyu tema paletleri ve görünüm tercihinin testleri."""

import re
from dataclasses import fields
from pathlib import Path

import pytest


@pytest.fixture(autouse=True)
def restore_palette():
    """Her test sonrası etkin paleti açık temaya döndürür (testler sızdırmasın)."""
    from src.ui.theme import LIGHT, active_palette, set_palette

    before = active_palette()
    yield
    set_palette(before if before else LIGHT)


@pytest.fixture
def qt_app(monkeypatch):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PyQt6.QtWidgets")
    from PyQt6.QtWidgets import QApplication

    return QApplication.instance() or QApplication([])


def test_both_palettes_define_every_token():
    from src.ui.theme import DARK, LIGHT, Palette

    for palette in (LIGHT, DARK):
        for field in fields(Palette):
            value = getattr(palette, field.name)
            assert value not in (None, ""), f"{palette.name}.{field.name} boş"


def test_dark_palette_is_actually_dark():
    from src.ui.theme import DARK, LIGHT

    def brightness(hex_color: str) -> int:
        r, g, b = (int(hex_color[i:i + 2], 16) for i in (1, 3, 5))
        return (r + g + b) // 3

    # Zemin koyulaşmalı, yazı açılmalı
    assert brightness(DARK.bg) < 60 < brightness(LIGHT.bg)
    assert brightness(DARK.text) > 180 > brightness(LIGHT.text)


def test_stylesheet_has_no_leftover_placeholders(qt_app):
    from src.ui.theme import DARK, LIGHT, app_stylesheet

    for palette in (LIGHT, DARK):
        css = app_stylesheet(palette)
        assert "{" not in css.replace("{{", "").replace("}}", "") or "url(" in css
        # Palet alanı yerine konmamış bir yer tutucu kalmamalı
        assert not re.search(r"\{[A-Z_]+\}", css)
        # Ok simgeleri gerçek dosya yollarına çevrilmiş olmalı
        urls = re.findall(r'url\("([^"]+)"\)', css)
        assert urls and all(Path(u).is_file() for u in urls)


def test_light_and_dark_stylesheets_differ(qt_app):
    from src.ui.theme import DARK, LIGHT, app_stylesheet

    assert app_stylesheet(LIGHT) != app_stylesheet(DARK)
    assert DARK.bg in app_stylesheet(DARK)
    assert DARK.bg not in app_stylesheet(LIGHT)


def test_widgets_follow_the_active_palette(qt_app):
    """QPainter bileşenleri stil sayfasından etkilenmediği için paleti kendi okur."""
    from src.ui.theme import DARK, set_palette
    from src.ui.widgets import ScoreRing, WeeklyTrendChart

    ring = ScoreRing(diameter=100)
    ring.set_score(80)
    chart = WeeklyTrendChart()
    chart.resize(420, 170)
    chart.set_days([("Pzt", 80), ("Sal", None)])

    light_pixels = ring.grab().toImage()
    set_palette(DARK)
    dark_pixels = ring.grab().toImage()

    assert light_pixels != dark_pixels  # Koyu temada halka farklı çizilmeli
    assert not chart.grab().isNull()    # Grafik koyu temada da çizilebilmeli


@pytest.fixture
def window(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PyQt6.QtWidgets")
    from PyQt6.QtWidgets import QApplication

    from src.config import AppConfig
    from src.ui.main_window import MainWindow

    app = QApplication.instance() or QApplication([])
    db_path = tmp_path / "tema.db"
    opened = []

    def _make(**kwargs):
        win = MainWindow(AppConfig(db_path=db_path, **kwargs), demo_mode=True)
        opened.append(win)
        return win

    def _close(win):
        win.tray.hide()
        win.close()
        app.processEvents()
        opened.remove(win)

    yield _make, _close

    for win in list(opened):
        win.tray.hide()
        win.close()
    app.processEvents()


def test_theme_choice_is_applied_and_persisted(window):
    from src.ui.theme import DARK, active_palette

    make, close = window
    first = make()
    assert first.theme_cb.currentText() == "Sistemle aynı"

    first.theme_cb.setCurrentIndex(2)  # Koyu
    assert first.config.theme == "koyu"
    assert active_palette() is DARK
    assert DARK.bg in first.styleSheet()
    close(first)

    # Yeniden açılışta kayıtlı tema geri gelmeli
    second = make()
    assert second.theme_cb.currentText() == "Koyu"
    assert active_palette() is DARK


def test_explicit_choice_ignores_system_setting(window):
    make, _close = window
    win = make(theme="acik")

    assert win.theme_cb.currentText() == "Açık"
    assert win._resolve_theme("acik") == "acik"
    assert win._resolve_theme("koyu") == "koyu"
    # "sistem" seçeneği yalnızca iki geçerli değerden birini döndürmeli
    assert win._resolve_theme("sistem") in ("acik", "koyu")
