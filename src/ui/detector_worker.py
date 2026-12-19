"""
Kamera okuma ve poz kestirimini arayüz thread'inden ayıran işçi.

MediaPipe kestirimi kare başına 20–60 ms sürebildiği için arayüz thread'inde
çalıştığında pencere donuyordu. Bu işçi kendi QThread'inde yaşar; OpenCV
yakalayıcısı ve MediaPipe modeli de aynı thread'de oluşturulup kapatılır
(ikisi de oluşturuldukları thread dışından kullanılmamalıdır).

Geri basınç: arayüz bir kareyi çizmeden yenisi gönderilmez. Aksi halde
kestirim çizimden hızlı olduğunda kareler arayüzün olay kuyruğunda birikir.
"""

from __future__ import annotations

from typing import Callable, Optional

from PyQt6.QtCore import QMetaObject, QObject, Qt, QThread, QTimer, pyqtSignal, pyqtSlot


class DetectorWorker(QObject):
    """Dedektörü kendi thread'inde kurar, kareleri sinyalle arayüze iletir."""

    # (kare, anahtar noktalar) — ikisi de None olabilir
    frame_ready = pyqtSignal(object, object)
    # Dedektör kurulamadı veya okuma sırasında hata oluştu (Türkçe mesaj)
    failed = pyqtSignal(str)
    started_ok = pyqtSignal()
    finished = pyqtSignal()

    def __init__(
        self,
        detector_factory: Callable[[], object],
        interval_ms: int = 33,
        parent: Optional[QObject] = None,
    ) -> None:
        super().__init__(parent)
        self._factory = detector_factory
        self._interval_ms = max(1, interval_ms)
        self._detector: Optional[object] = None
        self._timer: Optional[QTimer] = None
        self._awaiting_ui = False
        self._stopping = False

    @property
    def detector(self) -> Optional[object]:
        """Kurulmuş dedektör (yalnızca işçinin thread'inden kullanılmalıdır)."""
        return self._detector

    @pyqtSlot()
    def start(self) -> None:
        """QThread.started sinyaline bağlanır; dedektörü bu thread'de kurar."""
        self._stopping = False
        try:
            self._detector = self._factory()
            self._detector.start()
        except Exception as exc:
            self._detector = None
            self.failed.emit(str(exc))
            self.finished.emit()
            return

        self.started_ok.emit()
        # Zamanlayıcı bu thread'de oluşturulur ki tetiklemeler de burada işlensin
        self._timer = QTimer()
        self._timer.setInterval(self._interval_ms)
        self._timer.timeout.connect(self._grab)
        self._timer.start()

    @pyqtSlot()
    def _grab(self) -> None:
        if self._stopping or self._detector is None:
            return
        if self._awaiting_ui:
            # Arayüz önceki kareyi henüz çizmedi; bu turu atla (kare birikmesin)
            return
        try:
            frame, keypoints = self._detector.read()
        except Exception as exc:
            self.failed.emit(str(exc))
            self.stop()
            return
        self._awaiting_ui = True
        self.frame_ready.emit(frame, keypoints)

    @pyqtSlot()
    def frame_consumed(self) -> None:
        """Arayüz kareyi çizdikten sonra çağrılır; sıradaki kareye izin verir."""
        self._awaiting_ui = False

    @pyqtSlot()
    def stop(self) -> None:
        """
        Zamanlayıcıyı durdurur ve kamera donanımını iade eder (FR-06).

        Başka bir thread'den çağrılırsa iş işçinin kendi thread'ine aktarılır:
        yakalayıcı ve model orada açıldı, kapatma da orada olmalı.
        """
        own_thread = self.thread()
        if QThread.currentThread() is not own_thread:
            if own_thread is not None and own_thread.isRunning():
                QMetaObject.invokeMethod(
                    self, "stop", Qt.ConnectionType.BlockingQueuedConnection
                )
                return
            # Thread zaten bitmiş: kilitlenmemek için burada en iyi çabayla kapat
        if self._stopping:
            return
        self._stopping = True
        if self._timer is not None:
            self._timer.stop()
            self._timer = None
        if self._detector is not None:
            try:
                self._detector.release()
            except Exception:
                pass
            self._detector = None
        self._awaiting_ui = False
        self.finished.emit()
