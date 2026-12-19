"""Canlı görünümün yumuşatma ve yenileme sınırlarına ilişkin testler."""

from pathlib import Path
from types import SimpleNamespace

import pytest

from src.posture_metrics import ViolationType


def _ev(score: int, timestamp: float, violation=ViolationType.NONE, region: str = "genel"):
    """_update_metrics_ui yalnızca bu alanları okur."""
    return SimpleNamespace(
        timestamp=timestamp,
        score=score,
        primary_violation=violation,
        recommended_region=region,
        nose_shoulder_drop_ratio=0.02,
        shoulder_width_ratio=1.01,
        shoulder_tilt_delta_deg=1.5,
    )


@pytest.fixture
def window(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PyQt6.QtWidgets")
    from PyQt6.QtWidgets import QApplication

    from src.config import AppConfig
    from src.ui.main_window import MainWindow

    app = QApplication.instance() or QApplication([])
    win = MainWindow(AppConfig(db_path=tmp_path / "ui.db"), demo_mode=True)
    yield win
    win.tray.hide()
    win.close()
    app.processEvents()


def test_score_ring_does_not_jump_to_the_raw_score(window):
    """Skor 100'den 0'a düşse bile halka tek karede oraya atlamamalı."""
    window._update_metrics_ui(_ev(100, 0.0))
    assert window.score_ring.score == 100  # İlk kare referansı kurar

    window._update_metrics_ui(_ev(0, 0.05))
    first = window.score_ring.score
    assert 0 < first < 100  # Araya yumuşatma girmeli

    # Kareler aktıkça hedefe yaklaşır ama monoton şekilde
    previous = first
    for i in range(2, 40):
        window._update_metrics_ui(_ev(0, i * 0.05))
        assert window.score_ring.score <= previous
        previous = window.score_ring.score
    assert previous < 5  # Sonunda gerçek skora oturur


def test_metric_labels_are_throttled(window):
    window._update_metrics_ui(_ev(90, 10.0))
    first = window.m1_label.text()

    # Aynı çeyrek saniye içindeki kare etiketleri değiştirmemeli
    window._update_metrics_ui(
        SimpleNamespace(**{**vars(_ev(90, 10.05)), "nose_shoulder_drop_ratio": 0.99})
    )
    assert window.m1_label.text() == first

    # Eşik aşılınca yenilenir
    window._update_metrics_ui(
        SimpleNamespace(**{**vars(_ev(90, 10.40)), "nose_shoulder_drop_ratio": 0.99})
    )
    assert window.m1_label.text() == "%99.0"


def test_status_text_follows_violation_changes(window):
    window._update_metrics_ui(_ev(95, 0.0))
    assert "Duruş Normal" in window.status_label.text()

    window._update_metrics_ui(_ev(40, 0.5, ViolationType.SLOUCHING, "boyun"))
    assert "Kamburlaşma" in window.status_label.text()


def test_status_written_elsewhere_is_restored_on_next_frame(window):
    """Kalibrasyon yazısı canlı görünüm tarafından geri alınabilmeli."""
    window._update_metrics_ui(_ev(95, 0.0))
    window._set_status("Durum: Kalibrasyon tamamlandı")

    # Aynı ihlal türü sürse de yazı güncel duruma dönmeli (önbellek sıfırlanır)
    window._update_metrics_ui(_ev(95, 0.1))
    assert "Duruş Normal" in window.status_label.text()


def test_exercise_hint_updates_once_per_region(window):
    window._update_metrics_ui(_ev(40, 0.0, ViolationType.LATERAL_TILT, "omuz"))
    first = window.quick_ex_label.text()
    assert "<b>" in first

    window.quick_ex_label.setText("DEĞİŞTİRİLDİ")
    window._update_metrics_ui(_ev(40, 0.1, ViolationType.LATERAL_TILT, "omuz"))
    assert window.quick_ex_label.text() == "DEĞİŞTİRİLDİ"  # Aynı bölge: yeniden yazılmaz

    window._update_metrics_ui(_ev(40, 0.2, ViolationType.SLOUCHING, "boyun"))
    assert window.quick_ex_label.text() != "DEĞİŞTİRİLDİ"  # Bölge değişti: güncellenir


def test_ring_is_cleared_when_monitoring_stops(window):
    window._update_metrics_ui(_ev(80, 0.0))
    assert window.score_ring.score == 80

    window.stop_monitoring()
    assert window.score_ring.score is None
    assert window._display_score is None
