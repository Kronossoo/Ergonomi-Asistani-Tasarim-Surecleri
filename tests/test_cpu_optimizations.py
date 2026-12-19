"""CPU optimizasyonları birim testleri: adaptif FPS, hareket geçidi, HUD önbelleği ve çizim atlama."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
import time

import numpy as np
import pytest

from src.config import AppConfig
from src.pose_detector import (
    MediaPipePoseDetector,
    PRIVACY_CANVAS_HEIGHT,
    PRIVACY_CANVAS_WIDTH,
    downscale_for_inference,
    draw_posture_overlay,
)
from src.posture_metrics import (
    CalibrationProfile,
    Point2D,
    PoseKeypoints,
    PostureAnalyzer,
    ViolationType,
)
from src.text_overlay import clear_overlay_caches, draw_text, hud_cache_info, text_cache_info
from src.ui.detector_worker import AdaptiveFpsScheduler, DetectorWorker


def _sample_kp(nose_y: float = 0.30, aspect: float = 4.0 / 3.0) -> PoseKeypoints:
    return PoseKeypoints(
        nose=Point2D(0.50, nose_y, 0.99),
        left_shoulder=Point2D(0.34, 0.56, 0.99),
        right_shoulder=Point2D(0.66, 0.56, 0.99),
        aspect_ratio=aspect,
    )


def _fake_mp_landmarks(nose_y: float = 0.30):
    lms = [SimpleNamespace(x=0.5, y=0.5, visibility=0.99) for _ in range(33)]
    lms[0] = SimpleNamespace(x=0.50, y=nose_y, visibility=0.99)
    lms[7] = SimpleNamespace(x=0.45, y=nose_y - 0.01, visibility=0.95)
    lms[8] = SimpleNamespace(x=0.55, y=nose_y - 0.01, visibility=0.95)
    lms[11] = SimpleNamespace(x=0.34, y=0.56, visibility=0.99)
    lms[12] = SimpleNamespace(x=0.66, y=0.56, visibility=0.99)
    return SimpleNamespace(pose_landmarks=SimpleNamespace(landmark=lms))


def test_default_config_thresholds():
    cfg = AppConfig()
    assert (cfg.frame_width, cfg.frame_height) == (640, 480)
    assert cfg.inference_width == 320
    assert cfg.opencv_num_threads == 2
    assert 12.0 <= cfg.calibration_inference_fps <= 15.0
    assert 5.0 <= cfg.active_inference_fps <= 8.0
    assert 2.0 <= cfg.eco_inference_fps <= 3.0
    assert 1.0 <= cfg.background_inference_fps <= 2.0
    assert 1.5 <= cfg.heartbeat_interval_seconds <= 2.0


def test_adaptive_fps_scheduler_transitions():
    sched = AdaptiveFpsScheduler(
        preview_fps=15.0,
        calibration_fps=14.0,
        active_fps=6.0,
        eco_fps=2.5,
        background_fps=1.5,
        eco_stable_seconds=6.0,
        high_motion_threshold=8.0,
    )
    sched.reset_stability(now=100.0)

    # Başlangıçta aktif mod (~6 FPS)
    assert sched.current_mode(now=101.0) == "active"
    assert sched.target_inference_fps(now=101.0) == 6.0
    assert sched.target_tick_fps(now=101.0) == 15.0

    # 6+ sn ihlalsiz ve düşük hareket -> eko mod (~2.5 FPS çıkarım, 15 FPS önizleme)
    assert sched.current_mode(now=106.5) == "eco"
    assert sched.target_inference_fps(now=106.5) == 2.5
    assert sched.target_tick_fps(now=106.5) == 15.0

    # Belirgin hareket algılandığında tekrar aktif moda döner
    sched.update_state(motion_diff=12.0, now=107.0)
    assert sched.current_mode(now=107.5) == "active"

    # Tekrar eko moda geçtikten sonra ihlal oluşursa hemen aktif moda döner
    assert sched.current_mode(now=114.0) == "eco"
    sched.update_state(has_violation=True, now=114.5)
    assert sched.current_mode(now=115.0) == "active"
    sched.update_state(has_violation=False, now=115.5)

    # Kalibrasyon sırasında her zaman en yüksek çıkarım hızı (~14 FPS)
    sched.update_state(calibrating=True, now=116.0)
    assert sched.current_mode(now=116.1) == "calibration"
    assert sched.target_inference_fps(now=116.1) == 14.0
    sched.update_state(calibrating=False, now=117.0)

    # Simge durumunda / arka planda hem çıkarım hem döngü 1.5 FPS'e düşer
    sched.update_state(background=True, now=118.0)
    assert sched.current_mode(now=130.0) == "background"
    assert sched.target_inference_fps(now=130.0) == 1.5
    assert sched.target_tick_fps(now=130.0) == 1.5


def test_downscale_writeable_false_motion_gate_and_heartbeat():
    det = MediaPipePoseDetector(
        width=640,
        height=480,
        inference_width=320,
        motion_detection_enabled=True,
        motion_diff_threshold=3.0,
        heartbeat_interval_seconds=1.75,
    )
    seen_shapes = []
    seen_writeable = []

    def _fake_process(rgb: np.ndarray):
        seen_shapes.append(rgb.shape)
        seen_writeable.append(rgb.flags.writeable)
        return _fake_mp_landmarks(0.30)

    det._pose = SimpleNamespace(process=_fake_process, close=lambda: None)

    static_frame = np.full((480, 640, 3), 90, dtype=np.uint8)
    # 1. kare: ilk çıkarım çalışmalı, 320x240 küçültülmüş ve writeable=False olmalı
    kp1, ran1 = det.infer_keypoints(static_frame, now=10.0)
    assert ran1 is True
    assert kp1 is not None
    assert seen_shapes == [(240, 320, 3)]
    assert seen_writeable == [False]
    assert abs(kp1.aspect_ratio - (640 / 480)) < 1e-6

    # 2. kare (0.3 sn sonra, tamamen hareketsiz): MediaPipe atlanmalı
    kp2, ran2 = det.infer_keypoints(static_frame, now=10.3)
    assert ran2 is False
    assert kp2 == kp1
    assert det.inference_count == 1
    assert det.motion_skipped_count == 1

    # 3. kare (1.8 sn sonra, hâlâ hareketsiz): kalp atışı (heartbeat) zorunlu çıkarım yapmalı
    kp3, ran3 = det.infer_keypoints(static_frame, now=11.8)
    assert ran3 is True
    assert det.inference_count == 2

    # 4. kare (0.2 sn sonra ama belirgin hareket var): hemen çıkarım yapmalı
    moved_frame = np.full((480, 640, 3), 140, dtype=np.uint8)
    _, ran4 = det.infer_keypoints(moved_frame, now=12.0)
    assert ran4 is True
    assert det.inference_count == 3

    # 1280x720 kareden küçültüldüğünde 16:9 oranı korunmalı (320x180)
    hd = np.zeros((720, 1280, 3), dtype=np.uint8)
    assert downscale_for_inference(hd, 320).shape == (180, 320, 3)


def test_posture_metrics_invariant_after_downscaled_inference():
    """Küçültülmüş (320px) çıkarımdan dönen metrikler tam çözünürlükle birebir aynı olmalı."""
    from src.posture_metrics import CalibrationCollector

    # Tam çözünürlük (inference_width=0 -> küçültme yok) vs 320px küçültülmüş çıkarım
    det_full = MediaPipePoseDetector(width=640, height=480, inference_width=0, motion_detection_enabled=False)
    det_small = MediaPipePoseDetector(width=640, height=480, inference_width=320, motion_detection_enabled=False)

    current_nose_y = 0.30
    det_full._pose = SimpleNamespace(process=lambda _rgb: _fake_mp_landmarks(current_nose_y))
    det_small._pose = SimpleNamespace(process=lambda _rgb: _fake_mp_landmarks(current_nose_y))

    frame = np.zeros((480, 640, 3), dtype=np.uint8)
    col_full, col_small = CalibrationCollector(target_frames=3), CalibrationCollector(target_frames=3)
    prof_full = prof_small = None
    for i in range(3):
        kp_f, _ = det_full.infer_keypoints(frame, now=float(i), force=True)
        kp_s, _ = det_small.infer_keypoints(frame, now=float(i), force=True)
        prof_full = col_full.add_sample(kp_f)
        prof_small = col_small.add_sample(kp_s)

    assert prof_full is not None and prof_small is not None
    analyzer_full = PostureAnalyzer(prof_full)
    analyzer_small = PostureAnalyzer(prof_small)

    # Kamburlaşma senaryosu
    current_nose_y = 0.40
    kp_f, _ = det_full.infer_keypoints(frame, now=10.0, force=True)
    kp_s, _ = det_small.infer_keypoints(frame, now=10.0, force=True)
    ev_full = analyzer_full.evaluate(kp_f, timestamp=10.0)
    ev_small = analyzer_small.evaluate(kp_s, timestamp=10.0)

    assert ev_full.primary_violation == ViolationType.SLOUCHING
    assert ev_small.primary_violation == ViolationType.SLOUCHING
    assert ev_full.score == ev_small.score
    assert ev_full.nose_shoulder_drop_ratio == ev_small.nose_shoulder_drop_ratio
    assert ev_full.shoulder_width_ratio == ev_small.shoulder_width_ratio
    assert ev_full.shoulder_tilt_delta_deg == ev_small.shoulder_tilt_delta_deg


def test_text_and_hud_strip_caching_avoids_repeated_rasterization():
    clear_overlay_caches()
    frame = np.zeros((360, 480, 3), dtype=np.uint8)
    for _ in range(15):
        draw_text(frame, "Duruş Normal — Türkçe ğüşiöç", (20, 50), 18, (255, 255, 255))
    t_info = text_cache_info()
    assert t_info.misses == 1
    assert t_info.hits == 14

    clear_overlay_caches()
    profile = CalibrationProfile(0.26, 0.32 * (4 / 3), 0.0)
    ev = PostureAnalyzer(profile).evaluate(_sample_kp(), timestamp=1.0)
    for _ in range(12):
        out = draw_posture_overlay(frame, _sample_kp(), ev, hide_background=True)
    h_info = hud_cache_info()
    assert h_info.misses == 1
    assert h_info.hits == 11
    # Gizli önizleme küçük sabit tuval boyutunu kullanmalı (büyük kareyi kopyalamamalı)
    big_frame = np.zeros((1080, 1920, 3), dtype=np.uint8)
    priv_out = draw_posture_overlay(big_frame, _sample_kp(), ev, hide_background=True)
    assert priv_out.shape == (PRIVACY_CANVAS_HEIGHT, PRIVACY_CANVAS_WIDTH, 3)


def test_worker_decouples_preview_fps_from_inference_fps(monkeypatch):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PyQt6.QtWidgets")
    from PyQt6.QtCore import QThread
    from PyQt6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])

    class _SplitFakeDetector:
        def __init__(self) -> None:
            self.frame_reads = 0
            self.inferences = 0
            self.last_motion_diff = 1.0
            self._frame = np.zeros((120, 160, 3), dtype=np.uint8)

        def start(self) -> None:
            pass

        def read_frame(self, mirror: bool = True):
            self.frame_reads += 1
            return self._frame

        def infer_keypoints(self, frame, now=None, force=False, already_mirrored=True):
            self.inferences += 1
            return _sample_kp(), True

        def release(self) -> None:
            pass

    det = _SplitFakeDetector()
    sched = AdaptiveFpsScheduler(preview_fps=40.0, active_fps=5.0, eco_fps=2.5)
    thread = QThread()
    worker = DetectorWorker(lambda: det, scheduler=sched)
    worker.moveToThread(thread)
    thread.started.connect(worker.start)

    received = []

    def _on_frame(f, k, ran_inf):
        received.append(ran_inf)
        worker.frame_consumed()

    worker.frame_ready.connect(_on_frame)
    thread.start()

    deadline = time.monotonic() + 2.0
    while time.monotonic() < deadline and len(received) < 10:
        app.processEvents()
        time.sleep(0.01)

    worker.stop()
    thread.quit()
    assert thread.wait(3000)

    # Önizleme kare sayısı çıkarım sayısından belirgin şekilde büyük olmalı
    assert len(received) >= 10
    inf_true = sum(1 for flag in received if flag)
    inf_false = sum(1 for flag in received if not flag)
    assert inf_false > inf_true
    assert 1 <= det.inferences <= 4


def test_background_window_skips_ui_rendering_but_keeps_analysis_and_logging(monkeypatch, tmp_path: Path):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PyQt6.QtWidgets")
    from PyQt6.QtWidgets import QApplication

    from src.ui.main_window import MainWindow

    app = QApplication.instance() or QApplication([])
    win = MainWindow(
        AppConfig(db_path=tmp_path / "bg.db", log_interval_seconds=0.0),
        demo_mode=True,
        threaded=False,
    )
    try:
        profile = CalibrationProfile(0.26, 0.32 * (4 / 3), 0.0)
        win.analyzer = win._build_analyzer(profile)

        # Pencere bir kez gösterilip sistem tepsisine gizleniyor
        win.show()
        app.processEvents()
        win.hide()
        app.processEvents()
        assert win._is_background_mode() is True
        assert win._should_render_preview() is False

        win.video_label.clear()
        frame = np.zeros((240, 320, 3), dtype=np.uint8)
        win._handle_frame(frame, _sample_kp(nose_y=0.40), is_new_inference=True)

        # Çizim tamamen atlanmış olmalı (pixmap boş kalır), ancak veritabanına kayıt düşülmeli
        pix = win.video_label.pixmap()
        assert pix is None or pix.isNull()
        assert len(win.db.get_recent_logs()) == 1
    finally:
        win.tray.hide()
        win.close()
        app.processEvents()
