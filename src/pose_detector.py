"""
OpenCV görüntü yakalama ve MediaPipe BlazePose (CPU) 33 vücut noktası kestirimi.

CPU Optimizasyonları:
- Varsayılan 640x480 yakalama ve CAP_PROP_BUFFERSIZE=1 ile tampon gecikmesi önlenir.
- MediaPipe çıkarımı öncesi görüntü hafif boyuta (varsayılan 320px genişlik) küçültülür
  ve rgb.flags.writeable=False ile gereksiz kopya engellenir.
- OpenCV thread sayısı sınırlandırılarak (cv2.setNumThreads) çekirdek çakışması önlenir.
- 64x48 gri kare farkı ile hareketsiz anlarda MediaPipe atlanır; ancak yavaş kamburlaşmayı
  kaçırmamak için zorunlu kalp atışı (heartbeat) aralığında mutlaka çıkarım yapılır.
- Tüm kareler yalnızca RAM üzerinde işlenir, asla diske yazılmaz (NFR-02).
- release() çağrıldığında kamera donanımı işletim sistemine anında iade edilir (FR-06).
"""

from __future__ import annotations

from functools import lru_cache
import math
import os
import sys
import time
from typing import Optional, Tuple

import cv2
import numpy as np

from src.config import ensure_c_numeric_locale
from src.posture_metrics import (
    Point2D,
    PoseKeypoints,
    PostureEvaluation,
    VIOLATION_LABELS_TR,
    ViolationType,
    keypoints_from_mediapipe,
)
from src.text_overlay import draw_text, render_hud_strip

PRIVACY_CANVAS_WIDTH = 640
PRIVACY_CANVAS_HEIGHT = 360


def configure_opencv_threads(max_threads: int = 2) -> None:
    """OpenCV iş parçacığı sayısını sınırlayarak MediaPipe/Qt ile çekirdek çakışmasını önler."""
    try:
        cv2.setNumThreads(max(1, int(max_threads)))
    except Exception:
        pass


def compute_motion_diff(small_bgr: np.ndarray, prev_thumb: Optional[np.ndarray]) -> Tuple[float, np.ndarray]:
    """
    Küçültülmüş BGR kareden 64x48 gri özet çıkarır ve referans kareye göre
    ortalama mutlak piksel farkını (0..255) hesaplar.
    """
    thumb_bgr = (
        cv2.resize(small_bgr, (64, 48), interpolation=cv2.INTER_AREA)
        if (small_bgr.shape[1] != 64 or small_bgr.shape[0] != 48)
        else small_bgr
    )
    thumb_gray = cv2.cvtColor(thumb_bgr, cv2.COLOR_BGR2GRAY)
    if prev_thumb is None or prev_thumb.shape != thumb_gray.shape:
        return 255.0, thumb_gray
    diff = float(np.mean(cv2.absdiff(thumb_gray, prev_thumb)))
    return diff, thumb_gray


def downscale_for_inference(frame: np.ndarray, inference_width: int) -> np.ndarray:
    """En-boy oranını koruyarak kareyi MediaPipe çıkarımı için hedef genişliğe küçültür."""
    if inference_width <= 0:
        return frame
    h, w = frame.shape[:2]
    if w <= inference_width:
        return frame
    target_h = max(1, int(round(h * (inference_width / float(w)))))
    return cv2.resize(frame, (inference_width, target_h), interpolation=cv2.INTER_AREA)


class MediaPipePoseDetector:
    """OpenCV + MediaPipe BlazePose gerçek zamanlı, düşük CPU maliyetli poz kestiricisi."""

    def __init__(
        self,
        camera_index: int = 0,
        width: int = 640,
        height: int = 480,
        target_fps: int = 15,
        inference_width: int = 320,
        opencv_threads: int = 2,
        motion_detection_enabled: bool = True,
        motion_diff_threshold: float = 2.5,
        heartbeat_interval_seconds: float = 1.75,
    ) -> None:
        self.camera_index = camera_index
        self.width = width
        self.height = height
        self.target_fps = max(1, int(target_fps))
        self.inference_width = inference_width
        self.opencv_threads = opencv_threads
        self.motion_detection_enabled = motion_detection_enabled
        self.motion_diff_threshold = motion_diff_threshold
        self.heartbeat_interval_seconds = heartbeat_interval_seconds

        self._cap: Optional[cv2.VideoCapture] = None
        self._pose = None
        self._mp_pose = None

        # Hareket geçidi ve önbellek durumu
        self._last_keypoints: Optional[PoseKeypoints] = None
        self._last_inferred_thumb: Optional[np.ndarray] = None
        self._last_inference_time: float = 0.0
        self.last_motion_diff: float = 0.0
        self.inference_count: int = 0
        self.motion_skipped_count: int = 0
        self.last_inference_ms: float = 0.0

    def _open_camera(self, platform_override: Optional[str] = None) -> Optional[cv2.VideoCapture]:
        """
        İşletim sistemine en uygun yerel kamera arka ucunu önceliklendirir; açılamazsa
        varsayılan arka uca güvenli şekilde geri döner:
          - Windows: CAP_DSHOW (MSMF 3–10 sn donmasını önler) -> varsayılan
          - macOS:   CAP_AVFOUNDATION -> varsayılan
          - Linux:   CAP_V4L2 -> varsayılan
        """
        plat = platform_override or sys.platform
        if plat.startswith("win"):
            os.environ.setdefault("OPENCV_VIDEOIO_MSMF_ENABLE_HW_TRANSFORMS", "0")
            preferred_api = getattr(cv2, "CAP_DSHOW", None)
        elif plat == "darwin":
            preferred_api = getattr(cv2, "CAP_AVFOUNDATION", None)
        elif plat.startswith("linux"):
            preferred_api = getattr(cv2, "CAP_V4L2", None)
        else:
            preferred_api = None

        if preferred_api is not None:
            cap = cv2.VideoCapture(self.camera_index, preferred_api)
            if cap is not None and cap.isOpened():
                return cap
            if cap is not None:
                try:
                    cap.release()
                except Exception:
                    pass

        return cv2.VideoCapture(self.camera_index)

    def _apply_capture_properties(self, cap: cv2.VideoCapture) -> None:
        """Sürücü seviyesinde tampon birikmesini ve gereksiz 30 FPS akışını sınırlar."""
        for prop, val in (
            (cv2.CAP_PROP_BUFFERSIZE, 1),
            (cv2.CAP_PROP_FRAME_WIDTH, self.width),
            (cv2.CAP_PROP_FRAME_HEIGHT, self.height),
            (cv2.CAP_PROP_FPS, self.target_fps),
        ):
            try:
                cap.set(prop, val)
            except Exception:
                pass
    @staticmethod
    def is_mediapipe_available() -> bool:
        try:
            import mediapipe as mp

            return hasattr(mp, "solutions") and hasattr(mp.solutions, "pose")
        except Exception:
            return False

    def start(self) -> None:
        # PyQt6 QApplication başlatıldığında LC_NUMERIC sıfırlanabildiği için her açılışta zorla
        ensure_c_numeric_locale()
        configure_opencv_threads(self.opencv_threads)

        self._last_keypoints = None
        self._last_inferred_thumb = None
        self._last_inference_time = 0.0
        self.inference_count = 0
        self.motion_skipped_count = 0

        try:
            import mediapipe as mp
        except ImportError as exc:
            raise RuntimeError(
                "MediaPipe paketi kurulu değil (önerilen: pip install mediapipe==0.10.21).\n"
                "Kamerasız test için '--demo' parametresini kullanabilirsiniz."
            ) from exc
        except Exception as exc:
            raise RuntimeError(f"MediaPipe yüklenirken beklenmedik hata oluştu: {exc}") from exc

        try:
            solutions = getattr(mp, "solutions", None)
            if solutions is None or not hasattr(solutions, "pose"):
                mp_ver = getattr(mp, "__version__", "bilinmiyor")
                raise AttributeError(
                    f"Kurulu MediaPipe sürümü ({mp_ver}) 'mp.solutions.pose' API'sini içermiyor. "
                    "Lütfen 'mediapipe==0.10.21' sürümünü kullanın."
                )

            self._mp_pose = solutions.pose
            self._pose = self._mp_pose.Pose(
                static_image_mode=False,
                model_complexity=0,  # CPU'da düşük gecikme (<1 sn) için hafif BlazePose
                smooth_landmarks=True,
                min_detection_confidence=0.5,
                min_tracking_confidence=0.5,
            )
        except (AttributeError, TypeError, FileNotFoundError, OSError, ValueError, RuntimeError) as exc:
            self.release()
            raise RuntimeError(
                f"MediaPipe Pose modeli başlatılamadı: {exc}\n"
                "Model (.tflite / .binarypb) dosyalarının veya MediaPipe sürümünün (0.10.21) "
                "eksiksiz olduğundan emin olun."
            ) from exc
        except Exception as exc:
            self.release()
            raise RuntimeError(f"Poz kestirim motoru başlatılırken beklenmedik hata: {exc}") from exc

        try:
            self._cap = self._open_camera()
            if self._cap is None or not self._cap.isOpened():
                self.release()
                raise RuntimeError(
                    f"Kamera (indeks={self.camera_index}) açılamadı.\n"
                    "Kameranın başka bir uygulama tarafından kullanılmadığını ve işletim sistemi "
                    "kamera izinlerinin açık olduğunu kontrol edin."
                )

            self._apply_capture_properties(self._cap)
        except RuntimeError:
            raise
        except Exception as exc:
            self.release()
            raise RuntimeError(f"Kamera donanımı başlatılırken hata oluştu: {exc}") from exc

    def read_frame(self, mirror: bool = True) -> Optional[np.ndarray]:
        """Kameradan tek bir kare yakalar. Gizli önizlemede tam kare kopya/aynalama atlanabilir."""
        if self._cap is None:
            return None
        try:
            ok, frame = self._cap.read()
            if not ok or frame is None:
                return None
            return cv2.flip(frame, 1) if mirror else frame
        except Exception as exc:
            raise RuntimeError(f"Kameradan kare okunurken hata oluştu: {exc}") from exc

    def infer_keypoints(
        self,
        frame: np.ndarray,
        now: Optional[float] = None,
        force: bool = False,
        already_mirrored: bool = True,
    ) -> Tuple[Optional[PoseKeypoints], bool]:
        """
        Küçültülmüş kare üzerinde MediaPipe Pose çıkarımı çalıştırır.
        Kullanıcı tamamen hareketsizse ve kalp atışı (heartbeat) süresi dolmadıysa
        son geçerli sonucu sıfır çıkarım maliyetiyle döndürür.

        Dönüş: (keypoints, ran_inference)
        """
        if self._pose is None:
            return None, False

        ts = time.monotonic() if now is None else now
        try:
            h, w = frame.shape[:2]
            small = downscale_for_inference(frame, self.inference_width)
            if not already_mirrored:
                small = cv2.flip(small, 1)

            motion_diff, thumb_gray = compute_motion_diff(small, self._last_inferred_thumb)
            self.last_motion_diff = motion_diff

            heartbeat_due = (ts - self._last_inference_time) >= self.heartbeat_interval_seconds
            if (
                not force
                and self.motion_detection_enabled
                and self._last_keypoints is not None
                and not heartbeat_due
                and motion_diff < self.motion_diff_threshold
            ):
                self.motion_skipped_count += 1
                return self._last_keypoints, False

            t0 = time.perf_counter()
            rgb = cv2.cvtColor(small, cv2.COLOR_BGR2RGB)
            rgb.flags.writeable = False  # MediaPipe'ın dahili kopya almasını önler
            result = self._pose.process(rgb)
            self.last_inference_ms = (time.perf_counter() - t0) * 1000.0

            self._last_inference_time = ts
            self._last_inferred_thumb = thumb_gray
            self.inference_count += 1

            pose_landmarks = getattr(result, "pose_landmarks", None)
            if not pose_landmarks:
                self._last_keypoints = None
                return None, True

            kp = keypoints_from_mediapipe(pose_landmarks.landmark, aspect_ratio=w / h)
            self._last_keypoints = kp
            return kp, True
        except (AttributeError, TypeError, cv2.error, ValueError, RuntimeError) as exc:
            raise RuntimeError(f"Kare işlenirken görüntü/model hatası oluştu: {exc}") from exc
        except Exception as exc:
            raise RuntimeError(f"Beklenmedik kare okuma hatası: {exc}") from exc

    def read(self) -> Tuple[Optional[np.ndarray], Optional[PoseKeypoints]]:
        """Tam uyumlu tek adımlı okuma + çıkarım (başsız mod ve senkron yol için)."""
        if self._cap is None or self._pose is None:
            return None, None
        frame = self.read_frame(mirror=True)
        if frame is None:
            return None, None
        kp, _ = self.infer_keypoints(frame, already_mirrored=True)
        return frame, kp

    def release(self) -> None:
        if self._cap is not None:
            try:
                self._cap.release()
            except Exception:
                pass
            self._cap = None
        if self._pose is not None:
            try:
                self._pose.close()
            except Exception:
                pass
            self._pose = None
        self._last_keypoints = None
        self._last_inferred_thumb = None


@lru_cache(maxsize=8)
def _demo_background(width: int, height: int, phase_text: str) -> np.ndarray:
    """Demo modunda sabit arka plan tuvalini ve başlık metnini önbelleğe alır."""
    canvas = np.full((height, width, 3), (46, 26, 17), dtype=np.uint8)  # BGR: #111A2E
    draw_text(canvas, phase_text, (20, 36), 22, (139, 212, 250), bold=True)
    canvas.setflags(write=False)
    return canvas


class SyntheticDemoDetector:
    """
    Kamerasız veya MediaPipe kurulmadan tam boru hattını test etmek için
    gerçekçi duruş senaryoları (dik -> kambur -> yakın -> yana eğik -> dik) üreten simülatör.
    """

    def __init__(self, width: int = 640, height: int = 480) -> None:
        self.width = width
        self.height = height
        self._t0 = time.monotonic()
        self._running = False
        self.last_motion_diff: float = 0.0
        self.inference_count: int = 0
        self.motion_skipped_count: int = 0
        self.last_inference_ms: float = 0.0

    def start(self) -> None:
        self._t0 = time.monotonic()
        self._running = True
        self.inference_count = 0

    def _current_state(self) -> Tuple[str, PoseKeypoints]:
        elapsed = (time.monotonic() - self._t0) % 40.0
        nose_y = 0.30
        shoulder_half_w = 0.16
        tilt_dy = 0.0
        phase_text = "DEMO SENARYO: Dik Oturuş"

        if 8.0 <= elapsed < 18.0:
            nose_y = 0.39
            phase_text = "DEMO SENARYO: Kamburlaşma / Öne Eğilme"
        elif 18.0 <= elapsed < 27.0:
            shoulder_half_w = 0.21
            nose_y = 0.22
            phase_text = "DEMO SENARYO: Ekrana Aşırı Yaklaşma"
        elif 27.0 <= elapsed < 35.0:
            tilt_dy = 0.055
            phase_text = "DEMO SENARYO: Yana Kaykılma"

        jitter = 0.003 * math.sin(elapsed * 2.5)
        kp = PoseKeypoints(
            nose=Point2D(0.50, nose_y + jitter, 0.99),
            left_shoulder=Point2D(0.50 - shoulder_half_w, 0.56 - tilt_dy, 0.99),
            right_shoulder=Point2D(0.50 + shoulder_half_w, 0.56 + tilt_dy, 0.99),
            left_ear=Point2D(0.45, nose_y - 0.01, 0.95),
            right_ear=Point2D(0.55, nose_y - 0.01, 0.95),
            aspect_ratio=self.width / self.height,
        )
        return phase_text, kp

    def read_frame(self, mirror: bool = True) -> Optional[np.ndarray]:
        if not self._running:
            return None
        phase_text, _ = self._current_state()
        return _demo_background(self.width, self.height, phase_text).copy()

    def infer_keypoints(
        self,
        frame: np.ndarray,
        now: Optional[float] = None,
        force: bool = False,
        already_mirrored: bool = True,
    ) -> Tuple[Optional[PoseKeypoints], bool]:
        if not self._running:
            return None, False
        _, kp = self._current_state()
        self.inference_count += 1
        return kp, True

    def read(self) -> Tuple[Optional[np.ndarray], Optional[PoseKeypoints]]:
        if not self._running:
            return None, None
        phase_text, kp = self._current_state()
        self.inference_count += 1
        return _demo_background(self.width, self.height, phase_text).copy(), kp

    def release(self) -> None:
        self._running = False


@lru_cache(maxsize=4)
def _privacy_canvas_template(width: int, height: int) -> np.ndarray:
    """Gizli önizleme modunda başlığı önceden çizilmiş küçük karanlık tuval şablonu."""
    canvas = np.full((height, width, 3), (46, 26, 17), dtype=np.uint8)
    draw_text(
        canvas,
        "GİZLİ ÖNİZLEME MODU (Yalnızca İskelet - Ham Görüntü Gizlendi)",
        (18, 30),
        15,
        (218, 204, 191),
    )
    canvas.setflags(write=False)
    return canvas


def make_privacy_placeholder_frame() -> np.ndarray:
    """Gizli önizleme açıkken kamera karesini kopyalamamak için hafif yer tutucu."""
    return _privacy_canvas_template(PRIVACY_CANVAS_WIDTH, PRIVACY_CANVAS_HEIGHT)


def draw_posture_overlay(
    frame: Optional[np.ndarray],
    kp: Optional[PoseKeypoints],
    evaluation: Optional[PostureEvaluation],
    hide_background: bool = False,
) -> np.ndarray:
    """
    Üst vücut iskeletini ve anlık 3 gösterge bilgisini görüntü üzerine çizer.
    hide_background=True seçildiğinde ham kamera karesi kopyalanmaz; sabit hafif
    karanlık tuval üzerinde yalnızca anonim iskelet ve önbellekli HUD şeridi çizilir (FR-06).
    """
    if hide_background or frame is None:
        out = _privacy_canvas_template(PRIVACY_CANVAS_WIDTH, PRIVACY_CANVAS_HEIGHT).copy()
        h, w = out.shape[:2]
    else:
        h, w = frame.shape[:2]
        out = frame.copy()

    if kp is not None and kp.is_reliable:
        ls = (int(kp.left_shoulder.x * w), int(kp.left_shoulder.y * h))
        rs = (int(kp.right_shoulder.x * w), int(kp.right_shoulder.y * h))
        nose = (int(kp.nose.x * w), int(kp.nose.y * h))
        mid = ((ls[0] + rs[0]) // 2, (ls[1] + rs[1]) // 2)

        bad = evaluation is not None and evaluation.primary_violation != ViolationType.NONE
        line_color = (48, 48, 197) if bad else (112, 124, 13)  # BGR: Kırmızı veya Teal
        accent_color = (12, 146, 232)  # BGR: Amber

        cv2.line(out, ls, rs, line_color, 4, cv2.LINE_AA)
        cv2.line(out, nose, mid, accent_color, 3, cv2.LINE_AA)
        for pt in (ls, rs, nose, mid):
            cv2.circle(out, pt, 7, (255, 255, 255), -1, cv2.LINE_AA)
            cv2.circle(out, pt, 5, line_color, -1, cv2.LINE_AA)

    if evaluation is not None and w > 40 and h > 95:
        status_color = (
            (48, 48, 197)
            if evaluation.primary_violation != ViolationType.NONE
            else (112, 124, 13)
        )
        lbl = VIOLATION_LABELS_TR[evaluation.primary_violation]
        line1 = f"Skor: {evaluation.score}/100  |  Durum: {lbl}"
        line2 = (
            f"Burun-Omuz Düşüşü: %{evaluation.nose_shoulder_drop_ratio*100:.1f}  |  "
            f"Omuz Oranı: {evaluation.shoulder_width_ratio:.2f}x  |  "
            f"Omuz Eğimi: {evaluation.shoulder_tilt_delta_deg:.1f}°"
        )
        strip_w = w - 28
        strip = render_hud_strip(strip_w, line1, line2, status_color, strip_height=75)
        out[h - 89 : h - 14, 14 : w - 14] = strip

    return out
