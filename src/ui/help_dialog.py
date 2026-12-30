"""
Yardım, Hızlı Başlangıç ve Klavye Kısayolları penceresi (F1).

Aktif açık/koyu tema paletini (active_palette / app_stylesheet) doğrudan kullanır.
"""

from __future__ import annotations

from typing import Optional, Tuple

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from src import __version__
from src.ui.theme import active_palette, app_stylesheet

SHORTCUT_ROWS: Tuple[Tuple[str, str], ...] = (
    ("F1", "Yardım ve klavye kısayolları penceresini açar"),
    ("Ctrl+1 / Ctrl+2 / Ctrl+3", "Canlı İzleme, Egzersiz Rehberi ve Günlük Rapor sayfaları arasında geçer"),
    ("Ctrl+M", "Kamera izlemeyi başlatır veya durdurur"),
    ("Ctrl+K", "İzleme açıkken Dik Duruş Kalibrasyonunu başlatır"),
    ("Ctrl+R", "Günlük ve haftalık duruş raporunu yeniler"),
    ("Ctrl+E", "Duruş kayıtlarını Excel uyumlu CSV dosyası olarak dışa aktarır"),
)


def _section_card(title: str) -> Tuple[QFrame, QVBoxLayout]:
    card = QFrame()
    card.setObjectName("Card")
    layout = QVBoxLayout(card)
    layout.setContentsMargins(18, 14, 18, 16)
    layout.setSpacing(8)
    heading = QLabel(title.upper())
    heading.setObjectName("CardTitle")
    layout.addWidget(heading)
    return card, layout


class HelpDialog(QDialog):
    """F1 veya kenar çubuğundaki Yardım düğmesiyle açılan tema uyumlu rehber diyaloğu."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Yardım ve Klavye Kısayolları — Postür Ergonomisi Asistanı")
        self.setMinimumSize(620, 560)
        self.resize(660, 620)
        self.setModal(True)
        self.setStyleSheet(app_stylesheet())

        pal = active_palette()

        outer = QVBoxLayout(self)
        outer.setContentsMargins(20, 18, 20, 18)
        outer.setSpacing(14)

        header = QLabel("Kullanım Kılavuzu ve Kısayollar")
        header.setObjectName("PageTitle")
        outer.addWidget(header)

        subtitle = QLabel(
            f"Yapay Zekâ Destekli Postür Ergonomisi Asistanı · Sürüm {__version__}"
        )
        subtitle.setObjectName("PageSubtitle")
        outer.addWidget(subtitle)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        content = QWidget()
        content.setObjectName("Page")
        body = QVBoxLayout(content)
        body.setContentsMargins(2, 2, 6, 2)
        body.setSpacing(14)

        # 1. Hızlı Başlangıç ve 3 Duruş Göstergesi
        qs_card, qs_l = _section_card("Hızlı Başlangıç ve 3 Duruş Göstergesi")
        qs_text = QLabel(
            "<ol>"
            "<li><b>Kamerayı Başlatın:</b> Sağ üstteki <i>Kamerayı Başlat</i> düğmesine "
            "(veya <b>Ctrl+M</b>) basın.</li>"
            "<li><b>Kişisel Kalibrasyon:</b> Sandalyenizde dik ve doğal biçimde otururken "
            "<i>Dik Duruş Kalibrasyonu Yap</i> (<b>Ctrl+K</b>) düğmesine basın (~2–3 sn).</li>"
            "<li><b>3 Ergonomik Gösterge:</b>"
            "<ul>"
            "<li><b>Burun–Omuz Düşüşü:</b> Başın öne düşmesi ve kamburlaşma oranı.</li>"
            "<li><b>Omuz Genişliği Oranı:</b> Ekrana aşırı yaklaşma göstergesi.</li>"
            "<li><b>Omuz Eğim Açısı:</b> Sağ veya sol tarafa kaykılma açısı (°).</li>"
            "</ul></li>"
            "</ol>"
        )
        qs_text.setWordWrap(True)
        qs_text.setTextFormat(Qt.TextFormat.RichText)
        qs_l.addWidget(qs_text)
        body.addWidget(qs_card)

        # 2. Klavye Kısayolları Tablosu
        sc_card, sc_l = _section_card("Klavye Kısayolları")
        grid = QGridLayout()
        grid.setHorizontalSpacing(16)
        grid.setVerticalSpacing(8)
        key_style = (
            f"background: {pal.primary_soft}; color: {pal.primary_dark}; "
            "border-radius: 7px; padding: 3px 10px; font-weight: 700; font-size: 12px;"
        )
        for row_idx, (keys, desc) in enumerate(SHORTCUT_ROWS):
            key_lbl = QLabel(keys)
            key_lbl.setStyleSheet(key_style)
            key_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            desc_lbl = QLabel(desc)
            desc_lbl.setWordWrap(True)
            grid.addWidget(key_lbl, row_idx, 0, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
            grid.addWidget(desc_lbl, row_idx, 1)
        grid.setColumnStretch(1, 1)
        sc_l.addLayout(grid)
        body.addWidget(sc_card)

        # 3. KVKK, Gizlilik ve Proje Bilgisi
        kvkk_card, kvkk_l = _section_card("KVKK, %100 Yerel İşleme ve Proje Bilgisi")
        kvkk_text = QLabel(
            "<p>• <b>%100 Çevrimdışı &amp; Yerel:</b> Kamera kareleri yalnızca cihaz belleğinde (RAM) "
            "anlık işlenir; hiçbir sunucuya aktarılmaz ve diske görüntü kaydedilmez.</p>"
            "<p>• <b>Tam Kullanıcı Denetimi:</b> <i>Gizli Önizleme</i> ile yalnızca iskelet çizimini "
            "görebilir, tek tıkla kamerayı donanımdan ayırabilir ve <i>Günlük Rapor &amp; Gizlilik</i> "
            "sayfasından tüm verilerinizi + olay günlüklerini kalıcı olarak silebilirsiniz.</p>"
            "<p>• <b>Geliştirici Ekip:</b> ESOGÜ Bilgisayar Mühendisliği Bölümü — Tasarım Süreçleri "
            "(Görkem GÖKSEL, Oğuzhan KIR, Arda Erdoğan DURAN, Kaan Deniz YÜRÜK, Uğurcan KAYA · "
            "Danışman: Dr. Yıldıray ANAGÜN).</p>"
        )
        kvkk_text.setWordWrap(True)
        kvkk_text.setTextFormat(Qt.TextFormat.RichText)
        kvkk_l.addWidget(kvkk_text)
        body.addWidget(kvkk_card)
        body.addStretch()

        scroll.setWidget(content)
        outer.addWidget(scroll, 1)

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        self.close_btn = QPushButton("Tamam")
        self.close_btn.setObjectName("Primary")
        self.close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.close_btn.clicked.connect(self.accept)
        btn_row.addWidget(self.close_btn)
        outer.addLayout(btn_row)
