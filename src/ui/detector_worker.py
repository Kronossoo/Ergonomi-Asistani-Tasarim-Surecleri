"""
Kamera okuma ve poz kestirimini arayüz thread'inden ayıran adaptif işçi.

CPU Optimizasyonları:
1. Önizleme akışı (~15 FPS) ile MediaPipe Pose çıkarımı ayrılmıştır; ara karelerde
   son geçerli PoseKeypoints yeniden kullanılarak akıcı görüntü düşük CPU ile korunur.
2. Adaptif Çıkarım Zamanlayıcısı (AdaptiveFpsScheduler):
   - Kalibrasyon sırasında: ~14 FPS (hızlı tamamlama)
   - Normal izleme / ihlal veya belirgin hareket varken: ~6 FPS
   - Duruş kararlı ve iyiyken (eco_stable_seconds boyunca ihlalsiz + düşük hareket): ~2.5 FPS
   - Simge durumunda / sistem tepsisinde arka plandayken: ~1.5 FPS (arayüz çizimi atlanır)
3. Sabit periyotlu QTimer birikmesi yerine her kare işlendikten sonra kalan bütçeye göre
   QTimer.singleShot ile planlama yapılır; işçi thread gerçekten uyur.
"""

from __future__ import annotations

import time
from typing import Callable, Optional

from PyQt6.QtCore import QMetaObject, QObject, Qt, QThread, QTimer, pyqtSignal, pyqtSlot

from src.pose_detector import make_privacy_placeholder_frame


class AdaptiveFpsScheduler:
    """Çalışma durumuna göre hedef MediaPipe çıkarım FPS'ini ve döngü aralığını belirler."""

    def __init__(
        self,
        preview_fps: float = 15.0,
        calibration_fps: float = 14.0,
        active_fps: float = 6.0,
        eco_fps: float = 2.5,
        background_fps: float = 1.5,
        eco_stable_seconds: float = 6.0,
        high_motion_threshold: float = 8.0,
    ) -> None:
        self.preview_fps = max(1.0, float(preview_fps))
        self.calibration_fps = max(1.0, float(calibration_fps))
        self.active_fps = max(0.5, float(active_fps))
        self.eco_fps = max(0.5, float(eco_fps))
        self.background_fps = max(0.5, float(background_fps))
        self.eco_stable_seconds = max(0.5, float(eco_stable_seconds))
        self.high_motion_threshold = max(0.5, float(high_motion_threshold))

        self.calibrating: bool = False
        self.background: bool = False
        self.has_violation: bool = False
        self._stable_since: float = time.monotonic()

    def reset_stability(self, now: Optional[float] = None) -> None:
        self._stable_since = time.monotonic() if now is None else now

    def update_state(
        self,
        *,
        calibrating: Optional[bool] = None,
        background: Optional[bool] = None,
        has_violation: Optional[bool] = None,
        motion_diff: Optional[float] = None,
        now: Optional[float] = None,
    ) -> None:
        ts = time.monotonic() if now is None else now
        if calibrating is not None:
            if calibrating and not self.calibrating:
                self._stable_since = ts
            self.calibrating = calibrating
        if background is not None:
            self.background = background
        if has_violation is not None:
            self.has_violation = has_violation
            if has_violation:
                self._stable_since = ts
        if motion_diff is not None and motion_diff >= self.high_motion_threshold:
            self._stable_since = ts

    def current_mode(self, now: Optional[float] = None) -> str:
        """Güncel kademeyi döndürür: 'calibration', 'background', 'eco' veya 'active'."""
        ts = time.monotonic() if now is None else now
        if self.calibrating:
            return "calibration"
        if self.background:
            return "background"
        if self.has_violation:
            return "active"
        if (ts - self._stable_since) >= self.eco_stable_seconds:
            return "eco"
        return "active"

    def target_inference_fps(self, now: Optional[float] = None) -> float:
        mode = self.current_mode(now)
        if mode == "calibration":
            return self.calibration_fps
        if mode == "background":
            return self.background_fps
        if mode == "eco":
            return self.eco_fps
        return self.active_fps

    def target_inference_interval_sec(self, now: Optional[float] = None) -> float:
        return 1.0 / self.target_inference_fps(now)

    def target_tick_fps(self, now: Optional[float] = None) -> float:
        mode = self.current_mode(now)
        if mode == "background":
            return self.background_fps
        if mode == "calibration":
            return max(self.preview_fps, self.calibration_fps)
        return self.preview_fps

    def target_tick_interval_ms(self, now: Optional[float] = None) -> int:
        return max(1, int(round(1000.0 / self.target_tick_fps(now))))


class DetectorWorker(QObject):
    """Dedektörü kendi thread'inde kurar, önizleme ve çıkarımı ayırarak arayüze iletir."""

    # (kare, anahtar noktalar, yeni_cikarim_mi)
    frame_ready = pyqtSignal(object, object, bool)
    # Dedektör kurulamadı veya okuma sırasında hata oluştu (Türkçe mesaj)
    failed = pyqtSignal(str)
    started_ok = pyqtSignal()
    finished = pyqtSignal()

    def __init__(
        self,
        detector_factory: Callable[[], object],
        interval_ms: Optional[int] = None,
        scheduler: Optional[AdaptiveFpsScheduler] = None,
        parent: Optional[QObject] = None,
    ) -> None:
        super().__init__(parent)
        self._factory = detector_factory
        # Testlerde açıkça interval_ms verildiğinde sabit hızlı döngü desteklenir
        self._fixed_interval_ms: Optional[int] = (
            max(1, int(interval_ms)) if interval_ms is not None else None
        )
        self._scheduler = scheduler or AdaptiveFpsScheduler()
        self._detector: Optional[object] = None
        self._timer: Optional[QTimer] = None
        self._awaiting_ui = False
        self._stopping = False

        self._hide_preview: bool = False
        self._last_keypoints: Optional[object] = None
        self._has_inferred_once: bool = False
        self._next_inference_at: float = 0.0
        self._cycle_started_at: float = 0.0

    @property
    def detector(self) -> Optional[object]:
        """Kurulmuş dedektör (yalnızca işçinin thread'inden kullanılmalıdır)."""
        return self._detector

    @property
    def scheduler(self) -> AdaptiveFpsScheduler:
        return self._scheduler

    def set_runtime_state(
        self,
        *,
        calibrating: Optional[bool] = None,
        background: Optional[bool] = None,
        has_violation: Optional[bool] = None,
        hide_preview: Optional[bool] = None,
    ) -> None:
        """Arayüz durumunu zamanlayıcıya iletir (atomik boolean alanlar)."""
        was_bg = self._scheduler.background
        self._scheduler.update_state(
            calibrating=calibrating,
            background=background,
            has_violation=has_violation,
        )
        if hide_preview is not None:
            self._hide_preview = hide_preview
        # Arka plandan ön plana dönüldüğünde 650 ms beklememek için zamanlayıcıyı hemen uyandır
        if was_bg and background is False and not self._stopping:
            QMetaObject.invokeMethod(self, "wake_now", Qt.ConnectionType.QueuedConnection)

    @pyqtSlot()
    def wake_now(self) -> None:
        """Uzun arka plan uykusundan çıkarken bir sonraki kareyi hemen planlar."""
        if self._stopping or self._detector is None or self._awaiting_ui:
            return
        if self._timer is not None:
            self._timer.start(1)

    @pyqtSlot()
    def start(self) -> None:
        """QThread.started sinyaline bağlanır; dedektörü bu thread'de kurar."""
        self._stopping = False
        self._last_keypoints = None
        self._has_inferred_once = False
        self._next_inference_at = 0.0
        self._scheduler.reset_stability()
        try:
            self._detector = self._factory()
            self._detector.start()
        except Exception as exc:
            self._detector = None
            self.failed.emit(str(exc))
            self.finished.emit()
            return

        self.started_ok.emit()
        # Sabit periyotlu birikme yerine tek atımlık (singleShot) zamanlayıcı
        self._timer = QTimer()
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._grab)
        self._timer.start(0)

    def _current_budget_ms(self) -> int:
        if self._fixed_interval_ms is not None:
            return self._fixed_interval_ms
        return self._scheduler.target_tick_interval_ms()

    @pyqtSlot()
    def _grab(self) -> None:
        if self._stopping or self._detector is None or self._awaiting_ui:
            return

        self._cycle_started_at = time.monotonic()
        now = self._cycle_started_at

        try:
            supports_split = hasattr(self._detector, "read_frame") and hasattr(
                self._detector, "infer_keypoints"
            )
            if not supports_split:
                # Yedek / sahte test dedektörleri için klasik tek adımlı okuma
                frame, keypoints = self._detector.read()
                ran_inference = True
            else:
                calibrating = self._scheduler.calibrating
                background = self._scheduler.background
                hide_preview = self._hide_preview

                inference_due = (
                    calibrating
                    or background
                    or (not self._has_inferred_once)
                    or (now >= self._next_inference_at)
                )

                if inference_due:
                    need_mirrored_full = not (hide_preview or background)
                    raw_frame = self._detector.read_frame(mirror=need_mirrored_full)
                    if raw_frame is None:
                        frame, keypoints, ran_inference = None, None, True
                    else:
                        kp, _ = self._detector.infer_keypoints(
                            raw_frame,
                            now=now,
                            force=calibrating,
                            already_mirrored=need_mirrored_full,
                        )
                        self._last_keypoints = kp
                        self._has_inferred_once = True
                        motion_diff = float(getattr(self._detector, "last_motion_diff", 0.0))
                        self._scheduler.update_state(motion_diff=motion_diff, now=now)
                        inf_interval = self._scheduler.target_inference_interval_sec(now)
                        self._next_inference_at = time.monotonic() + inf_interval

                        if background:
                            frame = None
                        elif hide_preview:
                            frame = make_privacy_placeholder_frame()
                        else:
                            frame = raw_frame
                        keypoints = kp
                        ran_inference = True
                else:
                    # Ara önizleme karesi: MediaPipe çalıştırılmaz, son anahtar noktalar korunur
                    if hide_preview:
                        frame = make_privacy_placeholder_frame()
                    else:
                        frame = self._detector.read_frame(mirror=True)
                    keypoints = self._last_keypoints
                    ran_inference = False
        except Exception as exc:
            self.failed.emit(str(exc))
            self.stop()
            return

        self._awaiting_ui = True
        self.frame_ready.emit(frame, keypoints, ran_inference)

    @pyqtSlot()
    def frame_consumed(self) -> None:
        """Arayüz kareyi işledikten sonra çağrılır; kalan bütçeye göre tek seferlik uyur."""
        if QThread.currentThread() is not self.thread():
            QMetaObject.invokeMethod(
                self, "frame_consumed", Qt.ConnectionType.QueuedConnection
            )
            return
        self._awaiting_ui = False
        if self._stopping or self._timer is None or self._detector is None:
            return
        elapsed_ms = (time.monotonic() - self._cycle_started_at) * 1000.0
        remaining_ms = max(1, int(round(self._current_budget_ms() - elapsed_ms)))
        self._timer.start(remaining_ms)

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
