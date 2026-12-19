"""Uygulamaya özel çizilen arayüz bileşenleri."""

from __future__ import annotations

from typing import List, Optional, Sequence, Tuple

from PyQt6.QtCore import QRectF, QSize, Qt
from PyQt6.QtGui import QColor, QFont, QPainter, QPen
from PyQt6.QtWidgets import QHBoxLayout, QSizePolicy, QWidget

from src.ui.theme import active_palette, score_color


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
        clamped = None if score is None else max(0, min(100, int(score)))
        if clamped == self._score:
            return
        self._score = clamped
        self.update()

    def paintEvent(self, _event) -> None:
        pal = active_palette()
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        thickness = 11
        rect = QRectF(thickness / 2, thickness / 2,
                      self._diameter - thickness, self._diameter - thickness)

        track = QPen(QColor(pal.border), thickness)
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
        p.setPen(QColor(pal.text if self._score is not None else pal.muted))
        text_rect = QRectF(0, -8, self._diameter, self._diameter)
        p.drawText(text_rect, Qt.AlignmentFlag.AlignCenter, "—" if self._score is None else str(self._score))

        caption = QFont("Segoe UI", 9)
        caption.setWeight(QFont.Weight.DemiBold)
        p.setFont(caption)
        p.setPen(QColor(pal.muted))
        p.drawText(QRectF(0, 30, self._diameter, self._diameter), Qt.AlignmentFlag.AlignCenter, "/ 100")
        p.end()


class WeeklyTrendChart(QWidget):
    """
    Son günlerin ortalama duruş skorunu renk kodlu sütun grafiği olarak çizer.

    Her gün (etiket, skor) çiftiyle verilir; skoru None olan gün "kayıt yok"
    demektir ve soluk bir iz olarak gösterilir, grafikten düşmez.
    """

    # Skor renklerinin eşiklerine karşılık gelen kılavuz çizgileri
    GUIDE_SCORES: Tuple[int, ...] = (50, 75)

    def __init__(self, parent: Optional[QWidget] = None, height: int = 170) -> None:
        super().__init__(parent)
        self._days: List[Tuple[str, Optional[float]]] = []
        self.setMinimumHeight(height)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    @property
    def days(self) -> List[Tuple[str, Optional[float]]]:
        return list(self._days)

    def set_days(self, days: Sequence[Tuple[str, Optional[float]]]) -> None:
        """Gün listesini (eskiden yeniye) alır; skorlar 0–100 aralığına kırpılır."""
        self._days = [
            (str(label), None if score is None else max(0.0, min(100.0, float(score))))
            for label, score in days
        ]
        self.update()

    def paintEvent(self, _event) -> None:
        pal = active_palette()
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        pad_left, pad_right, pad_top, pad_bottom = 34, 8, 14, 26
        plot = QRectF(
            pad_left,
            pad_top,
            max(1.0, self.width() - pad_left - pad_right),
            max(1.0, self.height() - pad_top - pad_bottom),
        )

        label_font = QFont("Segoe UI", 8)
        p.setFont(label_font)

        # Kılavuz çizgileri ve sol eksen etiketleri
        guide_pen = QPen(QColor(pal.border), 1, Qt.PenStyle.DashLine)
        for score in self.GUIDE_SCORES:
            y = plot.bottom() - plot.height() * score / 100.0
            p.setPen(guide_pen)
            p.drawLine(int(plot.left()), int(y), int(plot.right()), int(y))
            p.setPen(QColor(pal.muted))
            p.drawText(
                QRectF(0, y - 8, pad_left - 6, 16),
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                str(score),
            )

        if not self._days:
            p.end()
            return

        slot = plot.width() / len(self._days)
        bar_width = min(30.0, slot * 0.55)

        for index, (label, score) in enumerate(self._days):
            center = plot.left() + slot * (index + 0.5)
            left = center - bar_width / 2

            if score is None:
                # Kaydı olmayan gün: zemine oturan soluk bir iz
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(pal.border))
                p.drawRoundedRect(QRectF(left, plot.bottom() - 3, bar_width, 3), 1.5, 1.5)
            else:
                height = max(3.0, plot.height() * score / 100.0)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(score_color(score)))
                p.drawRoundedRect(
                    QRectF(left, plot.bottom() - height, bar_width, height), 4.0, 4.0
                )
                # Sütunun üstüne skor
                value_font = QFont("Segoe UI", 8)
                value_font.setWeight(QFont.Weight.DemiBold)
                p.setFont(value_font)
                p.setPen(QColor(pal.text))
                p.drawText(
                    QRectF(center - slot / 2, plot.bottom() - height - 17, slot, 15),
                    Qt.AlignmentFlag.AlignCenter,
                    str(int(round(score))),
                )
                p.setFont(label_font)

            # Gün etiketi
            p.setPen(QColor(pal.muted))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawText(
                QRectF(center - slot / 2, plot.bottom() + 6, slot, 16),
                Qt.AlignmentFlag.AlignCenter,
                label,
            )

        # Taban çizgisi
        p.setPen(QPen(QColor(pal.border), 1))
        p.drawLine(
            int(plot.left()), int(plot.bottom()), int(plot.right()), int(plot.bottom())
        )
        p.end()


class EmptyState(QWidget):
    """
    Veri yokken gösterilen yönlendirici blok: simge, başlık, açıklama ve eylem.

    Düz bir paragraf yerine kullanıcıya ne yapacağını söyleyen bir düğme sunar.
    """

    def __init__(
        self,
        glyph: str,
        title: str,
        body: str,
        action_text: Optional[str] = None,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        from PyQt6.QtWidgets import QLabel, QPushButton, QVBoxLayout

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 36, 24, 36)
        layout.setSpacing(10)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        glyph_label = QLabel(glyph)
        glyph_label.setObjectName("EmptyGlyph")
        glyph_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(glyph_label)

        title_label = QLabel(title)
        title_label.setObjectName("Status")
        title_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(title_label)

        body_label = QLabel(body)
        body_label.setObjectName("Hint")
        body_label.setWordWrap(True)
        body_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(body_label)

        self.action_btn: Optional[QPushButton] = None
        if action_text:
            self.action_btn = QPushButton(action_text)
            self.action_btn.setObjectName("Primary")
            self.action_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            row = QHBoxLayout()
            row.addStretch()
            row.addWidget(self.action_btn)
            row.addStretch()
            layout.addLayout(row)
