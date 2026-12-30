#!/usr/bin/env python3
"""
Tek komutla tüm Analiz Fazı çıktılarını (anket istatistikleri, 5 anket grafiği,
DFD-0 / DFD-1 diyagramları ve Analiz Fazı .pptx sunumu) günceller.

Kullanım:
    # Mevcut 24 yanıtlık özet veriyle çalıştırma:
    python3 anket_analiz/update_all.py

    # Google Forms'tan indirilen yeni CSV dosyasıyla tek komutla güncelleme:
    python3 anket_analiz/update_all.py --input anket_analiz/data/yeni_yanitlar.csv
"""

from __future__ import annotations

import argparse
from pathlib import Path

try:
    from anket_analiz.analyze_survey import run_analysis
    from anket_analiz.build_analiz_sunumu import build_presentation
    from anket_analiz.generate_dfd_diagrams import generate_all_dfds
except ImportError:
    from analyze_survey import run_analysis
    from build_analiz_sunumu import build_presentation
    from generate_dfd_diagrams import generate_all_dfds


def main() -> None:
    script_dir = Path(__file__).resolve().parent
    root_dir = script_dir.parent

    parser = argparse.ArgumentParser(description="Anket analizi + DFD + Analiz Fazı sunumunu tek komutla güncelle")
    parser.add_argument(
        "--input",
        type=Path,
        default=script_dir / "data" / "anket_ozet_24.json",
        help="Özet JSON veya Google Forms CSV dosyası",
    )
    parser.add_argument(
        "--output-pptx",
        type=Path,
        default=root_dir / "Yapay Zekâ Destekli Ergonomi Asistanı – Analiz Fazı.pptx",
        help="Çıktı PowerPoint sunum yolu",
    )
    args = parser.parse_args()

    charts_dir = script_dir / "charts"
    print(f"[1/3] Anket verisi analiz ediliyor: {args.input}")
    metrics = run_analysis(args.input, charts_dir)
    print(f"      -> N={metrics['n_total']} yanıt işlendi, {len(metrics['generated_charts'])} grafik üretildi.")

    print("[2/3] DFD-0 ve DFD-1 diyagramları üretiliyor...")
    dfds = generate_all_dfds(charts_dir)
    print(f"      -> {len(dfds)} diyagram hazır.")

    print("[3/3] Analiz Fazı PowerPoint sunumu derleniyor...")
    out_pptx = build_presentation(
        metrics_path=charts_dir / "summary_metrics.json",
        charts_dir=charts_dir,
        logo_path=root_dir / "assets" / "esogu_logo.png",
        output_path=args.output_pptx,
    )
    print(f"      -> Tamamlandı: {out_pptx}")


if __name__ == "__main__":
    main()
