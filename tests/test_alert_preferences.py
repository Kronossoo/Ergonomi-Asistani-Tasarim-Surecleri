"""Uyarı tercihleri kartının yapılandırma ile çift yönlü eşitlendiğini doğrulayan testler."""

from pathlib import Path

import pytest

from src.posture_metrics import CalibrationProfile


@pytest.fixture
def make_window(tmp_path: Path, monkeypatch):
    """Verilen yapılandırmayla ana pencereyi ekransız (offscreen) açan yardımcı."""
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PyQt6.QtWidgets")
    from PyQt6.QtWidgets import QApplication

    from src.ui.main_window import MainWindow

    app = QApplication.instance() or QApplication([])
    opened = []

    def _make(**config_kwargs):
        from src.config import AppConfig

        win = MainWindow(
            AppConfig(db_path=tmp_path / f"ui{len(opened)}.db", **config_kwargs),
            demo_mode=True,
        )
        opened.append(win)
        return win

    yield _make

    for win in opened:
        win.tray.hide()
        win.close()
    app.processEvents()


def test_command_line_preferences_are_shown_in_the_ui(make_window):
    """--alert-mode / --interval ile açılan pencere o tercihleri seçili göstermeli."""
    win = make_window(alert_mode="audio", static_posture_minutes=60, bad_posture_grace_seconds=12.0)

    assert win.alert_mode_cb.currentText() == "Yalnızca Sesli"
    assert win.interval_cb.currentText() == "60 dakika"
    assert win.grace_spin.value() == 12
    # Bildirimci de arayüzde görünen kanalı kullanmalı
    assert win.notifier.alert_mode == "audio"


def test_defaults_select_the_recommended_options(make_window):
    win = make_window()

    assert win.alert_mode_cb.currentText() == "İkisi de (Ekran + Ses)"
    assert win.interval_cb.currentText() == "20 dakika (Önerilen)"
    assert win.config.alert_mode == "both"
    assert win.config.static_posture_minutes == 20


def test_selection_updates_config_notifier_and_analyzer(make_window):
    win = make_window()
    win.analyzer = win._build_analyzer(
        CalibrationProfile(
            baseline_nose_shoulder_dist=0.26,
            baseline_shoulder_width=0.32,
            baseline_shoulder_tilt_deg=0.0,
        )
    )

    win.alert_mode_cb.setCurrentIndex(1)  # Yalnızca Ekran Bildirimi
    assert win.config.alert_mode == "visual"
    assert win.notifier.alert_mode == "visual"

    win.interval_cb.setCurrentIndex(3)  # 60 dakika
    assert win.config.static_posture_minutes == 60
    assert win.analyzer.static_posture_minutes == 60

    win.grace_spin.setValue(25)
    assert win.config.bad_posture_grace_seconds == 25.0
    assert win.analyzer.bad_posture_grace_seconds == 25.0


def test_unsupported_values_fall_back_and_config_follows_the_ui(make_window):
    """Listede karşılığı olmayan değerle açıldığında arayüz ile yapılandırma ayrışmamalı."""
    win = make_window(alert_mode="sessiz", static_posture_minutes=45, bad_posture_grace_seconds=900.0)

    assert win.alert_mode_cb.currentText() == "İkisi de (Ekran + Ses)"
    assert win.config.alert_mode == "both"
    assert win.interval_cb.currentText() == "20 dakika (Önerilen)"
    assert win.config.static_posture_minutes == 20
    # Sayaç üst sınırı 60 sn; yapılandırma da kırpılan değeri almalı
    assert win.grace_spin.value() == 60
    assert win.config.bad_posture_grace_seconds == 60.0
