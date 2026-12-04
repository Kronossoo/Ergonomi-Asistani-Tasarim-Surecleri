"""KVKK (6698 sayılı Kanun) bilgilendirme ve açık rıza penceresi (FR-01)."""

from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QCheckBox,
    QDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
)


class KvkkConsentDialog(QDialog):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("KVKK Bilgilendirme ve Açık Rıza — Postür Ergonomisi Asistanı")
        self.setMinimumWidth(540)
        self.setModal(True)

        layout = QVBoxLayout(self)
        layout.setSpacing(14)
        layout.setContentsMargins(24, 22, 24, 22)

        title = QLabel("Kamera Kullanımı ve Kişisel Veri Gizliliği (6698 Sayılı KVKK)")
        title.setStyleSheet("font-size: 16px; font-weight: bold; color: #14213D;")
        layout.addWidget(title)

        body = QLabel(
            "<p>Bu uygulama duruş analizi yapmak için bilgisayarınızın ön kamerasını kullanır:</p>"
            "<ul>"
            "<li><b>%100 Yerel İşleme:</b> Kamera kareleri yalnızca bilgisayarınızın belleğinde (RAM) işlenir; "
            "hiçbir sunucuya veya üçüncü tarafa gönderilmez.</li>"
            "<li><b>Ham Görüntü Kaydedilmez:</b> Yerel SQLite veri tabanında yalnızca zaman damgalı duruş skorları, "
            "ihlal türleri ve kalibrasyon sayısal değerleri tutulur.</li>"
            "<li><b>Tam Kontrol:</b> İzlemeyi tek tıkla durdurabilir (kamera donanımı anında kapanır), "
            "önizlemeyi gizleyebilir ve tüm yerel verilerinizi istediğiniz an silebilirsiniz.</li>"
            "<li><b>Tıbbi Uyarı:</b> Bu yazılım tıbbi teşhis aracı değildir; ergonomik farkındalık asistanıdır.</li>"
            "</ul>"
        )
        body.setWordWrap(True)
        body.setStyleSheet("font-size: 13px; color: #4A5568; line-height: 1.45;")
        layout.addWidget(body)

        self.checkbox = QCheckBox(
            "Bilgilendirmeyi okudum; kameranın yalnızca cihazımda yerel olarak işlenmesine açık rıza veriyorum."
        )
        self.checkbox.setStyleSheet("font-size: 13px; font-weight: bold; color: #0D7C70;")
        layout.addWidget(self.checkbox)

        btn_row = QHBoxLayout()
        btn_row.addStretch()

        self.reject_btn = QPushButton("Reddet ve Çık")
        self.reject_btn.clicked.connect(self.reject)

        self.accept_btn = QPushButton("Onayla ve Devam Et")
        self.accept_btn.setEnabled(False)
        self.accept_btn.setStyleSheet(
            "QPushButton { background-color: #0D7C70; color: white; font-weight: bold; "
            "padding: 8px 18px; border-radius: 6px; }"
            "QPushButton:disabled { background-color: #A0AEC0; }"
        )
        self.accept_btn.clicked.connect(self.accept)

        self.checkbox.toggled.connect(self.accept_btn.setEnabled)

        btn_row.addWidget(self.reject_btn)
        btn_row.addWidget(self.accept_btn)
        layout.addLayout(btn_row)
