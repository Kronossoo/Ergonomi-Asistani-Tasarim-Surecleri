"""Egzersiz kartları, geri sayım ve bölge süzgeci testleri."""

from pathlib import Path

import pytest

from src.exercises import EXERCISE_CATALOG


@pytest.fixture
def qt_app(monkeypatch):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PyQt6.QtWidgets")
    from PyQt6.QtWidgets import QApplication

    return QApplication.instance() or QApplication([])


def _tick(card, seconds: int) -> None:
    """Gerçek zamanı beklemeden geri sayımı ilerletir."""
    for _ in range(seconds):
        card._tick()


def test_panel_builds_a_card_for_every_exercise(qt_app):
    from src.ui.exercise_panel import ExercisePanel

    panel = ExercisePanel()
    assert len(panel.cards) == len(EXERCISE_CATALOG)
    assert [c.exercise.code for c in panel.cards] == [e.code for e in EXERCISE_CATALOG]


def test_countdown_completes_and_reports_the_code(qt_app):
    from src.ui.exercise_panel import ExerciseCard

    exercise = EXERCISE_CATALOG[0]
    card = ExerciseCard(exercise)
    done = []
    card.completed.connect(done.append)

    assert not card.is_running
    card.start()
    assert card.is_running and card.remaining == exercise.duration_sec
    assert "Durdur" in card.action_btn.text()

    _tick(card, exercise.duration_sec - 1)
    assert card.is_running and not done  # Süre dolmadan tamamlanmamalı

    _tick(card, 1)
    assert not card.is_running
    assert done == [exercise.code]
    assert card.action_btn.text() == "Tamamlandı ✓"
    assert card.progress.value() == exercise.duration_sec


def test_stopping_midway_does_not_count_as_completed(qt_app):
    from src.ui.exercise_panel import ExerciseCard

    card = ExerciseCard(EXERCISE_CATALOG[0])
    done = []
    card.completed.connect(done.append)

    card.start()
    _tick(card, 3)
    card.stop()

    assert not card.is_running
    assert done == []
    assert card.action_btn.text() == "Başlat"
    assert card.progress.value() == 0


def test_region_filter_shows_only_that_region(qt_app):
    from src.ui.exercise_panel import ExercisePanel

    panel = ExercisePanel()
    panel.show()  # Görünürlük süzgeci için pencere gerekir
    try:
        panel.focus_region("omuz")
        assert panel.active_region == "omuz"
        shown = panel.visible_cards()
        assert shown and all(c.exercise.region == "omuz" for c in shown)

        panel.focus_region(None)
        assert len(panel.visible_cards()) == len(EXERCISE_CATALOG)
    finally:
        panel.hide()


def test_hidden_card_countdown_is_stopped(qt_app):
    """Süzgeçle gizlenen kartın sayacı arka planda işlemeye devam etmemeli."""
    from src.ui.exercise_panel import ExercisePanel

    panel = ExercisePanel()
    neck_card = next(c for c in panel.cards if c.exercise.region == "boyun")
    neck_card.start()
    assert neck_card.is_running

    panel.focus_region("bel")
    assert not neck_card.is_running


def test_completed_exercise_reaches_the_daily_report(qt_app, tmp_path: Path):
    """Kart tamamlanınca kayıt veri tabanına ve rapora yansımalı."""
    from src.config import AppConfig
    from src.ui.main_window import MainWindow

    win = MainWindow(AppConfig(db_path=tmp_path / "ex.db"), demo_mode=True)
    try:
        assert win.db.get_daily_summary()["tamamlanan_egzersiz"] == 0

        card = win.exercise_panel.cards[0]
        card.start()
        _tick(card, card.exercise.duration_sec)

        assert win.db.get_daily_summary()["tamamlanan_egzersiz"] == 1
        assert "Tamamlanan Egzersiz:</b> 1" in win.report_label.text()
    finally:
        win.tray.hide()
        win.close()
        qt_app.processEvents()
