#!/usr/bin/env python3
"""
Yapay Zekâ Destekli Postür Ergonomisi Asistanı — Anket Veri Analizi ve Grafik Üreticisi.

Hem yapılandırılmış özet JSON dosyalarını (ör. veriler.pdf'ten çıkarılan anket_ozet_24.json)
hem de Google Forms'tan indirilen ham CSV dosyalarını destekler.

Kullanım:
    python3 anket_analiz/analyze_survey.py
    python3 anket_analiz/analyze_survey.py --input anket_analiz/data/yeni_google_forms.csv
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import os
import re
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Tuple

# Matplotlib önbellek dizinini çapraz platform yazılabilir bir yere yönlendir
os.environ.setdefault("MPLCONFIGDIR", str(Path(tempfile.gettempdir()) / "ergonomi_mplconfig"))

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

# Proje kurumsal renk paleti (Planlama Fazı sunumuyla birebir uyumlu)
NAVY = "#111A2E"
SLATE = "#14213D"
TEAL = "#0D7C70"
TEAL_LIGHT = "#38A89D"
TEAL_PALE = "#B2DFDB"
AMBER = "#E8920C"
AMBER_LIGHT = "#F6B94E"
RED = "#C53030"
RED_LIGHT = "#E57373"
GRAY_TEXT = "#4A5568"
GRAY_LIGHT = "#CBD5E0"
BG_LIGHT = "#F5F7F8"
WHITE = "#FFFFFF"

plt.rcParams.update(
    {
        "font.family": "DejaVu Sans",
        "axes.edgecolor": "#CBD5E0",
        "axes.linewidth": 0.8,
        "figure.facecolor": BG_LIGHT,
        "axes.facecolor": WHITE,
        "text.color": SLATE,
        "axes.labelcolor": SLATE,
        "xtick.color": GRAY_TEXT,
        "ytick.color": GRAY_TEXT,
    }
)


def _normalize_text(text: str) -> str:
    """Tire, boşluk ve büyük/küçük harf farklarını normalize eder."""
    s = text.strip().replace("–", "-").replace("—", "-")
    s = re.sub(r"\s+", " ", s)
    return s.lower()


# Google Forms ham CSV sütun eşleştirme anahtarları
CSV_COLUMN_PATTERNS: List[Tuple[str, str]] = [
    ("age_group", "yaş aralığ"),
    ("status", "durumunuz"),
    ("screen_hours", "kaç saat bilgisayar"),
    ("primary_device", "hangi cihazı"),
    ("posture_awareness", "oturma farkındalığ"),
    ("pain_regions", "boyun, omuz veya bel ağrısı"),
    ("productivity_impact", "ders veriminizi"),
    ("used_solutions", "düzeltmek için bir şey kullandınız"),
    ("non_use_reason", "kullanmadıysanız nedeniniz"),
    ("camera_app_willingness", "web kamerasıyla duruşunuzu"),
    ("important_features", "hangi özellikler sizin için"),
    ("alert_preference", "hangi uyarı şeklini"),
    ("alert_interval", "kaç dakika kalınca uyarı"),
    ("camera_discomfort", "kameranın açık olması"),
    ("local_privacy_acceptance", "üçüncü bir tarafla paylaşılmasa"),
    ("open_feedback", "beklentiniz veya endişeniz"),
]

# Bilinen seçenek kanonik eşlemeleri (tire/küçük harf farklılıklarını düzeltmek için)
CANONICAL_OPTIONS: Dict[str, List[str]] = {
    "age_group": ["18–24", "25–34", "35+"],
    "status": ["Öğrenci", "Masabaşı çalışan", "Uzaktan çalışan", "Diğer"],
    "screen_hours": ["4 saatten az", "4–6 saat", "6–8 saat", "8 saat ve üzeri"],
    "primary_device": ["Dizüstü", "Masaüstü", "Mobil"],
    "pain_regions": [
        "Hiç",
        "Arada sırada boyun ağrısı",
        "Sık sık boyun ağrısı",
        "Arada sırada omuz ağrısı",
        "Sık sık omuz ağrısı",
        "Arada sırada bel ağrısı",
        "Sık sık bel ağrısı",
    ],
    "used_solutions": [
        "Hiçbiri",
        "Hatırlatıcı uygulama",
        "Ergonomik koltuk",
        "Giyilebilir cihaz",
        "Egzersiz",
        "Diğer",
    ],
    "non_use_reason": [
        "Gerek duymadım",
        "Kullandım",
        "Pahalı",
        "Rahatsız edici",
        "Bilmiyordum",
    ],
    "important_features": [
        "Anlık uyarı",
        "Ek donanım istememesi",
        "Günlük duruş raporu",
        "Egzersiz önerisi",
    ],
    "alert_preference": ["Ekran bildirimi", "İkisi de", "Sesli"],
    "alert_interval": ["10 dakika", "20 dakika", "30 dakika", "60 dakika"],
    "local_privacy_acceptance": ["Evet", "Kararsızım", "Hayır"],
}


def _match_canonical(question_key: str, raw_value: str) -> str:
    """Ham yanıtı kanonik seçenek adına eşler."""
    cleaned = raw_value.strip()
    norm = _normalize_text(cleaned)
    # 'Hic' -> 'Hiç' özel düzeltmesi
    if question_key == "pain_regions" and norm in ("hic", "hiç"):
        return "Hiç"
    if question_key == "local_privacy_acceptance" and norm == "kararsızım":
        return "Kararsızım"
    for opt in CANONICAL_OPTIONS.get(question_key, []):
        if _normalize_text(opt) == norm:
            return opt
    return cleaned


def load_google_forms_csv(csv_path: Path) -> Dict[str, Any]:
    """Google Forms'tan dışa aktarılan ham CSV dosyasını standart veri yapısına dönüştürür."""
    with csv_path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        fieldnames = reader.fieldnames or []
        rows = [row for row in reader if any(v and v.strip() for v in row.values())]

    col_map: Dict[str, str] = {}
    for field in fieldnames:
        fn = _normalize_text(field)
        for q_key, pattern in CSV_COLUMN_PATTERNS:
            if pattern in fn and q_key not in col_map:
                col_map[q_key] = field

    total = len(rows)
    questions: Dict[str, Any] = {}

    single_keys = {
        "age_group",
        "status",
        "screen_hours",
        "primary_device",
        "non_use_reason",
        "alert_preference",
        "alert_interval",
        "local_privacy_acceptance",
    }
    multi_keys = {"pain_regions", "used_solutions", "important_features"}
    likert_keys = {
        "posture_awareness",
        "productivity_impact",
        "camera_app_willingness",
        "camera_discomfort",
    }

    for q_key, _ in CSV_COLUMN_PATTERNS:
        col = col_map.get(q_key)
        if q_key == "open_feedback":
            responses = []
            if col:
                for row in rows:
                    val = (row.get(col) or "").strip()
                    if val:
                        responses.append(val)
            questions[q_key] = {
                "label": col or q_key,
                "type": "open_text",
                "n": len(responses),
                "responses": responses,
            }
            continue

        if q_key in likert_keys:
            counts = {str(i): 0 for i in range(1, 6)}
            n_valid = 0
            if col:
                for row in rows:
                    raw = (row.get(col) or "").strip()
                    if raw in counts:
                        counts[raw] += 1
                        n_valid += 1
            questions[q_key] = {
                "label": col or q_key,
                "type": "likert_1_5",
                "n": n_valid,
                "counts": counts,
            }
            continue

        if q_key in single_keys:
            counts = {opt: 0 for opt in CANONICAL_OPTIONS.get(q_key, [])}
            n_valid = 0
            if col:
                for row in rows:
                    raw = (row.get(col) or "").strip()
                    if not raw:
                        continue
                    opt = _match_canonical(q_key, raw)
                    counts[opt] = counts.get(opt, 0) + 1
                    n_valid += 1
            questions[q_key] = {
                "label": col or q_key,
                "type": "single_choice",
                "n": n_valid,
                "counts": counts,
            }
            continue

        if q_key in multi_keys:
            counts = {opt: 0 for opt in CANONICAL_OPTIONS.get(q_key, [])}
            n_valid = 0
            if col:
                for row in rows:
                    raw = (row.get(col) or "").strip()
                    if not raw:
                        continue
                    n_valid += 1
                    parts = [p.strip() for p in raw.split(",") if p.strip()]
                    for part in parts:
                        opt = _match_canonical(q_key, part)
                        counts[opt] = counts.get(opt, 0) + 1
            questions[q_key] = {
                "label": col or q_key,
                "type": "multi_choice",
                "n": n_valid,
                "counts": counts,
            }

    return {
        "meta": {
            "title": "Postür Analizi ve Uygulama Araştırması",
            "date": "Güncel CSV",
            "source": csv_path.name,
            "total_responses": total,
            "note": f"{csv_path.name} dosyasından otomatik analiz edildi.",
        },
        "questions": questions,
    }


def load_survey_data(input_path: Path) -> Dict[str, Any]:
    """Dosya uzantısına göre JSON özet veya Google Forms CSV verisini yükler."""
    if input_path.suffix.lower() == ".csv":
        return load_google_forms_csv(input_path)
    with input_path.open("r", encoding="utf-8") as f:
        return json.load(f)


def compute_likert_stats(counts: Dict[str, int]) -> Dict[str, float]:
    """1–5 Likert dağılımı için ortalama, medyan, standart sapma ve oranları hesaplar."""
    values: List[int] = []
    for k in ("1", "2", "3", "4", "5"):
        values.extend([int(k)] * int(counts.get(k, 0)))
    n = len(values)
    if n == 0:
        return {
            "n": 0,
            "mean": 0.0,
            "median": 0.0,
            "std": 0.0,
            "low_pct": 0.0,
            "mid_pct": 0.0,
            "high_pct": 0.0,
        }
    arr = np.array(values, dtype=float)
    low = sum(int(counts.get(k, 0)) for k in ("1", "2"))
    mid = int(counts.get("3", 0))
    high = sum(int(counts.get(k, 0)) for k in ("4", "5"))
    return {
        "n": n,
        "mean": round(float(np.mean(arr)), 2),
        "median": round(float(np.median(arr)), 2),
        "std": round(float(np.std(arr, ddof=1)) if n > 1 else 0.0, 2),
        "low_pct": round(100.0 * low / n, 1),
        "mid_pct": round(100.0 * mid / n, 1),
        "high_pct": round(100.0 * high / n, 1),
    }


def pct(count: int, total: int) -> float:
    return round(100.0 * count / total, 1) if total > 0 else 0.0


def compute_summary_metrics(data: Dict[str, Any]) -> Dict[str, Any]:
    """Sunum ve rapor için tüm temel göstergeleri (KPI) hesaplar."""
    q = data["questions"]
    n_total = data["meta"]["total_responses"]

    awareness = compute_likert_stats(q["posture_awareness"]["counts"])
    productivity = compute_likert_stats(q["productivity_impact"]["counts"])
    willingness = compute_likert_stats(q["camera_app_willingness"]["counts"])
    discomfort = compute_likert_stats(q["camera_discomfort"]["counts"])

    pain_q = q["pain_regions"]
    no_pain = pain_q["counts"].get("Hiç", 0)
    any_pain_pct = round(100.0 * (pain_q["n"] - no_pain) / pain_q["n"], 1) if pain_q["n"] else 0.0

    dev_q = q["primary_device"]
    laptop_pct = pct(dev_q["counts"].get("Dizüstü", 0), dev_q["n"])

    status_q = q["status"]
    student_pct = pct(status_q["counts"].get("Öğrenci", 0), status_q["n"])

    age_q = q["age_group"]
    age_18_24_pct = pct(age_q["counts"].get("18–24", 0), age_q["n"])

    hours_q = q["screen_hours"]
    hours_4plus = (
        hours_q["counts"].get("4–6 saat", 0)
        + hours_q["counts"].get("6–8 saat", 0)
        + hours_q["counts"].get("8 saat ve üzeri", 0)
    )
    hours_4plus_pct = pct(hours_4plus, hours_q["n"])

    used_q = q["used_solutions"]
    used_none_pct = pct(used_q["counts"].get("Hiçbiri", 0), used_q["n"])
    wearable_pct = pct(used_q["counts"].get("Giyilebilir cihaz", 0), used_q["n"])

    feat_q = q["important_features"]
    top_feature = max(feat_q["counts"].items(), key=lambda kv: kv[1])
    top_feature_pct = pct(top_feature[1], feat_q["n"])

    alert_q = q["alert_preference"]
    visual_included = alert_q["counts"].get("Ekran bildirimi", 0) + alert_q["counts"].get("İkisi de", 0)
    visual_included_pct = pct(visual_included, alert_q["n"])

    interval_q = q["alert_interval"]
    top_interval = max(interval_q["counts"].items(), key=lambda kv: kv[1])
    top_interval_pct = pct(top_interval[1], interval_q["n"])
    interval_10_20 = interval_q["counts"].get("10 dakika", 0) + interval_q["counts"].get("20 dakika", 0)
    interval_10_20_pct = pct(interval_10_20, interval_q["n"])

    priv_q = q["local_privacy_acceptance"]
    priv_yes_pct = pct(priv_q["counts"].get("Evet", 0), priv_q["n"])
    priv_maybe_pct = pct(priv_q["counts"].get("Kararsızım", 0), priv_q["n"])
    priv_no_pct = pct(priv_q["counts"].get("Hayır", 0), priv_q["n"])

    return {
        "meta": data["meta"],
        "n_total": n_total,
        "age_18_24_pct": age_18_24_pct,
        "student_pct": student_pct,
        "hours_4plus_pct": hours_4plus_pct,
        "laptop_pct": laptop_pct,
        "any_pain_pct": any_pain_pct,
        "no_pain_count": no_pain,
        "used_none_pct": used_none_pct,
        "wearable_pct": wearable_pct,
        "top_feature": top_feature[0],
        "top_feature_pct": top_feature_pct,
        "visual_included_pct": visual_included_pct,
        "top_interval": top_interval[0],
        "top_interval_pct": top_interval_pct,
        "interval_10_20_pct": interval_10_20_pct,
        "priv_yes_pct": priv_yes_pct,
        "priv_maybe_pct": priv_maybe_pct,
        "priv_no_pct": priv_no_pct,
        "priv_open_pct": round(priv_yes_pct + priv_maybe_pct, 1),
        "likert": {
            "posture_awareness": awareness,
            "productivity_impact": productivity,
            "camera_app_willingness": willingness,
            "camera_discomfort": discomfort,
        },
        "open_feedback": q["open_feedback"]["responses"],
    }


def _style_ax(ax: plt.Axes) -> None:
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.grid(axis="x", linestyle="--", alpha=0.35, color="#A0AEC0")
    ax.set_axisbelow(True)


def chart_01_demographics(data: Dict[str, Any], out_dir: Path) -> Path:
    """Demografi, ekran süresi ve cihaz kullanımı (3 panel)."""
    q = data["questions"]
    n = data["meta"]["total_responses"]
    fig, axes = plt.subplots(1, 3, figsize=(13.2, 4.3), dpi=300)
    fig.patch.set_facecolor(BG_LIGHT)

    # Panel 1: Katılımcı Durumu
    ax = axes[0]
    counts = q["status"]["counts"]
    labels = list(counts.keys())
    vals = [counts[k] for k in labels]
    pcts = [pct(v, q["status"]["n"]) for v in vals]
    colors = [TEAL, GRAY_LIGHT, AMBER, SLATE]
    y_pos = np.arange(len(labels))
    bars = ax.barh(y_pos, pcts, color=colors[: len(labels)], height=0.58)
    ax.set_yticks(y_pos)
    ax.set_yticklabels(labels, fontsize=9.5, fontweight="bold")
    ax.invert_yaxis()
    ax.set_xlim(0, 112)
    ax.set_xlabel("Oran (%)", fontsize=9)
    ax.set_title(f"Katılımcı Profili (N={q['status']['n']})", fontsize=11, fontweight="bold", pad=10, color=SLATE)
    _style_ax(ax)
    for bar, v, p in zip(bars, vals, pcts):
        ax.text(bar.get_width() + 2, bar.get_y() + bar.get_height() / 2, f"%{p:.1f} ({v})", va="center", fontsize=8.8, fontweight="bold", color=SLATE)

    # Panel 2: Günlük Bilgisayar Süresi
    ax = axes[1]
    counts = q["screen_hours"]["counts"]
    labels = list(counts.keys())
    vals = [counts[k] for k in labels]
    pcts = [pct(v, q["screen_hours"]["n"]) for v in vals]
    colors = [TEAL_PALE, TEAL_LIGHT, AMBER, RED]
    y_pos = np.arange(len(labels))
    bars = ax.barh(y_pos, pcts, color=colors[: len(labels)], height=0.58)
    ax.set_yticks(y_pos)
    ax.set_yticklabels(labels, fontsize=9.5, fontweight="bold")
    ax.invert_yaxis()
    ax.set_xlim(0, 62)
    ax.set_xlabel("Oran (%)", fontsize=9)
    ax.set_title("Günlük Ekran Süresi", fontsize=11, fontweight="bold", pad=10, color=SLATE)
    _style_ax(ax)
    for bar, v, p in zip(bars, vals, pcts):
        ax.text(bar.get_width() + 1.5, bar.get_y() + bar.get_height() / 2, f"%{p:.1f} ({v})", va="center", fontsize=8.8, fontweight="bold", color=SLATE)

    # Panel 3: Çoğunlukla Kullanılan Cihaz (Donut)
    ax = axes[2]
    ax.set_facecolor(BG_LIGHT)
    counts = q["primary_device"]["counts"]
    labels = list(counts.keys())
    vals = [counts[k] for k in labels]
    colors = [TEAL, AMBER, SLATE]
    wedges, _ = ax.pie(
        vals,
        colors=colors[: len(labels)],
        startangle=140,
        wedgeprops={"width": 0.42, "edgecolor": BG_LIGHT, "linewidth": 2},
    )
    laptop_p = pct(counts.get("Dizüstü", 0), q["primary_device"]["n"])
    ax.text(0, 0.04, f"%{laptop_p:.1f}", ha="center", va="center", fontsize=18, fontweight="bold", color=TEAL)
    ax.text(0, -0.22, "Dizüstü", ha="center", va="center", fontsize=9.5, color=GRAY_TEXT, fontweight="bold")
    ax.set_title("Birincil Cihaz Tercihi", fontsize=11, fontweight="bold", pad=10, color=SLATE)
    legend_labels = [f"{lbl}: %{pct(v, q['primary_device']['n']):.1f} ({v})" for lbl, v in zip(labels, vals)]
    ax.legend(wedges, legend_labels, loc="lower center", bbox_to_anchor=(0.5, -0.18), frameon=False, fontsize=8.8)

    fig.suptitle(f"Katılımcı Demografisi, Ekran Süresi ve Cihaz Dağılımı (N = {n})", fontsize=13, fontweight="bold", color=NAVY, y=0.99)
    plt.tight_layout(rect=[0, 0.04, 1, 0.93])
    out_path = out_dir / "01_demografi_ve_cihaz.png"
    fig.savefig(out_path, dpi=300, facecolor=BG_LIGHT)
    plt.close(fig)
    return out_path


def chart_02_pain_and_impact(data: Dict[str, Any], metrics: Dict[str, Any], out_dir: Path) -> Path:
    """Bölgesel ağrı dağılımı ve Farkındalık vs Verim Etkisi (2 panel)."""
    q = data["questions"]
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13.2, 4.5), dpi=300, gridspec_kw={"width_ratios": [1.15, 1.0]})
    fig.patch.set_facecolor(BG_LIGHT)

    # Panel 1: Boyun, Omuz, Bel — Arada Sırada vs Sık Sık
    pc = q["pain_regions"]["counts"]
    pn = q["pain_regions"]["n"]
    regions = ["Bel", "Omuz", "Boyun"]
    occasional = [
        pct(pc.get("Arada sırada bel ağrısı", 0), pn),
        pct(pc.get("Arada sırada omuz ağrısı", 0), pn),
        pct(pc.get("Arada sırada boyun ağrısı", 0), pn),
    ]
    frequent = [
        pct(pc.get("Sık sık bel ağrısı", 0), pn),
        pct(pc.get("Sık sık omuz ağrısı", 0), pn),
        pct(pc.get("Sık sık boyun ağrısı", 0), pn),
    ]
    x = np.arange(len(regions))
    w = 0.34
    b1 = ax1.bar(x - w / 2, occasional, width=w, color=AMBER_LIGHT, label="Arada sırada")
    b2 = ax1.bar(x + w / 2, frequent, width=w, color=RED, label="Sık sık")
    ax1.set_xticks(x)
    ax1.set_xticklabels(regions, fontsize=10.5, fontweight="bold")
    ax1.set_ylabel("Katılımcı Oranı (%)", fontsize=9.5)
    ax1.set_ylim(0, 56)
    ax1.set_title(
        f"Son 3 Ayda Bölgesel Ağrı (Çoklu Seçim) — En Az 1 Ağrı: %{metrics['any_pain_pct']:.1f}",
        fontsize=10.5,
        fontweight="bold",
        color=SLATE,
        pad=10,
    )
    ax1.spines["top"].set_visible(False)
    ax1.spines["right"].set_visible(False)
    ax1.grid(axis="y", linestyle="--", alpha=0.35, color="#A0AEC0")
    ax1.set_axisbelow(True)
    for bars in (b1, b2):
        for bar in bars:
            h = bar.get_height()
            ax1.text(bar.get_x() + bar.get_width() / 2, h + 1.2, f"%{h:.1f}", ha="center", va="bottom", fontsize=8.8, fontweight="bold", color=SLATE)
    ax1.legend(frameon=False, fontsize=9.2, loc="upper right")
    ax1.text(
        0.02,
        0.92,
        f"Hiç ağrı yaşamayan: sadece %{pct(pc.get('Hiç', 0), pn):.1f} ({pc.get('Hiç', 0)} kişi)",
        transform=ax1.transAxes,
        fontsize=8.8,
        color=TEAL,
        fontweight="bold",
        bbox={"boxstyle": "round,pad=0.3", "facecolor": "#E3F1EF", "edgecolor": TEAL, "linewidth": 0.7},
    )

    # Panel 2: Oturma Farkındalığı vs Verim Etkisi (Likert 1-5)
    aw_c = q["posture_awareness"]["counts"]
    aw_n = q["posture_awareness"]["n"]
    pr_c = q["productivity_impact"]["counts"]
    pr_n = q["productivity_impact"]["n"]
    scales = ["1", "2", "3", "4", "5"]
    aw_vals = [pct(aw_c.get(s, 0), aw_n) for s in scales]
    pr_vals = [pct(pr_c.get(s, 0), pr_n) for s in scales]
    x2 = np.arange(len(scales))
    b3 = ax2.bar(x2 - w / 2, aw_vals, width=w, color=TEAL, label=f"Oturma Farkındalığı (Ort: {metrics['likert']['posture_awareness']['mean']:.2f}/5)")
    b4 = ax2.bar(x2 + w / 2, pr_vals, width=w, color=AMBER, label=f"Verime Etkisi (Ort: {metrics['likert']['productivity_impact']['mean']:.2f}/5)")
    ax2.set_xticks(x2)
    ax2.set_xticklabels(["1\n(Çok Düşük)", "2", "3", "4", "5\n(Çok Yüksek)"], fontsize=9)
    ax2.set_ylabel("Katılımcı Oranı (%)", fontsize=9.5)
    ax2.set_ylim(0, 48)
    ax2.set_title("Düşük Oturma Farkındalığı vs Yüksek Verim Kaybı", fontsize=10.5, fontweight="bold", color=SLATE, pad=10)
    ax2.spines["top"].set_visible(False)
    ax2.spines["right"].set_visible(False)
    ax2.grid(axis="y", linestyle="--", alpha=0.35, color="#A0AEC0")
    ax2.set_axisbelow(True)
    for bars in (b3, b4):
        for bar in bars:
            h = bar.get_height()
            if h > 0:
                ax2.text(bar.get_x() + bar.get_width() / 2, h + 1.0, f"%{h:.0f}", ha="center", va="bottom", fontsize=8.0, fontweight="bold", color=SLATE)
    ax2.legend(frameon=False, fontsize=8.8, loc="upper right")

    plt.tight_layout()
    out_path = out_dir / "02_agri_ve_verim.png"
    fig.savefig(out_path, dpi=300, facecolor=BG_LIGHT)
    plt.close(fig)
    return out_path


def chart_03_existing_solutions(data: Dict[str, Any], out_dir: Path) -> Path:
    """Mevcut çözüm kullanımı ve kullanmama nedenleri (2 panel)."""
    q = data["questions"]
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13.2, 4.3), dpi=300)
    fig.patch.set_facecolor(BG_LIGHT)

    # Panel 1: Kullanılan yöntemler
    u_counts = q["used_solutions"]["counts"]
    u_n = q["used_solutions"]["n"]
    items = sorted(u_counts.items(), key=lambda kv: kv[1], reverse=True)
    labels = [k for k, _ in items]
    vals = [v for _, v in items]
    pcts = [pct(v, u_n) for v in vals]
    colors = [RED if lbl == "Hiçbiri" else (AMBER if lbl == "Giyilebilir cihaz" else TEAL) for lbl in labels]
    y = np.arange(len(labels))
    bars = ax1.barh(y, pcts, color=colors, height=0.58)
    ax1.set_yticks(y)
    ax1.set_yticklabels(labels, fontsize=9.5, fontweight="bold")
    ax1.invert_yaxis()
    ax1.set_xlim(0, 76)
    ax1.set_xlabel("Katılımcı Oranı (%)", fontsize=9)
    ax1.set_title("Duruş Düzeltmek İçin Kullanılan Yöntemler (Çoklu Seçim)", fontsize=10.5, fontweight="bold", color=SLATE, pad=10)
    _style_ax(ax1)
    for bar, v, p in zip(bars, vals, pcts):
        ax1.text(bar.get_width() + 1.5, bar.get_y() + bar.get_height() / 2, f"%{p:.1f} ({v})", va="center", fontsize=8.8, fontweight="bold", color=SLATE)

    # Panel 2: Kullanmama nedenleri
    r_counts = q["non_use_reason"]["counts"]
    r_n = q["non_use_reason"]["n"]
    r_items = sorted(r_counts.items(), key=lambda kv: kv[1], reverse=True)
    r_labels = [k for k, _ in r_items]
    r_vals = [v for _, v in r_items]
    r_pcts = [pct(v, r_n) for v in r_vals]
    r_colors = [SLATE, TEAL, RED, AMBER, GRAY_TEXT]
    y2 = np.arange(len(r_labels))
    bars2 = ax2.barh(y2, r_pcts, color=r_colors[: len(r_labels)], height=0.58)
    ax2.set_yticks(y2)
    ax2.set_yticklabels(r_labels, fontsize=9.5, fontweight="bold")
    ax2.invert_yaxis()
    ax2.set_xlim(0, 72)
    ax2.set_xlabel("Katılımcı Oranı (%)", fontsize=9)
    ax2.set_title("Duruş Aracı Kullanmama Nedenleri", fontsize=10.5, fontweight="bold", color=SLATE, pad=10)
    _style_ax(ax2)
    for bar, v, p in zip(bars2, r_vals, r_pcts):
        ax2.text(bar.get_width() + 1.5, bar.get_y() + bar.get_height() / 2, f"%{p:.1f} ({v})", va="center", fontsize=8.8, fontweight="bold", color=SLATE)

    plt.tight_layout()
    out_path = out_dir / "03_mevcut_cozumler.png"
    fig.savefig(out_path, dpi=300, facecolor=BG_LIGHT)
    plt.close(fig)
    return out_path


def chart_04_features_and_alerts(data: Dict[str, Any], out_dir: Path) -> Path:
    """Önemli özellikler, uyarı şekli ve uyarı aralığı (3 panel)."""
    q = data["questions"]
    fig, axes = plt.subplots(1, 3, figsize=(13.2, 4.3), dpi=300)
    fig.patch.set_facecolor(BG_LIGHT)

    # Panel 1: Önemli Özellikler
    ax = axes[0]
    f_counts = q["important_features"]["counts"]
    f_n = q["important_features"]["n"]
    f_items = sorted(f_counts.items(), key=lambda kv: kv[1], reverse=True)
    f_labels = [k for k, _ in f_items]
    f_vals = [v for _, v in f_items]
    f_pcts = [pct(v, f_n) for v in f_vals]
    y = np.arange(len(f_labels))
    bars = ax.barh(y, f_pcts, color=[TEAL, TEAL_LIGHT, AMBER, SLATE][: len(f_labels)], height=0.55)
    ax.set_yticks(y)
    ax.set_yticklabels(f_labels, fontsize=9.2, fontweight="bold")
    ax.invert_yaxis()
    ax.set_xlim(0, 82)
    ax.set_xlabel("Oran (%)", fontsize=9)
    ax.set_title(f"Önemli Özellikler (N={f_n})", fontsize=10.8, fontweight="bold", color=SLATE, pad=10)
    _style_ax(ax)
    for bar, v, p in zip(bars, f_vals, f_pcts):
        ax.text(bar.get_width() + 1.8, bar.get_y() + bar.get_height() / 2, f"%{p:.1f} ({v})", va="center", fontsize=8.6, fontweight="bold", color=SLATE)

    # Panel 2: Uyarı Şekli
    ax = axes[1]
    ax.set_facecolor(BG_LIGHT)
    a_counts = q["alert_preference"]["counts"]
    a_n = q["alert_preference"]["n"]
    a_labels = list(a_counts.keys())
    a_vals = [a_counts[k] for k in a_labels]
    a_colors = [TEAL, AMBER, SLATE]
    wedges, _ = ax.pie(
        a_vals,
        colors=a_colors[: len(a_labels)],
        startangle=120,
        wedgeprops={"width": 0.44, "edgecolor": BG_LIGHT, "linewidth": 2},
    )
    vis_pct = pct(a_counts.get("Ekran bildirimi", 0) + a_counts.get("İkisi de", 0), a_n)
    ax.text(0, 0.05, f"%{vis_pct:.1f}", ha="center", va="center", fontsize=17, fontweight="bold", color=TEAL)
    ax.text(0, -0.22, "Görsel Dahil", ha="center", va="center", fontsize=9, fontweight="bold", color=GRAY_TEXT)
    ax.set_title("Uyarı Şekli Tercihi", fontsize=10.8, fontweight="bold", color=SLATE, pad=10)
    leg_labels = [f"{lbl}: %{pct(v, a_n):.1f} ({v})" for lbl, v in zip(a_labels, a_vals)]
    ax.legend(wedges, leg_labels, loc="lower center", bbox_to_anchor=(0.5, -0.2), frameon=False, fontsize=8.8)

    # Panel 3: Uyarı Süresi
    ax = axes[2]
    i_counts = q["alert_interval"]["counts"]
    i_n = q["alert_interval"]["n"]
    i_labels = ["10 dakika", "20 dakika", "30 dakika", "60 dakika"]
    i_vals = [i_counts.get(k, 0) for k in i_labels]
    i_pcts = [pct(v, i_n) for v in i_vals]
    x = np.arange(len(i_labels))
    bar_colors = [TEAL_LIGHT, TEAL, AMBER_LIGHT, GRAY_LIGHT]
    bars = ax.bar(x, i_pcts, color=bar_colors, width=0.55)
    ax.set_xticks(x)
    ax.set_xticklabels(["10 dk", "20 dk", "30 dk", "60 dk"], fontsize=9.5, fontweight="bold")
    ax.set_ylabel("Oran (%)", fontsize=9)
    ax.set_ylim(0, 48)
    ax.set_title("Sabit Duruş Uyarı Aralığı", fontsize=10.8, fontweight="bold", color=SLATE, pad=10)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.grid(axis="y", linestyle="--", alpha=0.35, color="#A0AEC0")
    ax.set_axisbelow(True)
    for bar, v, p in zip(bars, i_vals, i_pcts):
        ax.text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 1.2, f"%{p:.1f}\n({v})", ha="center", va="bottom", fontsize=8.5, fontweight="bold", color=SLATE)

    plt.tight_layout(rect=[0, 0.04, 1, 0.98])
    out_path = out_dir / "04_ozellik_ve_uyari.png"
    fig.savefig(out_path, dpi=300, facecolor=BG_LIGHT)
    plt.close(fig)
    return out_path


def chart_05_privacy_and_acceptance(data: Dict[str, Any], metrics: Dict[str, Any], out_dir: Path) -> Path:
    """Kamera gizlilik endişesi ve yerel işleme güvencesiyle kabul oranı (2 panel)."""
    q = data["questions"]
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13.2, 4.4), dpi=300, gridspec_kw={"width_ratios": [1.15, 1.0]})
    fig.patch.set_facecolor(BG_LIGHT)

    # Panel 1: Kamera Rahatsızlığı (1-5)
    dc = q["camera_discomfort"]["counts"]
    dn = q["camera_discomfort"]["n"]
    scales = ["1", "2", "3", "4", "5"]
    d_vals = [dc.get(s, 0) for s in scales]
    d_pcts = [pct(v, dn) for v in d_vals]
    colors = [TEAL, TEAL_LIGHT, AMBER_LIGHT, AMBER, RED]
    x = np.arange(len(scales))
    bars = ax1.bar(x, d_pcts, color=colors, width=0.58)
    ax1.set_xticks(x)
    ax1.set_xticklabels(["1\n(Hiç)", "2", "3\n(Orta)", "4", "5\n(Çok Rahatsız)"], fontsize=9.2)
    ax1.set_ylabel("Katılımcı Oranı (%)", fontsize=9.5)
    ax1.set_ylim(0, 48)
    disc_mean = metrics["likert"]["camera_discomfort"]["mean"]
    disc_high = metrics["likert"]["camera_discomfort"]["high_pct"]
    ax1.set_title(f"Kameranın Açık Olmasından Rahatsızlık (Ort: {disc_mean:.2f}/5)", fontsize=10.8, fontweight="bold", color=SLATE, pad=10)
    ax1.spines["top"].set_visible(False)
    ax1.spines["right"].set_visible(False)
    ax1.grid(axis="y", linestyle="--", alpha=0.35, color="#A0AEC0")
    ax1.set_axisbelow(True)
    for bar, v, p in zip(bars, d_vals, d_pcts):
        ax1.text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 1.0, f"%{p:.1f} ({v})", ha="center", va="bottom", fontsize=8.8, fontweight="bold", color=SLATE)
    ax1.text(
        0.02,
        0.88,
        f"Yüksek rahatsızlık (4–5): %{disc_high:.1f}",
        transform=ax1.transAxes,
        fontsize=9,
        fontweight="bold",
        color=RED,
        bbox={"boxstyle": "round,pad=0.3", "facecolor": "#FFF5F5", "edgecolor": RED, "linewidth": 0.7},
    )

    # Panel 2: Yerel işleme güvencesiyle kabul
    ax2.set_facecolor(BG_LIGHT)
    pc = q["local_privacy_acceptance"]["counts"]
    pn = q["local_privacy_acceptance"]["n"]
    p_labels = ["Evet", "Kararsızım", "Hayır"]
    p_vals = [pc.get(k, 0) for k in p_labels]
    p_colors = [TEAL, AMBER, RED]
    wedges, _ = ax2.pie(
        p_vals,
        colors=p_colors,
        startangle=130,
        wedgeprops={"width": 0.44, "edgecolor": BG_LIGHT, "linewidth": 2.5},
    )
    ax2.text(0, 0.08, f"%{metrics['priv_open_pct']:.1f}", ha="center", va="center", fontsize=18, fontweight="bold", color=TEAL)
    ax2.text(0, -0.18, "Evet + Kararsız\n(Kazanılabilir)", ha="center", va="center", fontsize=8.8, fontweight="bold", color=GRAY_TEXT)
    ax2.set_title("Veri Yerelde Kalsa Kullanır mıydınız?", fontsize=10.8, fontweight="bold", color=SLATE, pad=10)
    leg_labels = [f"{lbl}: %{pct(v, pn):.1f} ({v} kişi)" for lbl, v in zip(p_labels, p_vals)]
    ax2.legend(wedges, leg_labels, loc="lower center", bbox_to_anchor=(0.5, -0.18), frameon=False, fontsize=9.2)

    plt.tight_layout(rect=[0, 0.04, 1, 0.98])
    out_path = out_dir / "05_gizlilik_ve_kabul.png"
    fig.savefig(out_path, dpi=300, facecolor=BG_LIGHT)
    plt.close(fig)
    return out_path


def write_markdown_report(metrics: Dict[str, Any], out_dir: Path) -> Path:
    """Analiz raporuna doğrudan eklenebilecek özet bulgu raporunu üretir."""
    lk = metrics["likert"]
    md = f"""# Anket Bulguları Özeti

- **Kaynak:** {metrics['meta']['source']}
- **Tarih:** {metrics['meta']['date']}
- **Toplam Yanıt Sayısı (N):** {metrics['n_total']}

## Temel Göstergeler (KPI)

| Gösterge | Değer | Tasarım / Gereksinim Karşılığı |
| :--- | :---: | :--- |
| 18–24 yaş / Öğrenci oranı | %{metrics['age_18_24_pct']} / %{metrics['student_pct']} | Pilot örneklem üniversite öğrencileri ağırlıklıdır; veri toplama sürdürülüyor. |
| Günde 4+ saat ekran kullanımı | %{metrics['hours_4plus_pct']} | Uzun süreli masa başı kullanım riskini doğrular. |
| Dizüstü bilgisayar kullanımı | %{metrics['laptop_pct']} | Ek donanımsız ön cephe web kamerası kararını (0 TL) doğrular. |
| Son 3 ayda en az 1 bölgede ağrı | **%{metrics['any_pain_pct']}** | Problemin yaygınlığını ve sistem ihtiyacını güçlü biçimde doğrular. |
| Oturma farkındalığı (1–5 ort.) | **{lk['posture_awareness']['mean']}** (SD={lk['posture_awareness']['std']}) | Kullanıcılar kendi duruşlarını fark edemiyor → anlık geri bildirim şart. |
| Ağrının verime etkisi (1–5 ort.) | **{lk['productivity_impact']['mean']}** (SD={lk['productivity_impact']['std']}) | Yüksek verim kaybı (% {lk['productivity_impact']['high_pct']} 4–5 puan). |
| Hiç araç kullanmayan / Giyilebilir | %{metrics['used_none_pct']} / %{metrics['wearable_pct']} | Giyilebilir sensör benimsenmemiş; yazılımsal çözüm erişilebilirliği artırır. |
| En çok istenen özellik | **{metrics['top_feature']} (%{metrics['top_feature_pct']})** | Gerçek zamanlı bildirim (< 1 sn gecikme) çekirdek gereksinimdir. |
| Ekran bildirimi dahil tercih | %{metrics['visual_included_pct']} | Varsayılan masaüstü bildirimi + opsiyonel sesli uyarı. |
| En popüler uyarı aralığı | **{metrics['top_interval']} (%{metrics['top_interval_pct']})** | Sabit duruş uyarısında 20 dk varsayılan (10/20/30/60 dk ayarlanabilir). |
| Kamera rahatsızlığı (1–5 ort.) | **{lk['camera_discomfort']['mean']}** (%{lk['camera_discomfort']['high_pct']} yüksek) | En kritik risk; tam yerel işleme ve tek tıkla kamera kapatma zorunlu. |
| Yerel güvenceyle kullanım | Evet %{metrics['priv_yes_pct']} / Kararsız %{metrics['priv_maybe_pct']} / Hayır %{metrics['priv_no_pct']} | Şeffaf KVKK ve açık kaynak güveni ile %{metrics['priv_open_pct']} potansiyel kabul. |

## Açık Uçlu Katılımcı Geri Bildirimleri ({len(metrics['open_feedback'])} yanıt)
"""
    for idx, resp in enumerate(metrics["open_feedback"], 1):
        md += f"{idx}. *\"{resp}\"*\n"

    out_path = out_dir / "anket_ozet_rapor.md"
    out_path.write_text(md, encoding="utf-8")
    return out_path


def run_analysis(input_path: Path, out_dir: Path) -> Dict[str, Any]:
    """Tam analiz boru hattını çalıştırır ve tüm çıktıları üretir."""
    out_dir.mkdir(parents=True, exist_ok=True)
    data = load_survey_data(input_path)
    metrics = compute_summary_metrics(data)

    charts = [
        chart_01_demographics(data, out_dir),
        chart_02_pain_and_impact(data, metrics, out_dir),
        chart_03_existing_solutions(data, out_dir),
        chart_04_features_and_alerts(data, out_dir),
        chart_05_privacy_and_acceptance(data, metrics, out_dir),
    ]

    metrics["generated_charts"] = [str(p) for p in charts]
    metrics_path = out_dir / "summary_metrics.json"
    metrics_path.write_text(json.dumps(metrics, ensure_ascii=False, indent=2), encoding="utf-8")
    md_path = write_markdown_report(metrics, out_dir)
    metrics["markdown_report"] = str(md_path)
    return metrics


def main() -> None:
    base_dir = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(description="Postür Ergonomisi Anket Analizi ve Grafik Üreticisi")
    parser.add_argument(
        "--input",
        type=Path,
        default=base_dir / "data" / "anket_ozet_24.json",
        help="Özet JSON veya Google Forms CSV dosya yolu",
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=base_dir / "charts",
        help="Grafiklerin ve özet çıktıların yazılacağı klasör",
    )
    args = parser.parse_args()
    metrics = run_analysis(args.input, args.out_dir)
    print(f"Analiz tamamlandı: N={metrics['n_total']} yanıt ({metrics['meta']['source']})")
    print(f"Ağrı yaygınlığı: %{metrics['any_pain_pct']} | Dizüstü: %{metrics['laptop_pct']} | Farkındalık Ort: {metrics['likert']['posture_awareness']['mean']}/5")
    print(f"Üretilen grafik sayısı: {len(metrics['generated_charts'])} -> {args.out_dir}")


if __name__ == "__main__":
    main()
