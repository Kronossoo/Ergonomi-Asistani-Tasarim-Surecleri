"""Yerel SQLite veri tabanı (D1, D2, D3) ve KVKK veri silme birim testleri."""

from pathlib import Path

from src.database import LocalDatabase
from src.posture_metrics import (
    CalibrationProfile,
    Point2D,
    PoseKeypoints,
    PostureAnalyzer,
)


def test_database_crud_and_kvkk_wipe(tmp_path: Path):
    db_file = tmp_path / "test_ergonomi.db"
    db = LocalDatabase(db_file)

    assert not db.has_kvkk_consent()
    db.set_kvkk_consent(True)
    assert db.has_kvkk_consent()

    profile = CalibrationProfile(0.26, 0.32, 0.5)
    pid = db.save_calibration(profile)
    assert pid > 0
    loaded = db.get_latest_calibration()
    assert loaded is not None
    assert abs(loaded.baseline_nose_shoulder_dist - 0.26) < 1e-6

    analyzer = PostureAnalyzer(loaded, bad_posture_grace_seconds=0.0)
    slouched = PoseKeypoints(
        nose=Point2D(0.50, 0.40, 0.99),
        left_shoulder=Point2D(0.34, 0.56, 0.99),
        right_shoulder=Point2D(0.66, 0.56, 0.99),
    )
    ev = analyzer.evaluate(slouched, timestamp=1733320000.0)
    db.log_evaluation(ev)
    db.log_exercise_completed("EX-BOYUN-01")

    summary = db.get_daily_summary("2024-12-04")
    assert summary["kayit_sayisi"] == 1
    assert summary["ihlal_sayisi"] == 1
    assert summary["en_sik_ihlal"] == "slouching"

    # KVKK tek tıkla tam veri silme (FR-06)
    db.delete_all_user_data()
    assert not db.has_kvkk_consent()
    assert db.get_latest_calibration() is None
    assert db.get_recent_logs() == []
    db.close()
