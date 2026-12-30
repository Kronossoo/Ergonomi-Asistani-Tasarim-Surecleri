#!/usr/bin/env python3
"""
Analiz Fazı için Bağlam Diyagramı (DFD-0) ve Seviye 1 Veri Akış Diyagramı (DFD-1) üreticisi.
"""

from __future__ import annotations

import os
from pathlib import Path
import tempfile

os.environ.setdefault("MPLCONFIGDIR", str(Path(tempfile.gettempdir()) / "ergonomi_mplconfig"))

import matplotlib

matplotlib.use("Agg")
import matplotlib.patches as patches
import matplotlib.pyplot as plt

NAVY = "#111A2E"
SLATE = "#14213D"
TEAL = "#0D7C70"
TEAL_BG = "#E3F1EF"
AMBER = "#E8920C"
AMBER_BG = "#FEF5E7"
GRAY_TEXT = "#4A5568"
BG_LIGHT = "#F5F7F8"
WHITE = "#FFFFFF"

plt.rcParams["font.family"] = "DejaVu Sans"


def _draw_entity(ax: plt.Axes, x: float, y: float, w: float, h: float, text: str) -> None:
    box = patches.FancyBboxPatch(
        (x, y),
        w,
        h,
        boxstyle="round,pad=0.06,rounding_size=0.08",
        facecolor=NAVY,
        edgecolor=NAVY,
        linewidth=1.5,
        zorder=3,
    )
    ax.add_patch(box)
    ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", color=WHITE, fontsize=10, fontweight="bold", zorder=4)


def _draw_process(ax: plt.Axes, x: float, y: float, w: float, h: float, code: str, title: str, accent: str = TEAL) -> None:
    box = patches.FancyBboxPatch(
        (x, y),
        w,
        h,
        boxstyle="round,pad=0.04,rounding_size=0.14",
        facecolor=WHITE,
        edgecolor=accent,
        linewidth=2.0,
        zorder=3,
    )
    ax.add_patch(box)
    # Üst şerit (işlem numarası)
    hdr_h = h * 0.30
    hdr = patches.FancyBboxPatch(
        (x, y + h - hdr_h),
        w,
        hdr_h,
        boxstyle="round,pad=0.04,rounding_size=0.14",
        facecolor=accent,
        edgecolor=accent,
        linewidth=1.0,
        zorder=3.5,
    )
    ax.add_patch(hdr)
    ax.text(x + w / 2, y + h - hdr_h / 2, code, ha="center", va="center", color=WHITE, fontsize=9.2, fontweight="bold", zorder=4)
    ax.text(x + w / 2, y + (h - hdr_h) / 2, title, ha="center", va="center", color=SLATE, fontsize=9.2, fontweight="bold", zorder=4)


def _draw_datastore(ax: plt.Axes, x: float, y: float, w: float, h: float, code: str, title: str) -> None:
    # Klasik açık uçlu veri deposu (sol kapalı, sağ açık)
    rect = patches.Rectangle((x, y), w, h, facecolor=AMBER_BG, edgecolor="none", zorder=2.5)
    ax.add_patch(rect)
    ax.plot([x, x + w], [y + h, y + h], color=AMBER, linewidth=2.0, zorder=3)
    ax.plot([x, x + w], [y, y], color=AMBER, linewidth=2.0, zorder=3)
    ax.plot([x, x], [y, y + h], color=AMBER, linewidth=2.0, zorder=3)
    ax.plot([x + 0.55, x + 0.55], [y, y + h], color=AMBER, linewidth=1.4, zorder=3)
    ax.text(x + 0.275, y + h / 2, code, ha="center", va="center", color=AMBER, fontsize=9.2, fontweight="bold", zorder=4)
    ax.text(x + 0.55 + (w - 0.55) / 2, y + h / 2, title, ha="center", va="center", color=SLATE, fontsize=8.8, fontweight="bold", zorder=4)


def _arrow(
    ax: plt.Axes,
    p1: tuple[float, float],
    p2: tuple[float, float],
    label: str = "",
    label_pos: tuple[float, float] | None = None,
    rad: float = 0.0,
    color: str = GRAY_TEXT,
    fontsize: float = 8.2,
) -> None:
    arr = patches.FancyArrowPatch(
        p1,
        p2,
        connectionstyle=f"arc3,rad={rad}",
        arrowstyle="-|>,head_length=6.5,head_width=3.8",
        color=color,
        linewidth=1.5,
        zorder=2,
    )
    ax.add_patch(arr)
    if label:
        lx, ly = label_pos if label_pos else ((p1[0] + p2[0]) / 2, (p1[1] + p2[1]) / 2)
        ax.text(
            lx,
            ly,
            label,
            ha="center",
            va="center",
            fontsize=fontsize,
            color=SLATE,
            fontweight="bold",
            bbox={"boxstyle": "round,pad=0.2", "facecolor": BG_LIGHT, "edgecolor": "none", "alpha": 0.92},
            zorder=5,
        )


def generate_dfd_0(out_dir: Path) -> Path:
    """Bağlam Diyagramı (DFD Seviye 0)."""
    fig, ax = plt.subplots(figsize=(13.2, 4.8), dpi=300)
    fig.patch.set_facecolor(BG_LIGHT)
    ax.set_facecolor(BG_LIGHT)
    ax.set_xlim(0, 13.2)
    ax.set_ylim(0, 4.8)
    ax.axis("off")

    # Dış varlıklar
    _draw_entity(ax, 0.25, 2.95, 2.25, 1.05, "KULLANICI\n(Öğrenci / Çalışan)")
    _draw_entity(ax, 0.25, 0.85, 2.25, 1.05, "DAHİLİ WEB\nKAMERASI")
    _draw_entity(ax, 10.65, 1.85, 2.30, 1.15, "İŞLETİM SİSTEMİ\nBİLDİRİM / SES")

    # Merkez sistem (0.0)
    _draw_process(
        ax,
        4.85,
        1.25,
        3.40,
        2.35,
        "SİSTEM 0.0",
        "Yapay Zekâ Destekli\nPostür Ergonomisi\nAsistanı\n(Tamamen Yerel / Offline)",
        accent=TEAL,
    )

    # Akışlar: Kullanıcı <-> Sistem
    _arrow(ax, (2.56, 3.62), (4.80, 3.22), "Kalibrasyon komutu,\nKVKK onayı, ayarlar,\ndurdur / sil komutu", (3.68, 4.02), rad=-0.08)
    _arrow(ax, (4.80, 2.72), (2.56, 3.10), "Canlı duruş skoru,\negzersiz rehberi, raporlar", (3.68, 2.40), rad=-0.08, color=TEAL)

    # Akış: Kamera -> Sistem
    _arrow(ax, (2.56, 1.38), (4.80, 1.75), "720p / 30 FPS ham\ngörüntü (yalnızca RAM)", (3.68, 1.02), rad=0.08, color=AMBER)

    # Akış: Sistem <-> OS Bildirim
    _arrow(ax, (8.30, 2.68), (10.60, 2.68), "Görsel Toast / notify-send\nve sesli uyarı tetiği", (9.45, 3.12), color=TEAL)
    _arrow(ax, (10.60, 2.18), (8.30, 2.18), "Bildirim iletim / kapatma\ndurumu", (9.45, 1.74), color=GRAY_TEXT)

    # Gizlilik sınırı notu
    ax.text(
        6.60,
        0.36,
        "Güvenlik Sınırı: Dış sunucu veya internet akışı YOKTUR — tüm görüntü kareleri bellekte işlenip anında silinir.",
        ha="center",
        va="center",
        fontsize=9.0,
        fontweight="bold",
        color=TEAL,
        bbox={"boxstyle": "round,pad=0.35", "facecolor": TEAL_BG, "edgecolor": TEAL, "linewidth": 0.9},
    )

    out_path = out_dir / "dfd_0_baglam.png"
    fig.savefig(out_path, dpi=300, facecolor=BG_LIGHT, bbox_inches="tight")
    plt.close(fig)
    return out_path


def generate_dfd_1(out_dir: Path) -> Path:
    """Seviye 1 Veri Akış Diyagramı (DFD-1) — çakışmasız düzenli yerleşim."""
    fig, ax = plt.subplots(figsize=(13.6, 5.8), dpi=300)
    fig.patch.set_facecolor(BG_LIGHT)
    ax.set_facecolor(BG_LIGHT)
    ax.set_xlim(0, 13.6)
    ax.set_ylim(0, 5.8)
    ax.axis("off")

    # Dış varlıklar
    _draw_entity(ax, 0.15, 4.05, 1.65, 1.00, "DAHİLİ\nKAMERA")
    _draw_entity(ax, 0.15, 1.85, 1.65, 1.05, "KULLANICI")
    _draw_entity(ax, 11.80, 4.00, 1.65, 1.05, "OS BİLDİRİM\n& SES")

    # Üst sıra: 1.0 -> 3.0 -> 4.0
    _draw_process(ax, 2.55, 3.90, 2.15, 1.35, "1.0", "Görüntü Yakalama &\nPoz Kestirimi\n(OpenCV + BlazePose)")
    _draw_process(ax, 5.75, 3.90, 2.20, 1.35, "3.0", "Duruş Ölçümü &\nSapma Karar Motoru\n(3 Gösterge + Süre)")
    _draw_process(ax, 8.95, 3.90, 2.15, 1.35, "4.0", "Uyarı & Egzersiz\nÖneri Yöneticisi\n(Görsel / Sesli)", accent=AMBER)

    # Orta sıra: 2.0 (sol) ve 5.0 (sağ)
    _draw_process(ax, 2.55, 1.75, 2.15, 1.30, "2.0", "Kişisel Kalibrasyon &\nKVKK / Gizlilik\nYönetimi", accent=NAVY)
    _draw_process(ax, 8.35, 1.75, 2.25, 1.30, "5.0", "Günlük Raporlama &\nVeri Silme (KVKK)")

    # Alt şerit: 3 SQLite veri deposu
    _draw_datastore(ax, 2.35, 0.25, 2.65, 0.65, "D1", "kalibrasyon_profili")
    _draw_datastore(ax, 5.55, 0.25, 2.60, 0.65, "D2", "durus_loglari")
    _draw_datastore(ax, 8.70, 0.25, 2.65, 0.65, "D3", "egzersiz_katalogu")

    # Üst sıra yatay akışlar (geniş boşluklarda)
    _arrow(ax, (1.84, 4.55), (2.50, 4.55), "720p\n(RAM)", (2.17, 5.02), fontsize=7.6)
    _arrow(ax, (4.75, 4.55), (5.70, 4.55), "33 vücut\nnoktası", (5.22, 4.98), fontsize=7.6, color=TEAL)
    _arrow(ax, (8.00, 4.55), (8.90, 4.55), "İhlal türü\n& süre", (8.45, 4.98), fontsize=7.6, color=AMBER)
    _arrow(ax, (11.15, 4.55), (11.75, 4.55), "Toast /\nses", (11.45, 5.00), fontsize=7.6, color=AMBER)

    # Kullanıcı <-> 2.0
    _arrow(ax, (1.84, 2.48), (2.50, 2.48), "Onay /\nkalibrasyon", (2.16, 2.95), fontsize=7.3)

    # 1.0 <-> 2.0
    _arrow(ax, (3.20, 3.85), (3.20, 3.10), "Anlık poz", (2.58, 3.48), fontsize=7.2, color=GRAY_TEXT)
    _arrow(ax, (4.05, 3.10), (4.05, 3.85), "Kamera\nizni", (4.55, 3.48), fontsize=7.2, color=NAVY)

    # 2.0 -> D1
    _arrow(ax, (3.62, 1.70), (3.62, 0.94), "Referans\nkaydı", (3.00, 1.32), fontsize=7.4, color=AMBER)

    # D1 -> 3.0
    _arrow(ax, (4.55, 0.94), (6.20, 3.85), "Referans\neşikler", (5.25, 2.65), rad=-0.06, fontsize=7.5, color=AMBER)

    # 3.0 -> D2
    _arrow(ax, (6.85, 3.85), (6.85, 0.94), "Skor & ihlal\nkaydı", (6.85, 2.42), fontsize=7.5, color=TEAL)

    # D2 -> 5.0
    _arrow(ax, (7.70, 0.94), (8.85, 1.70), "Günlük\nözetler", (8.10, 1.38), fontsize=7.4, color=TEAL)

    # D3 -> 4.0 (sağ dış kenardan 5.0'a değmeden yukarı)
    _arrow(ax, (11.10, 0.94), (10.90, 3.85), "Bölgesel\negzersiz", (11.55, 2.50), rad=0.14, fontsize=7.5, color=AMBER)

    # 5.0 -> Kullanıcı (2.0 ve D1 arasından temiz koridorla sola gider, kutu üstünden geçmez!)
    ax.plot([8.30, 5.20, 5.20, 1.15, 1.15], [1.95, 1.95, 1.25, 1.25, 1.78], color=TEAL, linewidth=1.6, zorder=2)
    ax.annotate(
        "",
        xy=(1.15, 1.82),
        xytext=(1.15, 1.65),
        arrowprops={"arrowstyle": "-|>,head_length=0.55,head_width=0.32", "color": TEAL, "lw": 1.6},
        zorder=3,
    )
    ax.text(
        1.15,
        1.00,
        "Günlük duruş raporu ve KVKK veri silme onayı",
        ha="left",
        va="center",
        fontsize=7.6,
        fontweight="bold",
        color=TEAL,
        bbox={"boxstyle": "round,pad=0.22", "facecolor": BG_LIGHT, "edgecolor": "none", "alpha": 0.95},
        zorder=5,
    )

    out_path = out_dir / "dfd_1_veri_akisi.png"
    fig.savefig(out_path, dpi=300, facecolor=BG_LIGHT, bbox_inches="tight")
    plt.close(fig)
    return out_path


def generate_all_dfds(out_dir: Path) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    return [generate_dfd_0(out_dir), generate_dfd_1(out_dir)]


if __name__ == "__main__":
    base = Path(__file__).resolve().parent / "charts"
    paths = generate_all_dfds(base)
    for p in paths:
        print("Üretildi:", p)
