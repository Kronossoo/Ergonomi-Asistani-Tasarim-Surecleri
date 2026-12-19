"""
Egzersiz rehberi (FR-05): bölgeye göre kart ızgarası ve geri sayımlı tamamlama.

Katalogdaki `duration_sec` alanı önceden yalnızca metin olarak gösteriliyordu;
burada gerçek bir geri sayıma bağlanır. Egzersiz süresi dolduğunda kart
`completed` sinyalini yayar ve kayıt günlük rapora işlenir.
"""

from __future__ import annotations

from typing import Dict, List, Optional

from PyQt6.QtCore import Qt, QTimer, QUrl, pyqtSignal
from PyQt6.QtGui import QDesktopServices
from PyQt6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from src.exercises import EXERCISE_CATALOG, Exercise

REGION_LABELS: Dict[str, str] = {
    "boyun": "Boyun",
    "omuz": "Omuz",
    "bel": "Bel",
    "genel": "Genel",
}

# Süzgeç düğmeleri: (etiket, bölge kodu); None = tümü
FILTERS = (("Tümü", None), ("Boyun", "boyun"), ("Omuz", "omuz"), ("Bel", "bel"), ("Genel", "genel"))


class ExerciseCard(QFrame):
    """Tek bir egzersizin kartı: başlık, bölge rozeti, süre ve geri sayım."""

    completed = pyqtSignal(str)  # Egzersiz kodu

    def __init__(self, exercise: Exercise, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.exercise = exercise
        self._remaining = exercise.duration_sec
        self.setObjectName("Card")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(10)

        title = QLabel(exercise.title)
        title.setObjectName("Status")  # Kart başlığı ile aynı ağırlık
        title.setWordWrap(True)
        layout.addWidget(title)

        meta = QHBoxLayout()
        meta.setSpacing(8)
        badge = QLabel(REGION_LABELS.get(exercise.region, exercise.region.capitalize()))
        badge.setObjectName("Badge")
        meta.addWidget(badge)
        duration = QLabel(f"{exercise.duration_sec} sn")
        duration.setObjectName("MetricName")
        meta.addWidget(duration)
        meta.addStretch()
        layout.addLayout(meta)

        description = QLabel(exercise.description)
        description.setObjectName("Hint")
        description.setWordWrap(True)
        layout.addWidget(description, 1)

        self.progress = QProgressBar()
        self.progress.setRange(0, exercise.duration_sec)
        self.progress.setValue(0)
        self.progress.setFormat("")
        self.progress.setVisible(False)
        layout.addWidget(self.progress)

        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        self.action_btn = QPushButton("Başlat")
        self.action_btn.setObjectName("Secondary")
        self.action_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.action_btn.clicked.connect(self.toggle)
        buttons.addWidget(self.action_btn, 1)

        self.video_btn = QPushButton("▸ Video")
        self.video_btn.setObjectName("Secondary")
        self.video_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.video_btn.setToolTip(
            "Anlatım videosunu tarayıcınızda YouTube'da açar.\n"
            "Video uygulamanın içinde oynatılmaz; bu adımda uygulamadan çıkarsınız."
        )
        self.video_btn.clicked.connect(self.open_video)
        buttons.addWidget(self.video_btn)
        layout.addLayout(buttons)

        self._timer = QTimer(self)
        self._timer.setInterval(1000)
        self._timer.timeout.connect(self._tick)

    def open_video(self) -> bool:
        """
        Anlatım videosunu kullanıcının varsayılan tarayıcısında açar.

        Uygulamanın içine gömülü bir oynatıcı konmaz: bu hem ağır bir bağımlılık
        getirirdi hem de "çevrimdışı ve yerel" güvencesini bozardı.
        """
        return QDesktopServices.openUrl(QUrl(self.exercise.video_url))

    @property
    def is_running(self) -> bool:
        return self._timer.isActive()

    @property
    def remaining(self) -> int:
        return self._remaining

    def toggle(self) -> None:
        self.stop() if self.is_running else self.start()

    def start(self) -> None:
        self._remaining = self.exercise.duration_sec
        self.progress.setValue(0)
        self.progress.setVisible(True)
        self._timer.start()
        self._refresh_button()

    def stop(self) -> None:
        """Geri sayımı yarıda keser; egzersiz tamamlanmış sayılmaz."""
        self._timer.stop()
        self._remaining = self.exercise.duration_sec
        self.progress.setValue(0)
        self.progress.setVisible(False)
        self.action_btn.setObjectName("Secondary")
        self.action_btn.setText("Başlat")
        self._repolish()

    def _tick(self) -> None:
        self._remaining = max(0, self._remaining - 1)
        self.progress.setValue(self.exercise.duration_sec - self._remaining)
        if self._remaining <= 0:
            self._finish()
        else:
            self._refresh_button()

    def _finish(self) -> None:
        self._timer.stop()
        self.progress.setValue(self.exercise.duration_sec)
        self.action_btn.setObjectName("Primary")
        self.action_btn.setText("Tamamlandı ✓")
        self._repolish()
        self.completed.emit(self.exercise.code)

    def _refresh_button(self) -> None:
        self.action_btn.setText(f"Durdur · {self._remaining} sn")
        self.action_btn.setObjectName("Secondary")
        self._repolish()

    def _repolish(self) -> None:
        """objectName değişince Qt'nin stili yeniden uygulaması için gerekir."""
        self.action_btn.style().unpolish(self.action_btn)
        self.action_btn.style().polish(self.action_btn)


class ExercisePanel(QWidget):
    """Kart ızgarası ve bölge süzgeci; tamamlanan egzersizi dışarı bildirir."""

    exercise_completed = pyqtSignal(str)

    COLUMNS = 2

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._active_region: Optional[str] = None
        self.cards: List[ExerciseCard] = []

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(14)

        # Bölge süzgeci
        filter_row = QHBoxLayout()
        filter_row.setSpacing(8)
        self._filter_buttons: Dict[Optional[str], QPushButton] = {}
        for label, region in FILTERS:
            btn = QPushButton(label)
            btn.setCheckable(True)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _checked, r=region: self.focus_region(r))
            filter_row.addWidget(btn)
            self._filter_buttons[region] = btn
        filter_row.addStretch()
        layout.addLayout(filter_row)

        # Kaydırılabilir kart ızgarası
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        holder = QWidget()
        holder.setObjectName("Page")
        self._grid = QGridLayout(holder)
        self._grid.setContentsMargins(0, 0, 8, 0)
        self._grid.setHorizontalSpacing(14)
        self._grid.setVerticalSpacing(14)

        for exercise in EXERCISE_CATALOG:
            card = ExerciseCard(exercise)
            card.completed.connect(self.exercise_completed)
            self.cards.append(card)

        for column in range(self.COLUMNS):
            self._grid.setColumnStretch(column, 1)
        self._relayout()
        scroll.setWidget(holder)
        layout.addWidget(scroll, 1)

        self.focus_region(None)

    @property
    def active_region(self) -> Optional[str]:
        return self._active_region

    def visible_cards(self) -> List[ExerciseCard]:
        return [c for c in self.cards if c.isVisibleTo(self)]

    def focus_region(self, region: Optional[str]) -> None:
        """Yalnızca verilen bölgenin kartlarını gösterir; None ise tümünü."""
        self._active_region = region
        for key, btn in self._filter_buttons.items():
            btn.setChecked(key == region)
            btn.setObjectName("Primary" if key == region else "Secondary")
            btn.style().unpolish(btn)
            btn.style().polish(btn)
        for card in self.cards:
            keep = region is None or card.exercise.region == region
            if not keep and card.is_running:
                card.stop()  # Gizlenen kartın sayacı arka planda işlemesin
            card.setVisible(keep)
        self._relayout()

    def _relayout(self) -> None:
        """Görünür kartları ızgaraya yeniden yerleştirir (boşluk kalmasın)."""
        for card in self.cards:
            if self._grid.indexOf(card) != -1:
                self._grid.removeWidget(card)
        position = 0
        for card in self.cards:
            if self._active_region is not None and card.exercise.region != self._active_region:
                continue
            self._grid.addWidget(card, position // self.COLUMNS, position % self.COLUMNS)
            position += 1
