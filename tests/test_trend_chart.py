"""Haftalık eğilim sütun grafiği bileşeninin testleri."""

import pytest


@pytest.fixture
def qt_app(monkeypatch):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PyQt6.QtWidgets")
    from PyQt6.QtWidgets import QApplication

    return QApplication.instance() or QApplication([])


def test_empty_chart_paints(qt_app):
    from src.ui.widgets import WeeklyTrendChart

    chart = WeeklyTrendChart()
    chart.resize(420, 170)
    assert chart.days == []
    chart.grab()  # Veri yokken de çizilebilmeli (yalnızca kılavuz çizgileri)


def test_scores_are_clamped_and_empty_days_kept(qt_app):
    from src.ui.widgets import WeeklyTrendChart

    chart = WeeklyTrendChart()
    chart.set_days([("Pzt", 140), ("Sal", -20), ("Çar", None), ("Per", 63.4)])

    assert chart.days == [("Pzt", 100.0), ("Sal", 0.0), ("Çar", None), ("Per", 63.4)]


def test_full_week_paints(qt_app):
    from src.ui.widgets import WeeklyTrendChart

    chart = WeeklyTrendChart()
    chart.resize(480, 170)
    chart.set_days(
        [("Pzt", 90), ("Sal", 72), ("Çar", None), ("Per", 45),
         ("Cum", 88), ("Cmt", None), ("Paz", 100)]
    )

    assert not chart.grab().isNull()


def test_narrow_widget_does_not_break_layout(qt_app):
    """Pencere daraltıldığında çizim alanı negatife düşmemeli."""
    from src.ui.widgets import WeeklyTrendChart

    chart = WeeklyTrendChart()
    chart.resize(20, 40)
    chart.set_days([("Pzt", 50), ("Sal", 50)])

    chart.grab()
