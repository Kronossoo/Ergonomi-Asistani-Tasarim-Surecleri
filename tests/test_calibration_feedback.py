"""Kalibrasyonda görünürlük geri bildirimi ve zaman aşımı testleri."""

import time
from types import SimpleNamespace
from typing import Optional

import pytest

from src.posture_metrics import CalibrationCollector, Point2D, PoseKeypoints, visibility_problem


def _kp(nose: float = 0.99, left: float = 0.99, right: float = 0.99) -> PoseKeypoints:
    return PoseKeypoints(
        nose=Point2D(0.50, 0.30, nose),
        left_shoulder=Point2D(0.34, 0.56, left),
        right_shoulder=Point2D(0.66, 0.56, right),
    )


def test_clear_frame_has_no_problem():
    assert visibility_problem(_kp()) is None


def test_no_person_detected():
    assert visibility_problem(None).startswith("Kişi algılanamadı")


@pytest.mark.parametrize(
    "kp,expected",
    [
        (_kp(nose=0.2), "Yüzünüz net görünmüyor."),
        (_kp(left=0.2), "Sol omzunuz net görünmüyor."),
        (_kp(left=0.2, right=0.3), "Sol omzunuz ve sağ omzunuz net görünmüyor."),
        (_kp(0.1, 0.1, 0.1), "Yüzünüz, sol omzunuz ve sağ omzunuz net görünmüyor."),
    ],
)
def test_names_the_unclear_parts(kp: PoseKeypoints, expected: str):
    assert visibility_problem(kp).startswith(expected)


def test_unclear_frames_do_not_count_and_explain_why():
    col = CalibrationCollector(target_frames=2, timeout_seconds=15.0)
    assert col.add_frame(_kp(left=0.1), timestamp=0.0) is None
    assert col.progress == 0.0
    assert "Sol omzunuz" in col.last_problem

    assert col.add_frame(_kp(), timestamp=0.5) is None
    assert col.last_problem is None
    assert col.add_frame(_kp(), timestamp=1.0) is not None


def test_times_out_when_person_never_visible():
    col = CalibrationCollector(target_frames=3, timeout_seconds=15.0)
    col.start(100.0)
    for t in (100.0, 105.0, 114.9):
        col.add_frame(None, t)
        assert not col.timed_out(t)
    col.add_frame(None, 115.0)
    assert col.timed_out(115.0)
    assert col.last_problem.startswith("Kişi algılanamadı")


def test_timer_runs_even_without_frames_and_resets_on_restart():
    col = CalibrationCollector(target_frames=3, timeout_seconds=15.0)
    assert not col.timed_out(1000.0)  # Başlatılmadıysa zaman aşımı olmaz
    col.start(0.0)
    assert col.timed_out(15.0)
    col.start(20.0)
    assert not col.timed_out(30.0)


def test_completed_calibration_never_times_out():
    col = CalibrationCollector(target_frames=1, timeout_seconds=15.0)
    col.start(0.0)
    assert col.add_frame(_kp(), 1.0) is not None
    assert not col.timed_out(60.0)


# --- Arayüz: kalibrasyon başarısız olunca uyarı ve önceki profil ---

class _NoPersonDetector:
    """Hep boş kare veren (kimse görünmeyen) sahte kamera."""

    def __init__(self, kp: Optional[PoseKeypoints] = None) -> None:
        import numpy as np

        self.frame = np.zeros((90, 160, 3), dtype=np.uint8)
        self.kp = kp

    def start(self) -> None:
        pass

    def read(self):
        return self.frame, self.kp

    def release(self) -> None:
        pass


@pytest.fixture
def window(tmp_path, monkeypatch):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PyQt6.QtWidgets")
    from PyQt6.QtWidgets import QApplication

    from src.config import AppConfig
    from src.ui import main_window as mw

    app = QApplication.instance() or QApplication([])
    warnings = []
    monkeypatch.setattr(mw.QMessageBox, "warning", lambda *a: warnings.append(a))
    # Saat yalnızca arayüz modülünde sahtelenir; time.time() tüm program için değişmez
    clock = [time.time()]
    monkeypatch.setattr(mw, "time", SimpleNamespace(time=lambda: clock[0]))

    # Kareler testte elle çekilir; dedektör işçi thread'inde değil burada yaşar
    win = mw.MainWindow(
        AppConfig(db_path=tmp_path / "ui.db"), demo_mode=True, threaded=False
    )
    win.db.set_kvkk_consent(True)
    win.detector = _NoPersonDetector()
    yield win, warnings, clock
    win.tray.hide()
    win.close()
    app.processEvents()


def test_window_shows_reason_and_stops_after_timeout(window):
    win, warnings, clock = window
    win.start_calibration()
    win._process_frame()
    assert "Kişi algılanamadı" in win.status_label.text()
    assert win.is_calibrating and not warnings

    clock[0] += 15.0
    win._process_frame()
    assert not win.is_calibrating
    assert len(warnings) == 1
    assert "Kişi algılanamadı" in warnings[0][2]
    assert win.analyzer is None
    assert win.calib_bar.value() == 0


def test_failed_calibration_keeps_previous_profile(window):
    win, warnings, clock = window
    win.detector = _NoPersonDetector(_kp())
    win.start_calibration()
    for _ in range(win.calibrator.target_frames):
        win._process_frame()
    previous = win.analyzer
    assert previous is not None and not win.is_calibrating

    win.detector = _NoPersonDetector(_kp(right=0.1))
    win.start_calibration()
    clock[0] += 15.0
    win._process_frame()
    assert len(warnings) == 1
    assert "Sağ omzunuz" in warnings[0][2]
    assert win.analyzer is previous
    assert win.calib_bar.format() == "Önceki Kalibrasyon Kullanılıyor"
