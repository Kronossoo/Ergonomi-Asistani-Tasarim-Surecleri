"""3 duruş göstergesi, kalibrasyon ve sapma süre filtresi birim testleri."""

from src.posture_metrics import (
    CalibrationCollector,
    Point2D,
    PoseKeypoints,
    PostureAnalyzer,
    ViolationType,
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
