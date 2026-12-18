"""Uygulamaya özel çizilen arayüz bileşenleri."""

from __future__ import annotations

from typing import Optional

from PyQt6.QtCore import QRectF, QSize, Qt
from PyQt6.QtGui import QColor, QFont, QPainter, QPen
from PyQt6.QtWidgets import QWidget

from src.ui.theme import BORDER, MUTED, TEXT, score_color


class ScoreRing(QWidget):
    """Duruş skorunu (0–100) renkli bir halka ve ortasında büyük rakamla gösterir."""

    def __init__(self, parent: Optional[QWidget] = None, diameter: int = 132) -> None:
        super().__init__(parent)
        self._score: Optional[int] = None
        self._diameter = diameter
        self.setFixedSize(QSize(diameter, diameter))

    @property
    def score(self) -> Optional[int]:
        return self._score

    def set_score(self, score: Optional[int]) -> None:
        self._score = None if score is None else max(0, min(100, int(score)))
        self.update()

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        thickness = 11
        rect = QRectF(thickness / 2, thickness / 2,
                      self._diameter - thickness, self._diameter - thickness)

        track = QPen(QColor(BORDER), thickness)
        track.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(track)
        p.drawArc(rect, 0, 360 * 16)

        if self._score is not None and self._score > 0:
            arc = QPen(QColor(score_color(self._score)), thickness)
            arc.setCapStyle(Qt.PenCapStyle.RoundCap)
            p.setPen(arc)
            # 12 yönünden başlayıp saat yönünde ilerler
            p.drawArc(rect, 90 * 16, -int(360 * 16 * self._score / 100))

        number = QFont("Segoe UI", 30)
        number.setWeight(QFont.Weight.Bold)
        p.setFont(number)
        p.setPen(QColor(TEXT if self._score is not None else MUTED))
        text_rect = QRectF(0, -8, self._diameter, self._diameter)
        p.drawText(text_rect, Qt.AlignmentFlag.AlignCenter, "—" if self._score is None else str(self._score))

        caption = QFont("Segoe UI", 9)
        caption.setWeight(QFont.Weight.DemiBold)
        p.setFont(caption)
        p.setPen(QColor(MUTED))
        p.drawText(QRectF(0, 30, self._diameter, self._diameter), Qt.AlignmentFlag.AlignCenter, "/ 100")
        p.end()
