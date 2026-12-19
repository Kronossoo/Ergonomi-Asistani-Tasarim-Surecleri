"""Poz kestirimini arayüz thread'inden ayıran işçinin testleri."""

import threading
import time
from pathlib import Path

import numpy as np
import pytest

from src.posture_metrics import Point2D, PoseKeypoints


def _kp() -> PoseKeypoints:
    return PoseKeypoints(
        nose=Point2D(0.50, 0.30, 0.99),
        left_shoulder=Point2D(0.34, 0.56, 0.99),
        right_shoulder=Point2D(0.66, 0.56, 0.99),
    )


class _FakeDetector:
    """Kaç kez okunduğunu ve hangi thread'de kurulduğunu kaydeden sahte dedektör."""

    def __init__(self, fail_on_start: str = "", fail_on_read: str = "") -> None:
        self.frame = np.zeros((48, 64, 3), dtype=np.uint8)
        self.started_in = None
        self.released_in = None
        self.reads = 0
        self._fail_on_start = fail_on_start
        self._fail_on_read = fail_on_read

    def start(self) -> None:
        if self._fail_on_start:
            raise RuntimeError(self._fail_on_start)
        self.started_in = threading.get_ident()

    def read(self):
        self.reads += 1
        if self._fail_on_read:
            raise RuntimeError(self._fail_on_read)
        return self.frame, _kp()

    def release(self) -> None:
        self.released_in = threading.get_ident()


@pytest.fixture
def qt_app(monkeypatch):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PyQt6.QtWidgets")
    from PyQt6.QtWidgets import QApplication

    return QApplication.instance() or QApplication([])


def _pump(app, predicate, timeout: float = 5.0) -> bool:
    """Koşul sağlanana kadar arayüz olaylarını işler (sinyaller böyle teslim edilir)."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        app.processEvents()
        if predicate():
            return True
        time.sleep(0.01)
    return False


def test_detector_lives_in_the_worker_thread(qt_app):
    """OpenCV ve MediaPipe nesneleri kurulduğu thread dışından kullanılmamalı."""
    from PyQt6.QtCore import QThread

    from src.ui.detector_worker import DetectorWorker

    detector = _FakeDetector()
    thread = QThread()
    worker = DetectorWorker(lambda: detector, interval_ms=5)
    worker.moveToThread(thread)
    thread.started.connect(worker.start)

    frames = []
    worker.frame_ready.connect(lambda f, k: frames.append((f, k)))
    # Geri basınç açık: onay gelmeden ikinci kare gönderilmemeli
    thread.start()

    assert _pump(qt_app, lambda: len(frames) >= 1), "İlk kare gelmedi"
    assert detector.started_in is not None
    assert detector.started_in != threading.get_ident()  # Arayüz thread'i değil

    worker.stop()
    thread.quit()
    assert thread.wait(3000)
    assert detector.released_in == detector.started_in  # Aynı thread'de kapatıldı


def test_backpressure_stops_frames_until_ui_acknowledges(qt_app):
    from PyQt6.QtCore import QThread

    from src.ui.detector_worker import DetectorWorker

    detector = _FakeDetector()
    thread = QThread()
    worker = DetectorWorker(lambda: detector, interval_ms=5)
    worker.moveToThread(thread)
    thread.started.connect(worker.start)

    frames = []
    worker.frame_ready.connect(lambda f, k: frames.append(1))
    thread.start()

    assert _pump(qt_app, lambda: len(frames) >= 1)
    # Onay vermeden bekle: kare sayısı artmamalı
    time.sleep(0.2)
    qt_app.processEvents()
    assert len(frames) == 1

    worker.frame_consumed()
    assert _pump(qt_app, lambda: len(frames) >= 2), "Onay sonrası kare gelmedi"

    worker.stop()
    thread.quit()
    assert thread.wait(3000)


def test_start_failure_is_reported_and_thread_finishes(qt_app):
    from PyQt6.QtCore import QThread

    from src.ui.detector_worker import DetectorWorker

    thread = QThread()
    worker = DetectorWorker(lambda: _FakeDetector(fail_on_start="Kamera bulunamadı"))
    worker.moveToThread(thread)
    thread.started.connect(worker.start)

    errors = []
    worker.failed.connect(errors.append)
    thread.start()

    assert _pump(qt_app, lambda: errors), "Hata bildirilmedi"
    assert "Kamera bulunamadı" in errors[0]

    thread.quit()
    assert thread.wait(3000)


def test_read_failure_stops_the_worker(qt_app):
    from PyQt6.QtCore import QThread

    from src.ui.detector_worker import DetectorWorker

    detector = _FakeDetector(fail_on_read="Akış koptu")
    thread = QThread()
    worker = DetectorWorker(lambda: detector, interval_ms=5)
    worker.moveToThread(thread)
    thread.started.connect(worker.start)

    errors, finished = [], []
    worker.failed.connect(errors.append)
    worker.finished.connect(lambda: finished.append(1))
    thread.start()

    assert _pump(qt_app, lambda: errors and finished), "Okuma hatası işlenmedi"
    assert "Akış koptu" in errors[0]
    assert detector.released_in is not None  # Kamera yine de iade edildi

    thread.quit()
    assert thread.wait(3000)


def test_main_window_threaded_path_renders_frames(qt_app, tmp_path: Path):
    """Pencere, işçiden gelen kareleri çizip onay göndermeli (kamera gerekmez)."""
    from src.config import AppConfig
    from src.ui.main_window import MainWindow

    detector = _FakeDetector()
    win = MainWindow(
        AppConfig(db_path=tmp_path / "ui.db"),
        demo_mode=True,
        detector_factory=lambda: detector,
        threaded=True,
    )
    try:
        win.db.set_kvkk_consent(True)
        win.toggle_monitoring()
        assert win.is_monitoring

        # Arayüz onay verdikçe kareler akmalı
        assert _pump(qt_app, lambda: detector.reads >= 3), "Kareler akmadı"
        assert win.video_label.pixmap() is not None
        assert not win.video_label.pixmap().isNull()

        win.stop_monitoring()
        assert not win.is_monitoring
        assert detector.released_in is not None  # FR-06: donanım iade edildi
    finally:
        win.tray.hide()
        win.close()
        qt_app.processEvents()


def test_closing_window_stops_the_thread(qt_app, tmp_path: Path):
    from src.config import AppConfig
    from src.ui.main_window import MainWindow

    detector = _FakeDetector()
    win = MainWindow(
        AppConfig(db_path=tmp_path / "ui2.db"),
        demo_mode=True,
        detector_factory=lambda: detector,
        threaded=True,
    )
    win.db.set_kvkk_consent(True)
    win.toggle_monitoring()
    assert _pump(qt_app, lambda: detector.reads >= 1)

    win.tray.hide()
    win.close()
    qt_app.processEvents()

    assert detector.released_in is not None
    assert win._thread is None and win._worker is None
