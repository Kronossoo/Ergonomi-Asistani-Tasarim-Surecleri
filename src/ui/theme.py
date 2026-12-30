"""Uygulamanın renk paletleri, ortak stil sayfası ve görsel yardımcıları.

Açık ve koyu tema tek bir `Palette` tanımından türetilir; stil sayfasındaki her
renk bir palet alanına karşılık gelir, böylece ikinci bir tema eklemek için
şablonu değil yalnızca paleti yazmak yeterlidir.
"""

from __future__ import annotations

from dataclasses import dataclass, fields

from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import QGraphicsDropShadowEffect, QWidget

from src.config import resource_path


@dataclass(frozen=True)
class Palette:
    """Stil sayfasının ve çizilen bileşenlerin kullandığı renk belirteçleri."""

    name: str

    # Yüzeyler ve çerçeveler
    bg: str
    surface: str
    surface_alt: str       # Vurgulu/hover yüzeyi
    border: str
    border_strong: str     # Düğme çerçevesi, kaydırma çubuğu

    # Yazı
    text: str
    muted: str             # İkincil yazı
    muted_strong: str      # İpucu ve onay kutusu yazısı
    on_primary: str        # Vurgu rengi üzerindeki yazı

    # Vurgu (teal)
    primary: str
    primary_dark: str
    primary_soft: str      # Rozet zemini, seçili liste satırı
    primary_tint: str      # İkincil düğme çerçevesi
    primary_wash: str      # İkincil düğme hover zemini
    primary_glow: str      # Degrade açık uç

    # Durum renkleri
    good: str
    warn: str
    bad: str
    danger_strong: str
    danger_tint: str
    danger_wash: str

    # Video alanı degradesi
    video_from: str
    video_to: str

    # İpucu balonu
    tooltip_bg: str
    tooltip_text: str

    # Kart gölgesinin koyuluğu (0–255)
    shadow_alpha: int

    def as_dict(self) -> dict:
        return {f.name.upper(): getattr(self, f.name) for f in fields(self)}


LIGHT = Palette(
    name="acik",
    bg="#F1F5F9",
    surface="#FFFFFF",
    surface_alt="#F8FAFC",
    border="#E2E8F0",
    border_strong="#CBD5E1",
    text="#0F172A",
    muted="#64748B",
    muted_strong="#475569",
    on_primary="#FFFFFF",
    primary="#0D9488",
    primary_dark="#0F766E",
    primary_soft="#CCFBF1",
    primary_tint="#99F6E4",
    primary_wash="#F0FDFA",
    primary_glow="#5EEAD4",
    good="#0D9488",
    warn="#F59E0B",
    bad="#EF4444",
    danger_strong="#DC2626",
    danger_tint="#FECACA",
    danger_wash="#FEF2F2",
    video_from="#0F172A",
    video_to="#1E293B",
    tooltip_bg="#0F172A",
    tooltip_text="#FFFFFF",
    shadow_alpha=22,
)

DARK = Palette(
    name="koyu",
    bg="#0B1220",
    surface="#111A2B",
    surface_alt="#18243A",
    border="#1F2C40",
    border_strong="#2B3B55",
    text="#E6EDF6",
    muted="#93A3B8",
    muted_strong="#AEBCCD",
    on_primary="#042F2C",
    primary="#14B8A6",
    primary_dark="#5EEAD4",      # Koyu zeminde vurgulu yazı açık olmalı
    primary_soft="#0F2E2B",
    primary_tint="#1E5F58",
    primary_wash="#13302D",
    primary_glow="#2DD4BF",
    good="#2DD4BF",
    warn="#FBBF24",
    bad="#F87171",
    danger_strong="#FCA5A5",
    danger_tint="#5B2525",
    danger_wash="#2A1517",
    video_from="#060B15",
    video_to="#101B2C",
    tooltip_bg="#E6EDF6",
    tooltip_text="#0F172A",
    shadow_alpha=110,
)

PALETTES = {LIGHT.name: LIGHT, DARK.name: DARK}

_active_palette: Palette = LIGHT


def active_palette() -> Palette:
    """Çizim sırasında geçerli olan paleti verir."""
    return _active_palette


def set_palette(palette: Palette) -> None:
    """Etkin paleti değiştirir; stil sayfası ve bileşenler yeniden çizilmelidir."""
    global _active_palette
    _active_palette = palette


def score_color(score: float, palette: Palette | None = None) -> str:
    """Skor rengi: 75+ iyi, 50–74 dikkat, altı kötü (canlı ekran ve raporda aynı)."""
    p = palette or _active_palette
    return p.good if score >= 75 else (p.warn if score >= 50 else p.bad)


def add_shadow(widget: QWidget, blur: int = 30, offset_y: int = 6,
               alpha: int | None = None) -> None:
    """Kartlara yumuşak gölge verir (koyu temada daha koyu)."""
    effect = QGraphicsDropShadowEffect(widget)
    effect.setBlurRadius(blur)
    effect.setOffset(0, offset_y)
    effect.setColor(QColor(0, 0, 0, _active_palette.shadow_alpha if alpha is None else alpha))
    widget.setGraphicsEffect(effect)


def app_stylesheet(palette: Palette | None = None) -> str:
    """Paletten ve ok simgesi yollarından stil sayfasını üretir (.exe içinde de çalışır)."""
    p = palette or _active_palette
    css = STYLESHEET_TEMPLATE.format(**p.as_dict())
    icons = {
        name: resource_path(f"assets/icons/{name}.svg").as_posix()
        for name in ("chevron_down", "chevron_up")
    }
    return css.replace("{chevron_down}", icons["chevron_down"]).replace(
        "{chevron_up}", icons["chevron_up"]
    )


STYLESHEET_TEMPLATE = """
* {{
    font-family: "-apple-system", "SF Pro Text", "Segoe UI", "Inter", "DejaVu Sans", sans-serif;
}}
QMainWindow, QDialog, QWidget#Page {{
    background-color: {BG};
}}
QWidget {{
    color: {TEXT};
    font-size: 13px;
}}
QLabel {{
    background: transparent;
}}
QToolTip {{
    background: {TOOLTIP_BG}; color: {TOOLTIP_TEXT}; border: none; padding: 6px 8px; border-radius: 6px;
}}

QLabel#Brand {{
    font-size: 15px;
    font-weight: 700;
    color: {TEXT};
    padding: 0 18px 0 16px;
}}
QLabel#Badge {{
    background: {PRIMARY_SOFT};
    color: {PRIMARY_DARK};
    border-radius: 11px;
    padding: 4px 12px;
    font-size: 12px;
    font-weight: 600;
}}

/* Sol kenar çubuğu ve gezinme */
QWidget#Sidebar {{
    background: {SURFACE};
    border-right: 1px solid {BORDER};
}}
QPushButton#NavItem {{
    background: transparent;
    border: none;
    border-radius: 10px;
    padding: 11px 14px;
    text-align: left;
    color: {MUTED};
    font-weight: 600;
}}
QPushButton#NavItem:hover {{
    background: {SURFACE_ALT};
    color: {TEXT};
}}
QPushButton#NavItem:checked {{
    background: {PRIMARY_SOFT};
    color: {PRIMARY_DARK};
}}

/* Kartlar ve başlıklar */
QFrame#Card {{
    background: {SURFACE};
    border: 1px solid {BORDER};
    border-radius: 16px;
}}
QLabel#CardTitle {{
    color: {MUTED};
    font-size: 11px;
    font-weight: 700;
    letter-spacing: 1px;
}}
QLabel#PageTitle {{
    font-size: 22px;
    font-weight: 700;
}}
QLabel#PageSubtitle {{
    color: {MUTED};
    font-size: 13px;
}}
QLabel#Status {{
    font-size: 15px;
    font-weight: 600;
}}
QLabel#MetricName {{
    color: {MUTED};
}}
QLabel#MetricValue {{
    font-weight: 600;
}}
QLabel#Hint {{
    color: {MUTED_STRONG};
    font-size: 12px;
}}
QLabel#EmptyGlyph {{
    color: {BORDER_STRONG};
    font-size: 44px;
}}
QLabel#Video {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 {VIDEO_FROM}, stop:1 {VIDEO_TO});
    color: {MUTED};
    border-radius: 18px;
    font-size: 14px;
}}
QLabel#ReportCard {{
    background: {SURFACE};
    border: 1px solid {BORDER};
    border-radius: 16px;
    padding: 22px 24px;
    font-size: 14px;
}}

/* Düğmeler */
QPushButton {{
    background: {SURFACE};
    color: {TEXT};
    border: 1px solid {BORDER_STRONG};
    border-radius: 10px;
    padding: 10px 18px;
    font-weight: 600;
}}
QPushButton:hover {{
    background: {SURFACE_ALT};
}}
QPushButton:pressed {{
    background: {BORDER};
}}
QPushButton#Primary {{
    color: {ON_PRIMARY};
    border: none;
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {PRIMARY_GLOW}, stop:1 {PRIMARY});
}}
QPushButton#Primary:hover {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {PRIMARY_GLOW}, stop:1 {PRIMARY_DARK});
}}
QPushButton#Primary:pressed {{
    background: {PRIMARY};
}}
QPushButton#Secondary {{
    color: {PRIMARY_DARK};
    border: 1px solid {PRIMARY_TINT};
    background: {SURFACE};
}}
QPushButton#Secondary:hover {{
    background: {PRIMARY_WASH};
}}
QPushButton#Danger {{
    color: {ON_PRIMARY};
    border: none;
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {BAD}, stop:1 {DANGER_STRONG});
}}
QPushButton#Danger:hover {{
    background: {DANGER_STRONG};
}}
QPushButton#DangerGhost {{
    color: {DANGER_STRONG};
    border: 1px solid {DANGER_TINT};
    background: transparent;
}}
QPushButton#DangerGhost:hover {{
    background: {DANGER_WASH};
}}
QPushButton:disabled,
QPushButton#Primary:disabled,
QPushButton#Secondary:disabled,
QPushButton#Danger:disabled,
QPushButton#DangerGhost:disabled {{
    background: {BORDER};
    color: {MUTED};
    border: none;
}}
QStatusBar {{
    background: {SURFACE};
    color: {MUTED_STRONG};
    border-top: 1px solid {BORDER};
    font-size: 12px;
    padding: 2px 14px;
}}

/* İlerleme çubuğu */
QProgressBar {{
    background: {BORDER};
    border: none;
    border-radius: 11px;
    min-height: 22px;
    max-height: 22px;
    text-align: center;
    color: {TEXT};
    font-size: 12px;
    font-weight: 600;
}}
QProgressBar::chunk {{
    border-radius: 11px;
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {PRIMARY_GLOW}, stop:1 {PRIMARY});
}}

/* Giriş alanları */
QComboBox, QSpinBox {{
    background: {SURFACE_ALT};
    border: 1px solid {BORDER};
    border-radius: 8px;
    padding: 6px 10px;
    min-height: 20px;
}}
QComboBox:hover, QSpinBox:hover {{
    border-color: {BORDER_STRONG};
}}
QComboBox:focus, QSpinBox:focus {{
    border-color: {PRIMARY};
}}
QComboBox::drop-down {{
    border: none;
    width: 26px;
}}
QComboBox::down-arrow {{
    image: url("{{chevron_down}}");
    width: 12px;
    height: 12px;
}}
QSpinBox {{
    padding-right: 26px;
}}
QSpinBox::up-button, QSpinBox::down-button {{
    subcontrol-origin: border;
    width: 24px;
    border: none;
    background: transparent;
}}
QSpinBox::up-button {{
    subcontrol-position: top right;
}}
QSpinBox::down-button {{
    subcontrol-position: bottom right;
}}
QSpinBox::up-button:hover, QSpinBox::down-button:hover {{
    background: {BORDER};
    border-radius: 6px;
}}
QSpinBox::up-arrow {{
    image: url("{{chevron_up}}");
    width: 10px;
    height: 10px;
}}
QSpinBox::down-arrow {{
    image: url("{{chevron_down}}");
    width: 10px;
    height: 10px;
}}
QComboBox QAbstractItemView {{
    background: {SURFACE};
    border: 1px solid {BORDER};
    selection-background-color: {PRIMARY_SOFT};
    selection-color: {TEXT};
    outline: 0;
}}
QCheckBox {{
    spacing: 8px;
    color: {MUTED_STRONG};
}}

/* Egzersiz listesi */
QListWidget {{
    background: {SURFACE};
    border: 1px solid {BORDER};
    border-radius: 16px;
    padding: 8px;
    outline: 0;
}}
QListWidget::item {{
    padding: 12px 14px;
    margin: 2px 0;
    border-radius: 10px;
    color: {TEXT};
}}
QListWidget::item:hover {{
    background: {SURFACE_ALT};
}}
QListWidget::item:selected {{
    background: {PRIMARY_SOFT};
    color: {TEXT};
}}
QScrollBar:vertical {{
    background: transparent;
    width: 10px;
    margin: 4px;
}}
QScrollBar::handle:vertical {{
    background: {BORDER_STRONG};
    border-radius: 3px;
    min-height: 30px;
}}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0;
}}
"""
