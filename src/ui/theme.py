"""Uygulamanın renk paleti, ortak stil sayfası ve görsel yardımcıları."""

from __future__ import annotations

from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import QGraphicsDropShadowEffect, QWidget

from src.config import resource_path

# Renk paleti (tek yerden yönetilir)
BG = "#F1F5F9"
SURFACE = "#FFFFFF"
BORDER = "#E2E8F0"
TEXT = "#0F172A"
MUTED = "#64748B"
PRIMARY = "#0D9488"
PRIMARY_DARK = "#0F766E"
PRIMARY_SOFT = "#CCFBF1"
GOOD = "#0D9488"
WARN = "#F59E0B"
BAD = "#EF4444"


def score_color(score: float) -> str:
    """Skor rengi: 75+ iyi, 50–74 dikkat, altı kötü (canlı ekran ve raporda aynı)."""
    return GOOD if score >= 75 else (WARN if score >= 50 else BAD)


def add_shadow(widget: QWidget, blur: int = 30, offset_y: int = 6, alpha: int = 22) -> None:
    """Kartlara yumuşak gölge verir."""
    effect = QGraphicsDropShadowEffect(widget)
    effect.setBlurRadius(blur)
    effect.setOffset(0, offset_y)
    effect.setColor(QColor(15, 23, 42, alpha))
    widget.setGraphicsEffect(effect)


def app_stylesheet() -> str:
    """Ok simgelerinin yolları yerleştirilmiş stil sayfası (.exe içinde de çalışır)."""
    icons = {
        name: resource_path(f"assets/icons/{name}.svg").as_posix()
        for name in ("chevron_down", "chevron_up")
    }
    return APP_STYLESHEET.replace("{chevron_down}", icons["chevron_down"]).replace(
        "{chevron_up}", icons["chevron_up"]
    )


APP_STYLESHEET = f"""
* {{
    font-family: "Segoe UI", "Inter", "DejaVu Sans", sans-serif;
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
    background: {TEXT}; color: white; border: none; padding: 6px 8px; border-radius: 6px;
}}

/* Sekmeler */
QTabWidget::pane {{
    border: none;
    background: {BG};
}}
QTabBar {{
    background: transparent;
}}
QTabBar::tab {{
    background: transparent;
    color: {MUTED};
    padding: 12px 18px 10px 18px;
    margin-right: 4px;
    border: none;
    border-bottom: 3px solid transparent;
    font-size: 13px;
    font-weight: 600;
}}
QTabBar::tab:selected {{
    color: {PRIMARY_DARK};
    border-bottom: 3px solid {PRIMARY};
}}
QTabBar::tab:hover:!selected {{
    color: {TEXT};
}}
QWidget#TabCorner {{
    background: transparent;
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
    color: #475569;
    font-size: 12px;
}}
QLabel#Video {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #0F172A, stop:1 #1E293B);
    color: #94A3B8;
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
    border: 1px solid #CBD5E1;
    border-radius: 10px;
    padding: 10px 18px;
    font-weight: 600;
}}
QPushButton:hover {{
    background: #F8FAFC;
}}
QPushButton:pressed {{
    background: {BORDER};
}}
QPushButton#Primary {{
    color: white;
    border: none;
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #14B8A6, stop:1 {PRIMARY});
}}
QPushButton#Primary:hover {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #2DD4BF, stop:1 #0FA596);
}}
QPushButton#Primary:pressed {{
    background: {PRIMARY_DARK};
}}
QPushButton#Secondary {{
    color: {PRIMARY_DARK};
    border: 1px solid #99F6E4;
    background: {SURFACE};
}}
QPushButton#Secondary:hover {{
    background: #F0FDFA;
}}
QPushButton#Danger {{
    color: white;
    border: none;
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #F87171, stop:1 {BAD});
}}
QPushButton#Danger:hover {{
    background: #DC2626;
}}
QPushButton#DangerGhost {{
    color: #DC2626;
    border: 1px solid #FECACA;
    background: transparent;
}}
QPushButton#DangerGhost:hover {{
    background: #FEF2F2;
}}
QPushButton:disabled {{
    background: {BORDER};
    color: #94A3B8;
    border: none;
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
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #5EEAD4, stop:1 #14B8A6);
}}

/* Giriş alanları */
QComboBox, QSpinBox {{
    background: #F8FAFC;
    border: 1px solid {BORDER};
    border-radius: 8px;
    padding: 6px 10px;
    min-height: 20px;
}}
QComboBox:hover, QSpinBox:hover {{
    border-color: #CBD5E1;
}}
QComboBox:focus, QSpinBox:focus {{
    border-color: #14B8A6;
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
    color: #334155;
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
    background: #F8FAFC;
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
    background: #CBD5E1;
    border-radius: 3px;
    min-height: 30px;
}}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0;
}}
"""
