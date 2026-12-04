"""PyQt6 arayüzü: rıza, kalibrasyon, ana pencere, sistem tepsisi, ayarlar ve rapor.

Analiz raporundaki işlemlerle eşleşme:
- İşlem 1 → ``RizaDiyalogu``
- İşlem 2 → ``KalibrasyonDiyalogu``
- İşlem 5–6 → ``AnaPencere._durum_geldi`` (uyarı + egzersiz önerisi)
- İşlem 7 → ``RaporDiyalogu``
- İşlem 8 → ``AyarlarDiyalogu``
"""

from __future__ import annotations

import sys
from typing import Optional

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QAction, QColor, QIcon, QImage, QPainter, QPixmap
from PyQt6.QtWidgets import (
    QApplication, QCheckBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout, QGroupBox,
    QHBoxLayout, QLabel, QLineEdit, QMainWindow, QMenu, QMessageBox, QProgressBar, QPushButton,
    QSizePolicy, QSpinBox, QSystemTrayIcon, QTextBrowser, QVBoxLayout, QWidget,
)

from .. import APP_NAME, __version__
from ..calibration import Kalibrator
from ..config import VARSAYILAN, veritabani_yolu
from ..database import Veritabani
from ..engine import IzlemeMotoru, KareDurumu
from ..exercises import egzersiz_sec
from ..metrics import Gostergeler
from ..monitor import KameraIsParcacigi
from ..notifier import Bildirici
from ..report import csv_olarak_kaydet, gunluk_rapor

YESIL, SARI, KIRMIZI, GRI = "#2e9e5b", "#e0a800", "#d64541", "#8a8f98"

AYDINLATMA_METNI = """
<h3>Kamera kullanımı ve kişisel verilerin korunması</h3>
<p>Bu uygulama oturuşunuzu analiz etmek için bilgisayarınızın kamerasını kullanır.</p>
<ul>
<li>Kamera görüntüsü <b>yalnızca bilgisayarınızın belleğinde</b> işlenir. Hiçbir kare diske
kaydedilmez ve internete gönderilmez.</li>
<li>Saklanan tek bilgi; kalibrasyon referans değerleri, dakikalık duruş skorları, uyarı
kayıtları ve egzersiz geçmişidir. Bunlar yalnızca bu bilgisayardaki yerel veritabanında tutulur.</li>
<li>İzlemeyi istediğiniz an tek tıkla duraklatabilir, <b>Ayarlar → Tüm verilerimi sil</b>
ile bütün kayıtlarınızı silebilirsiniz.</li>
<li>Uygulama tıbbi bir cihaz değildir; önerilen egzersizler genel bilgilendirme amaçlıdır.</li>
</ul>
<p>Kabul etmezseniz kamera hiç açılmaz; uygulama yalnızca düzenli mola hatırlatıcısı olarak çalışır.</p>
"""


def durum_simgesi(renk: str) -> QIcon:
    pm = QPixmap(64, 64)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setBrush(QColor(renk))
    p.setPen(Qt.PenStyle.NoPen)
    p.drawEllipse(4, 4, 56, 56)
    p.setBrush(QColor("white"))
    p.drawEllipse(25, 12, 14, 14)          # baş
    p.drawRoundedRect(22, 29, 20, 24, 6, 6)  # gövde
    p.end()
    return QIcon(pm)


# ---------------------------------------------------------------- İşlem 1
class RizaDiyalogu(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"{APP_NAME} — Aydınlatma ve Rıza")
        self.resize(560, 460)
        metin = QTextBrowser()
        metin.setHtml(AYDINLATMA_METNI)
        self.ad = QLineEdit()
        self.ad.setPlaceholderText("Adınız (isteğe bağlı)")
        self.onay = QCheckBox("Metni okudum, kameranın bu amaçla kullanılmasını kabul ediyorum.")
        kabul = QPushButton("Kabul et ve devam et")
        kabul.setEnabled(False)
        red = QPushButton("Kabul etmiyorum")
        self.onay.toggled.connect(kabul.setEnabled)
        kabul.clicked.connect(self.accept)
        red.clicked.connect(self.reject)
        dugmeler = QHBoxLayout()
        dugmeler.addWidget(red)
        dugmeler.addStretch()
        dugmeler.addWidget(kabul)
        lay = QVBoxLayout(self)
        lay.addWidget(metin)
        lay.addWidget(self.ad)
        lay.addWidget(self.onay)
        lay.addLayout(dugmeler)


# ---------------------------------------------------------------- İşlem 2
class KalibrasyonDiyalogu(QDialog):
    def __init__(self, db: Veritabani, parent=None):
        super().__init__(parent)
        self.db = db
        self.referans: Optional[Gostergeler] = None
        self._is: Optional[KameraIsParcacigi] = None
        self.setWindowTitle("Kalibrasyon")
        self.resize(680, 560)
        self.bilgi = QLabel(
            f"Sırtınız dik, omuzlarınız gevşek ve ekrana yaklaşık bir kol boyu uzaklıkta oturun. "
            f"Yüzünüz ve iki omzunuz görüntüde olmalı. Başlat'a bastıktan sonra "
            f"{VARSAYILAN.kalibrasyon_suresi_sn} saniye bu duruşta kalın.")
        self.bilgi.setWordWrap(True)
        self.onizleme = QLabel("Kamera önizlemesi")
        self.onizleme.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.onizleme.setMinimumSize(640, 360)
        self.onizleme.setStyleSheet("background:#111;color:#bbb;border-radius:6px")
        self.cubuk = QProgressBar()
        self.cubuk.setRange(0, 100)
        self.baslat = QPushButton("Başlat")
        self.baslat.clicked.connect(self._baslat)
        iptal = QPushButton("İptal")
        iptal.clicked.connect(self.reject)
        alt = QHBoxLayout()
        alt.addWidget(self.cubuk, 1)
        alt.addWidget(self.baslat)
        alt.addWidget(iptal)
        lay = QVBoxLayout(self)
        lay.addWidget(self.bilgi)
        lay.addWidget(self.onizleme, 1)
        lay.addLayout(alt)

    def _baslat(self) -> None:
        self.baslat.setEnabled(False)
        self.cubuk.setValue(0)
        self._is = KameraIsParcacigi(kalibrator=Kalibrator(), onizleme_acik=True, parent=self)
        self._is.onizleme.connect(self._kare)
        self._is.kalibrasyon_ilerleme.connect(lambda x: self.cubuk.setValue(int(x * 100)))
        self._is.kalibrasyon_bitti.connect(self._bitti)
        self._is.hata.connect(self._hata)
        self._is.start()

    def _kare(self, img: QImage) -> None:
        self.onizleme.setPixmap(QPixmap.fromImage(img).scaled(
            self.onizleme.size(), Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation))

    def _bitti(self, ref: Gostergeler) -> None:
        self.referans = ref
        self.db.referans_kaydet(ref)
        self._durdur()
        QMessageBox.information(self, "Kalibrasyon", "Kalibrasyon tamamlandı. İzleme başlıyor.")
        self.accept()

    def _hata(self, mesaj: str) -> None:
        self._durdur()
        QMessageBox.warning(self, "Kalibrasyon", mesaj)
        self.baslat.setEnabled(True)
        self.baslat.setText("Tekrar dene")

    def _durdur(self) -> None:
        if self._is is not None:
            self._is.durdur()
            self._is = None

    def reject(self) -> None:
        self._durdur()
        super().reject()


# ---------------------------------------------------------------- İşlem 7
class RaporDiyalogu(QDialog):
    def __init__(self, db: Veritabani, parent=None):
        super().__init__(parent)
        self.db = db
        self.setWindowTitle("Günlük Rapor")
        self.resize(420, 380)
        rapor = gunluk_rapor(db)
        satirlar = rapor.ozet_satirlari()
        if rapor.saatlik_ortalama:
            satirlar += ["", "Saatlik ortalama skor:"]
            satirlar += [f"  {saat:02d}:00  {'█' * round(skor / 10)} {skor:.0f}"
                         for saat, skor in rapor.saatlik_ortalama.items()]
        metin = QTextBrowser()
        metin.setPlainText(f"{rapor.gun.strftime('%d.%m.%Y')}\n\n" + "\n".join(satirlar))
        disa = QPushButton("CSV olarak dışa aktar…")
        disa.clicked.connect(self._disa_aktar)
        kapat = QPushButton("Kapat")
        kapat.clicked.connect(self.accept)
        alt = QHBoxLayout()
        alt.addWidget(disa)
        alt.addStretch()
        alt.addWidget(kapat)
        lay = QVBoxLayout(self)
        lay.addWidget(metin)
        lay.addLayout(alt)

    def _disa_aktar(self) -> None:
        yol, _ = QFileDialog.getSaveFileName(self, "Raporu kaydet", "durus_raporu.csv", "CSV (*.csv)")
        if yol:
            csv_olarak_kaydet(self.db, yol)


# ---------------------------------------------------------------- İşlem 8
class AyarlarDiyalogu(QDialog):
    def __init__(self, db: Veritabani, parent=None):
        super().__init__(parent)
        self.db = db
        self.veriler_silindi = False
        self.setWindowTitle("Ayarlar")
        p = db.profil()
        self.gecikme = QSpinBox()
        self.gecikme.setRange(5, 300)
        self.gecikme.setSuffix(" sn")
        self.gecikme.setValue(p.uyari_gecikmesi_sn)
        self.tekrar = QSpinBox()
        self.tekrar.setRange(1, 60)
        self.tekrar.setSuffix(" dk")
        self.tekrar.setValue(max(1, p.tekrar_araligi_sn // 60))
        self.ses = QCheckBox("Uyarılarda ses çal")
        self.ses.setChecked(p.ses_acik)
        form = QFormLayout()
        form.addRow("Uyarı gecikmesi:", self.gecikme)
        form.addRow("Aynı uyarı tekrar aralığı:", self.tekrar)
        form.addRow("", self.ses)
        veri = QGroupBox("Verilerim")
        sil = QPushButton("Tüm verilerimi sil")
        sil.setStyleSheet(f"color:{KIRMIZI}")
        sil.clicked.connect(self._sil)
        vlay = QVBoxLayout(veri)
        vlay.addWidget(QLabel(f"Veritabanı: {db.yol}"))
        vlay.addWidget(sil)
        kutu = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        kutu.accepted.connect(self._kaydet)
        kutu.rejected.connect(self.reject)
        lay = QVBoxLayout(self)
        lay.addLayout(form)
        lay.addWidget(veri)
        lay.addWidget(kutu)

    def _kaydet(self) -> None:
        self.db.ayarlari_kaydet(self.gecikme.value(), self.tekrar.value() * 60, self.ses.isChecked())
        self.accept()

    def _sil(self) -> None:
        cevap = QMessageBox.question(
            self, "Verileri sil",
            "Rıza kaydınız, kalibrasyonunuz, duruş geçmişiniz ve egzersiz geçmişiniz kalıcı olarak "
            "silinecek. Devam edilsin mi?")
        if cevap == QMessageBox.StandardButton.Yes:
            self.db.tum_kisisel_verileri_sil()
            self.veriler_silindi = True
            QMessageBox.information(self, "Verileri sil", "Tüm verileriniz silindi.")
            self.accept()


# ---------------------------------------------------------------- Ana pencere
class AnaPencere(QMainWindow):
    def __init__(self, db: Veritabani):
        super().__init__()
        self.db = db
        self._is: Optional[KameraIsParcacigi] = None
        self._duraklatildi = False
        self._son_egzersiz_gecmis_id: Optional[int] = None
        self._mola_zamanlayici = QTimer(self)
        self._mola_zamanlayici.timeout.connect(self._mola_hatirlat)

        self.setWindowTitle(f"{APP_NAME} {__version__}")
        self.setWindowIcon(durum_simgesi(YESIL))
        self.resize(460, 420)

        self.durum = QLabel("Başlatılıyor…")
        self.durum.setStyleSheet("font-size:15px")
        self.skor = QLabel("—")
        self.skor.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.skor.setStyleSheet("font-size:56px;font-weight:600")
        self.fps = QLabel("")
        self.fps.setStyleSheet(f"color:{GRI}")

        self.egzersiz_kutusu = QGroupBox("Önerilen egzersiz")
        self.egzersiz_metni = QLabel("Şu an öneri yok.")
        self.egzersiz_metni.setWordWrap(True)
        self.egzersiz_metni.setTextFormat(Qt.TextFormat.RichText)
        # Uzun açıklamalar kesilmesin: etiket, metnin gerektirdiği yüksekliği alır.
        self.egzersiz_metni.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.MinimumExpanding)
        self.egzersiz_metni.setMinimumHeight(96)
        self.egzersiz_metni.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        self.egzersiz_tamam = QPushButton("Tamamladım")
        self.egzersiz_tamam.setEnabled(False)
        self.egzersiz_tamam.clicked.connect(self._egzersiz_tamamlandi)
        elay = QVBoxLayout(self.egzersiz_kutusu)
        elay.addWidget(self.egzersiz_metni)
        elay.addWidget(self.egzersiz_tamam, alignment=Qt.AlignmentFlag.AlignRight)

        self.duraklat_dugme = QPushButton("Duraklat")
        self.duraklat_dugme.clicked.connect(self.duraklat_devam)
        kalibre = QPushButton("Yeniden kalibre et")
        kalibre.clicked.connect(self.yeniden_kalibre)
        rapor = QPushButton("Günlük rapor")
        rapor.clicked.connect(lambda: RaporDiyalogu(self.db, self).exec())
        ayar = QPushButton("Ayarlar")
        ayar.clicked.connect(self.ayarlar)
        dugmeler = QHBoxLayout()
        for d in (self.duraklat_dugme, kalibre, rapor, ayar):
            dugmeler.addWidget(d)

        merkez = QWidget()
        lay = QVBoxLayout(merkez)
        lay.addWidget(self.durum)
        lay.addWidget(QLabel("Anlık duruş skoru"), alignment=Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(self.skor)
        lay.addWidget(self.egzersiz_kutusu)
        lay.addStretch()
        lay.addLayout(dugmeler)
        lay.addWidget(self.fps)
        self.setCentralWidget(merkez)

        self._tepsi_kur()
        self.bildirici = Bildirici(tepsi=self._tepsi_mesaji, ses_acik=db.profil().ses_acik)

    # ----- sistem tepsisi
    def _tepsi_kur(self) -> None:
        self.tepsi = QSystemTrayIcon(durum_simgesi(YESIL), self)
        menu = QMenu()
        goster = QAction("Pencereyi göster", self)
        goster.triggered.connect(self._goster)
        self.tepsi_duraklat = QAction("Duraklat", self)
        self.tepsi_duraklat.triggered.connect(self.duraklat_devam)
        cikis = QAction("Çıkış", self)
        cikis.triggered.connect(self.cik)
        for a in (goster, self.tepsi_duraklat, cikis):
            menu.addAction(a)
        self.tepsi.setContextMenu(menu)
        self.tepsi.activated.connect(
            lambda neden: self._goster() if neden == QSystemTrayIcon.ActivationReason.Trigger else None)
        self.tepsi.setToolTip(APP_NAME)
        self.tepsi.show()

    def _tepsi_mesaji(self, baslik: str, mesaj: str) -> None:
        self.tepsi.showMessage(baslik, mesaj, QSystemTrayIcon.MessageIcon.Information, 8000)

    def _goster(self) -> None:
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def _renk(self, renk: str) -> None:
        self.tepsi.setIcon(durum_simgesi(renk))

    # ----- akış
    def baslat(self) -> None:
        p = self.db.profil()
        if not p.riza_var:
            dlg = RizaDiyalogu(self)
            if dlg.exec() == QDialog.DialogCode.Accepted:
                self.db.riza_kaydet(dlg.ad.text())
                p = self.db.profil()
            else:
                self.mola_modu()
                return
        if not p.kalibre:
            if not self.yeniden_kalibre():
                self.mola_modu("Kalibrasyon yapılmadı. Yalnızca mola hatırlatıcısı çalışıyor.")
                return
            return
        self.izlemeyi_baslat()

    def mola_modu(self, mesaj: str = "Kamera kapalı (rıza verilmedi). Yalnızca mola hatırlatıcısı çalışıyor.") -> None:
        """İG-12: rıza yoksa kamera açılmaz, yalnızca belirli aralıklarla mola hatırlatılır."""
        self._izlemeyi_durdur()
        self.durum.setText(mesaj)
        self.skor.setText("—")
        self.duraklat_dugme.setEnabled(False)
        self._renk(GRI)
        self._mola_zamanlayici.start(VARSAYILAN.mola_hatirlatma_dk * 60 * 1000)

    def _mola_hatirlat(self) -> None:
        self.bildirici.gonder("Mola zamanı",
                              "Bir süredir bilgisayar başındasınız. Kalkıp birkaç dakika esneyin.")

    def izlemeyi_baslat(self) -> None:
        self._izlemeyi_durdur()
        self._mola_zamanlayici.stop()
        p = self.db.profil()
        motor = IzlemeMotoru(self.db, p.referans, uyari_gecikmesi_sn=p.uyari_gecikmesi_sn,
                             tekrar_araligi_sn=p.tekrar_araligi_sn)
        self.bildirici.ses_acik = p.ses_acik
        self._is = KameraIsParcacigi(motor=motor, parent=self)
        self._is.durum.connect(self._durum_geldi)
        self._is.hata.connect(self._kamera_hatasi)
        self._is.fps.connect(lambda f: self.fps.setText(f"{f:.1f} FPS"))
        self._is.start()
        self._duraklatildi = False
        self.duraklat_dugme.setEnabled(True)
        self.duraklat_dugme.setText("Duraklat")
        self.tepsi_duraklat.setText("Duraklat")
        self.durum.setText("İzleniyor")

    def _izlemeyi_durdur(self) -> None:
        if self._is is not None:
            self._is.durdur()
            self._is = None

    def _kamera_hatasi(self, mesaj: str) -> None:
        self._is = None
        self.durum.setText(f"Kamera hatası: {mesaj}")
        self._renk(GRI)
        self.bildirici.gonder(APP_NAME, mesaj)

    def _durum_geldi(self, d: KareDurumu) -> None:
        if not d.gecerli:
            self.durum.setText("Sizi net göremiyorum (ışık veya kamera açısını kontrol edin)")
            self._renk(GRI)
            return
        skor = d.degerlendirme.skor
        self.skor.setText(str(skor))
        renk = YESIL if skor >= 70 else SARI if skor >= 50 else KIRMIZI
        self.skor.setStyleSheet(f"font-size:56px;font-weight:600;color:{renk}")
        self._renk(renk)
        ihlaller = d.degerlendirme.ihlaller
        self.durum.setText("İzleniyor — duruşunuz iyi" if not ihlaller else
                           "İzleniyor — " + ", ".join(t.etiket.lower() for t in ihlaller))
        for u in d.uyarilar:
            dk, sn = divmod(int(u.sure_sn), 60)
            sure = f"{dk} dk {sn} sn" if dk else f"{sn} sn"
            self.bildirici.gonder("Duruşunuzu düzeltin", f"{u.tur.etiket} ({sure} boyunca).")
            self._egzersiz_oner(u.tur)

    def _egzersiz_oner(self, tur) -> None:
        e = egzersiz_sec(self.db, tur)
        if e is None:
            return
        self._son_egzersiz_gecmis_id = self.db.egzersiz_onerildi(e["id"])
        self.egzersiz_metni.setText(
            f"<b>{e['ad']}</b> ({e['hedef_bolge']}, ~{e['sure_sn']} sn)<br>{e['aciklama']}")
        self.egzersiz_tamam.setEnabled(True)

    def _egzersiz_tamamlandi(self) -> None:
        if self._son_egzersiz_gecmis_id is not None:
            self.db.egzersiz_tamamlandi(self._son_egzersiz_gecmis_id)
            self._son_egzersiz_gecmis_id = None
        self.egzersiz_metni.setText("Harika! Yeni öneri gelene kadar duruşunuzu koruyun.")
        self.egzersiz_tamam.setEnabled(False)

    # ----- düğmeler
    def duraklat_devam(self) -> None:
        if self._is is None:
            return
        self._duraklatildi = not self._duraklatildi
        self._is.duraklat(self._duraklatildi)
        metin = "Devam et" if self._duraklatildi else "Duraklat"
        self.duraklat_dugme.setText(metin)
        self.tepsi_duraklat.setText(metin)
        self.durum.setText("Duraklatıldı (kamera analizi yapılmıyor)" if self._duraklatildi else "İzleniyor")
        if self._duraklatildi:
            self._renk(GRI)

    def yeniden_kalibre(self) -> bool:
        if not self.db.profil().riza_var:
            self.baslat()
            return False
        self._izlemeyi_durdur()
        dlg = KalibrasyonDiyalogu(self.db, self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            self.izlemeyi_baslat()
            return True
        if self.db.profil().kalibre:
            self.izlemeyi_baslat()
        return False

    def ayarlar(self) -> None:
        dlg = AyarlarDiyalogu(self.db, self)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        if dlg.veriler_silindi:
            self._izlemeyi_durdur()
            self.egzersiz_metni.setText("Şu an öneri yok.")
            self.egzersiz_tamam.setEnabled(False)
            self.baslat()
        elif self._is is not None:
            self.izlemeyi_baslat()  # Yeni ayarlarla motoru yeniden kur.

    def closeEvent(self, olay) -> None:
        # Pencereyi kapatmak uygulamayı kapatmaz; tepside çalışmaya devam eder.
        olay.ignore()
        self.hide()
        self._tepsi_mesaji(APP_NAME, "Arka planda çalışmaya devam ediyorum. Çıkmak için tepsi menüsünü kullanın.")

    def cik(self) -> None:
        self._izlemeyi_durdur()
        self.tepsi.hide()
        self.db.kapat()
        QApplication.quit()


def calistir() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setQuitOnLastWindowClosed(False)
    db = Veritabani(veritabani_yolu())
    pencere = AnaPencere(db)
    pencere.show()
    QTimer.singleShot(0, pencere.baslat)
    return app.exec()
