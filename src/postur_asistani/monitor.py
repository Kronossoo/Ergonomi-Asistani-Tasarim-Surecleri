"""Kamera döngüsünü arayüzü dondurmadan arka planda çalıştıran iş parçacığı.

İki modu vardır:
- ``kalibrasyon``: kareler ``Kalibrator``a verilir, süre dolunca referans üretilir.
- ``izleme``: kareler ``IzlemeMotoru``na verilir, uyarılar sinyal olarak yayılır.
"""

from __future__ import annotations

import time
from typing import Optional

from PyQt6.QtCore import QThread, pyqtSignal
from PyQt6.QtGui import QImage

from .calibration import KalibrasyonHatasi, Kalibrator
from .config import ESIKLER, KAMERA
from .engine import IzlemeMotoru
from .metrics import gostergeleri_hesapla
from .pose import KameraHatasi, ModelHatasi, PozKestirici, iskelet_ciz


def _qimage(kare) -> QImage:
    import cv2

    rgb = cv2.cvtColor(kare, cv2.COLOR_BGR2RGB)
    y, x = rgb.shape[:2]
    return QImage(rgb.data, x, y, 3 * x, QImage.Format.Format_RGB888).copy()


class KameraIsParcacigi(QThread):
    onizleme = pyqtSignal(QImage)
    durum = pyqtSignal(object)              # engine.KareDurumu
    kalibrasyon_ilerleme = pyqtSignal(float)
    kalibrasyon_bitti = pyqtSignal(object)  # metrics.Gostergeler
    hata = pyqtSignal(str)
    fps = pyqtSignal(float)

    def __init__(self, motor: Optional[IzlemeMotoru] = None, kalibrator: Optional[Kalibrator] = None,
                 onizleme_acik: bool = False, parent=None):
        super().__init__(parent)
        self.motor = motor
        self.kalibrator = kalibrator
        self.onizleme_acik = onizleme_acik
        self._calisiyor = True
        self._duraklatildi = False

    def durdur(self) -> None:
        self._calisiyor = False
        self.wait(3000)

    def duraklat(self, evet: bool) -> None:
        self._duraklatildi = evet
        if evet and self.motor:
            self.motor.duraklat()

    def run(self) -> None:
        try:
            kestirici = PozKestirici(KAMERA)
        except (KameraHatasi, ModelHatasi) as e:
            self.hata.emit(str(e))
            return
        except Exception as e:  # MediaPipe/OpenCV kurulum hataları
            self.hata.emit(f"Poz modeli başlatılamadı: {e}")
            return

        aralik = 1.0 / KAMERA.hedef_fps
        kare_sayisi, olcum_baslangic = 0, time.monotonic()
        with kestirici:
            while self._calisiyor:
                bas = time.monotonic()
                if self._duraklatildi:
                    time.sleep(0.2)
                    continue
                sonuc = kestirici.oku()
                if sonuc is None:
                    time.sleep(0.1)
                    continue
                simdi = time.monotonic()

                if self.kalibrator is not None:
                    g = (gostergeleri_hesapla(sonuc.noktalar, sonuc.en_boy, ESIKLER.min_gorunurluk)
                         if sonuc.noktalar else None)
                    self.kalibrator.ekle(g, simdi)
                    self.kalibrasyon_ilerleme.emit(self.kalibrator.ilerleme(simdi))
                    if self.kalibrator.bitti_mi(simdi):
                        try:
                            self.kalibrasyon_bitti.emit(self.kalibrator.sonuc())
                        except KalibrasyonHatasi as e:
                            self.hata.emit(str(e))
                        self._calisiyor = False
                elif self.motor is not None:
                    self.durum.emit(self.motor.isle(sonuc.noktalar, sonuc.en_boy, simdi))

                if self.onizleme_acik:
                    iskelet_ciz(sonuc.kare, sonuc.noktalar)
                    self.onizleme.emit(_qimage(sonuc.kare))
                del sonuc  # Ham kare yalnızca bu döngüde RAM'de yaşar.

                kare_sayisi += 1
                if simdi - olcum_baslangic >= 5:
                    self.fps.emit(kare_sayisi / (simdi - olcum_baslangic))
                    kare_sayisi, olcum_baslangic = 0, simdi
                bekle = aralik - (time.monotonic() - bas)
                if bekle > 0:
                    time.sleep(bekle)
