"""3 duruş göstergesi, kalibrasyon ve sapma süre filtresi birim testleri."""

import math

import pytest

from src.posture_metrics import (
    CalibrationCollector,
    Point2D,
    PoseKeypoints,
    PostureAnalyzer,
    ViolationType,
    keypoints_from_mediapipe,
)


def _make_kp(nose_y: float = 0.30, half_w: float = 0.16, tilt_dy: float = 0.0) -> PoseKeypoints:
    return PoseKeypoints(
        nose=Point2D(0.50, nose_y, 0.99),
        left_shoulder=Point2D(0.50 - half_w, 0.56 - tilt_dy, 0.99),
        right_shoulder=Point2D(0.50 + half_w, 0.56 + tilt_dy, 0.99),
    )


def test_calibration_and_good_posture():
    col = CalibrationCollector(target_frames=5)
    profile = None
    for _ in range(5):
        profile = col.add_sample(_make_kp())
    assert profile is not None
    assert abs(profile.baseline_nose_shoulder_dist - 0.26) < 1e-4
    assert abs(profile.baseline_shoulder_width - 0.32) < 1e-4

    analyzer = PostureAnalyzer(profile=profile)
    ev = analyzer.evaluate(_make_kp(), timestamp=100.0)
    assert ev.primary_violation == ViolationType.NONE
    assert ev.score >= 95
    assert not ev.should_alert


def test_slouching_grace_period_and_alert():
    col = CalibrationCollector(target_frames=3)
    for _ in range(3):
        profile = col.add_sample(_make_kp())
    assert profile is not None

    analyzer = PostureAnalyzer(profile=profile, bad_posture_grace_seconds=5.0, alert_cooldown_seconds=30.0)
    slouched = _make_kp(nose_y=0.40)  # burun-omuz mesafesi 0.26 -> 0.16 (%38 düşüş)

    # 2 saniyelik kısa hareket uyarı oluşturmamalı (Planlama Raporu A.4)
    ev1 = analyzer.evaluate(slouched, timestamp=10.0)
    assert ViolationType.SLOUCHING in ev1.violations
    assert not ev1.should_alert

    ev2 = analyzer.evaluate(slouched, timestamp=12.0)
    assert not ev2.should_alert

    # 5+ saniye devam edince uyarı tetiklenmeli
    ev3 = analyzer.evaluate(slouched, timestamp=15.5)
    assert ev3.should_alert
    assert ev3.recommended_region == "boyun"

    # Cooldown süresince spam uyarı gelmemeli
    ev4 = analyzer.evaluate(slouched, timestamp=20.0)
    assert not ev4.should_alert


def test_too_close_and_lateral_tilt_detection():
    col = CalibrationCollector(target_frames=3)
    for _ in range(3):
        profile = col.add_sample(_make_kp())
    assert profile is not None

    analyzer = PostureAnalyzer(profile=profile)
    # Ekrana aşırı yaklaşma (omuz genişliği %25 arttı)
    ev_close = analyzer.evaluate(_make_kp(half_w=0.20), timestamp=50.0)
    assert ViolationType.TOO_CLOSE in ev_close.violations
    assert ev_close.shoulder_width_ratio > 1.14

    # Yana kaykılma (>7 derece)
    ev_tilt = analyzer.evaluate(_make_kp(tilt_dy=0.05), timestamp=51.0)
    assert ViolationType.LATERAL_TILT in ev_tilt.violations
    assert ev_tilt.shoulder_tilt_delta_deg >= 7.0
    assert ev_tilt.recommended_region == "omuz"


def _tilted_kp(angle_deg: float, width: int, height: int) -> PoseKeypoints:
    """Omuz çizgisi piksel düzleminde tam angle_deg eğik olan noktaları üretir."""
    half_px = 0.16 * width
    dy = half_px * math.tan(math.radians(angle_deg)) / height
    return PoseKeypoints(
        nose=Point2D(0.50, 0.30, 0.99),
        left_shoulder=Point2D(0.34, 0.56 + dy, 0.99),
        right_shoulder=Point2D(0.66, 0.56 - dy, 0.99),
        aspect_ratio=width / height,
    )


@pytest.mark.parametrize("width,height", [(1280, 720), (640, 480)])
def test_shoulder_tilt_is_real_angle_for_any_aspect_ratio(width: int, height: int):
    col = CalibrationCollector(target_frames=1)
    profile = col.add_sample(_tilted_kp(0.0, width, height))
    assert profile is not None
    analyzer = PostureAnalyzer(profile=profile)

    # 5° eğim 7° eşiğinin altındadır; ihlal sayılmamalı
    ev_small = analyzer.evaluate(_tilted_kp(5.0, width, height), timestamp=1.0)
    assert ev_small.shoulder_tilt_delta_deg == pytest.approx(5.0, abs=0.05)
    assert ViolationType.LATERAL_TILT not in ev_small.violations

    ev_large = analyzer.evaluate(_tilted_kp(9.0, width, height), timestamp=2.0)
    assert ev_large.shoulder_tilt_delta_deg == pytest.approx(9.0, abs=0.05)
    assert ViolationType.LATERAL_TILT in ev_large.violations


def _scaled_kp(scale: float, drop: float = 0.0) -> PoseKeypoints:
    """Kameraya yaklaşma/uzaklaşma (scale) ve baş düşmesi (drop) uygulanmış noktalar."""
    return _make_kp(nose_y=0.56 - 0.26 * scale * (1.0 - drop), half_w=0.16 * scale)


def _calibrated_analyzer() -> PostureAnalyzer:
    profile = CalibrationCollector(target_frames=1).add_sample(_make_kp())
    assert profile is not None
    return PostureAnalyzer(profile=profile)


def test_slouching_detected_while_close_to_screen():
    ev = _calibrated_analyzer().evaluate(_scaled_kp(1.25, drop=0.20), timestamp=1.0)
    assert ev.nose_shoulder_drop_ratio == pytest.approx(0.20, abs=0.001)
    assert ViolationType.SLOUCHING in ev.violations
    assert ViolationType.TOO_CLOSE in ev.violations


@pytest.mark.parametrize("scale,expected", [(1.25, [ViolationType.TOO_CLOSE]), (0.80, [])])
def test_distance_change_alone_is_not_slouching(scale: float, expected: list):
    ev = _calibrated_analyzer().evaluate(_scaled_kp(scale), timestamp=1.0)
    assert ev.nose_shoulder_drop_ratio == pytest.approx(0.0, abs=0.001)
    assert ev.violations == expected


def test_shoulder_tilt_does_not_inflate_shoulder_width():
    analyzer = _calibrated_analyzer()
    angle = math.radians(10.0)
    # Omuzlar kendi ortası etrafında 10° döner; gerçek genişlik değişmez
    dx = 0.16 * math.cos(angle)
    dy = 0.16 * math.sin(angle) * 16 / 9
    ev = analyzer.evaluate(_make_kp(half_w=dx, tilt_dy=dy), timestamp=1.0)
    assert ev.shoulder_width_ratio == pytest.approx(1.0, abs=0.001)


def test_keypoints_from_mediapipe_keeps_aspect_ratio():
    landmarks = [Point2D(0.5, 0.5)] * 33
    assert keypoints_from_mediapipe(landmarks, aspect_ratio=4 / 3).aspect_ratio == 4 / 3
