"""Anket analiz motorunun hem JSON özet hem ham Google Forms CSV ile testleri."""

from pathlib import Path

from anket_analiz.analyze_survey import run_analysis


ROOT = Path(__file__).resolve().parent.parent


def test_json_survey_analysis_24_responses(tmp_path: Path):
    metrics = run_analysis(ROOT / "anket_analiz" / "data" / "anket_ozet_24.json", tmp_path)
    assert metrics["n_total"] == 24
    assert metrics["any_pain_pct"] == 91.7
    assert metrics["laptop_pct"] == 83.3
    assert metrics["wearable_pct"] == 0.0
    assert metrics["top_feature"] == "Anlık uyarı"
    assert metrics["top_interval"] == "20 dakika"
    assert metrics["likert"]["posture_awareness"]["mean"] == 2.42
    assert metrics["likert"]["productivity_impact"]["mean"] == 3.42
    assert metrics["likert"]["camera_discomfort"]["mean"] == 3.75
    assert len(metrics["generated_charts"]) == 5
    for p in metrics["generated_charts"]:
        assert Path(p).exists()


def test_google_forms_csv_pipeline(tmp_path: Path):
    metrics = run_analysis(ROOT / "anket_analiz" / "data" / "ornek_google_forms.csv", tmp_path)
    assert metrics["n_total"] == 3
    assert metrics["any_pain_pct"] == 100.0
    assert metrics["top_feature"] == "Anlık uyarı"
    assert len(metrics["open_feedback"]) == 2
    assert (tmp_path / "summary_metrics.json").exists()
    assert (tmp_path / "anket_ozet_rapor.md").exists()
