"""Arayüz teması ve skor halkası testleri."""

import re
from pathlib import Path

import pytest


@pytest.fixture
def qt_app(monkeypatch):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PyQt6.QtWidgets")
    from PyQt6.QtWidgets import QApplication

    return QApplication.instance() or QApplication([])


def test_stylesheet_icons_exist(qt_app):
    from src.ui.theme import app_stylesheet

    css = app_stylesheet()
    urls = re.findall(r'url\("([^"]+)"\)', css)
    assert urls, "Ok simgeleri stil sayfasında yok"
    assert "{" not in "".join(urls)
    for url in urls:
        assert Path(url).is_file(), url


def test_score_color_thresholds():
    from src.ui.theme import BAD, GOOD, WARN, score_color

    assert score_color(100) == GOOD and score_color(75) == GOOD
    assert score_color(74) == WARN and score_color(50) == WARN
    assert score_color(49) == BAD


def test_score_ring_clamps_and_paints(qt_app):
    from src.ui.widgets import ScoreRing

    ring = ScoreRing(diameter=100)
    assert ring.score is None
    ring.grab()  # Skor yokken de çizilebilmeli
    ring.set_score(140)
    assert ring.score == 100
    ring.set_score(-5)
    assert ring.score == 0
    ring.set_score(63)
    assert not ring.grab().isNull()
