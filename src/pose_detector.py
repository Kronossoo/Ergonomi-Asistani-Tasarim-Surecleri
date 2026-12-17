"""
OpenCV görüntü yakalama ve MediaPipe BlazePose (CPU) 33 vücut noktası kestirimi.

- Tüm kareler yalnızca RAM üzerinde işlenir, asla diske yazılmaz (NFR-02).
- release() çağrıldığında kamera donanımı işletim sistemine anında iade edilir (FR-06).
- Kamerasız geliştirme/sunum testleri için SyntheticDemoDetector dahildir.
"""

from __future__ import annotations

import math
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


class MediaPipePoseDetector:
    """OpenCV + MediaPipe BlazePose gerçek zamanlı poz kestiricisi."""

    def __init__(self, camera_index: int = 0, width: int = 1280, height: int = 720) -> None:
        self.camera_index = camera_index
        self.width = width
        self.height = height
        self._cap: Optional[cv2.VideoCapture] = None
        self._pose = None
        self._mp_pose = None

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
            self._cap = cv2.VideoCapture(self.camera_index)
            # Windows'ta varsayılan MSMF sürücüsü açılamazsa DirectShow (CAP_DSHOW) yedeklemesi dene
            if (self._cap is None or not self._cap.isOpened()) and sys.platform.startswith("win"):
                if self._cap is not None:
                    self._cap.release()
                self._cap = cv2.VideoCapture(self.camera_index, cv2.CAP_DSHOW)

            if self._cap is None or not self._cap.isOpened():
                self.release()
                raise RuntimeError(
                    f"Kamera (indeks={self.camera_index}) açılamadı.\n"
                    "Kameranın başka bir uygulama tarafından kullanılmadığını ve işletim sistemi "
                    "kamera izinlerinin açık olduğunu kontrol edin."
                )

            self._cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.width)
            self._cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.height)
        except RuntimeError:
            raise
        except Exception as exc:
            self.release()
            raise RuntimeError(f"Kamera donanımı başlatılırken hata oluştu: {exc}") from exc

    def read(self) -> Tuple[Optional[np.ndarray], Optional[PoseKeypoints]]:
        if self._cap is None or self._pose is None:
            return None, None
        try:
            ok, frame = self._cap.read()
            if not ok or frame is None:
                return None, None

            frame = cv2.flip(frame, 1)  # Ayna görüntüsü (doğal kullanıcı deneyimi)
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            result = self._pose.process(rgb)

            pose_landmarks = getattr(result, "pose_landmarks", None)
            if not pose_landmarks:
                return frame, None
            # Kamera istenen çözünürlüğü vermeyebilir; oran gerçek kareden alınır
            h, w = frame.shape[:2]
            kp = keypoints_from_mediapipe(pose_landmarks.landmark, aspect_ratio=w / h)
            return frame, kp
        except (AttributeError, TypeError, cv2.error, ValueError, RuntimeError) as exc:
            raise RuntimeError(f"Kare işlenirken görüntü/model hatası oluştu: {exc}") from exc
        except Exception as exc:
            raise RuntimeError(f"Beklenmedik kare okuma hatası: {exc}") from exc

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


class SyntheticDemoDetector:
    """
    Kamerasız veya MediaPipe kurulmadan tam boru hattını test etmek için
    gerçekçi duruş senaryoları (dik -> kambur -> yakın -> yana eğik -> dik) üreten simülatör.
    """

    def __init__(self, width: int = 960, height: int = 540) -> None:
        self.width = width
        self.height = height
        self._t0 = time.monotonic()
        self._running = False

    def start(self) -> None:
        self._t0 = time.monotonic()
        self._running = True

    def read(self) -> Tuple[Optional[np.ndarray], Optional[PoseKeypoints]]:
        if not self._running:
            return None, None

        elapsed = (time.monotonic() - self._t0) % 40.0
        # Temel dik duruş
        nose_y = 0.30
        shoulder_half_w = 0.16
        tilt_dy = 0.0
        phase_text = "DEMO SENARYO: Dik Oturus"

        if 8.0 <= elapsed < 18.0:
            # Kamburlaşma / öne eğilme
            nose_y = 0.39
            phase_text = "DEMO SENARYO: Kamburlasma / One Egilme"
        elif 18.0 <= elapsed < 27.0:
            # Ekrana aşırı yaklaşma (omuz genişliği ve burun-omuz mesafesi birlikte büyür)
            shoulder_half_w = 0.21
            nose_y = 0.22
            phase_text = "DEMO SENARYO: Ekrana Asiri Yaklasma"
        elif 27.0 <= elapsed < 35.0:
            # Yana kaykılma
            tilt_dy = 0.055
            phase_text = "DEMO SENARYO: Yana Kaykilma"

        # Küçük doğal nefes salınımı
        jitter = 0.003 * math.sin(elapsed * 2.5)
        kp = PoseKeypoints(
            nose=Point2D(0.50, nose_y + jitter, 0.99),
            left_shoulder=Point2D(0.50 - shoulder_half_w, 0.56 - tilt_dy, 0.99),
            right_shoulder=Point2D(0.50 + shoulder_half_w, 0.56 + tilt_dy, 0.99),
            left_ear=Point2D(0.45, nose_y - 0.01, 0.95),
            right_ear=Point2D(0.55, nose_y - 0.01, 0.95),
            aspect_ratio=self.width / self.height,
        )

        canvas = np.full((self.height, self.width, 3), (46, 26, 17), dtype=np.uint8)  # BGR: #111A2E
        cv2.putText(
            canvas,
            phase_text,
            (20, 36),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.78,
            (139, 212, 250),
            2,
            cv2.LINE_AA,
        )
        return canvas, kp

    def release(self) -> None:
        self._running = False


def draw_posture_overlay(
    frame: np.ndarray,
    kp: Optional[PoseKeypoints],
    evaluation: Optional[PostureEvaluation],
    hide_background: bool = False,
) -> np.ndarray:
    """
    Üst vücut iskeletini ve anlık 3 gösterge bilgisini görüntü üzerine çizer.
    hide_background=True seçildiğinde kullanıcı gizliliği için kamera arka planı
    gizlenir, yalnızca anonim iskelet çizimi gösterilir (FR-06).
    """
    h, w = frame.shape[:2]
    out = np.full((h, w, 3), (46, 26, 17), dtype=np.uint8) if hide_background else frame.copy()

    if hide_background:
        cv2.putText(
            out,
            "GIZLI ONIZLEME MODU (Yalnizca Iskelet - Ham Goruntu Gizlendi)",
            (18, 32),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.62,
            (218, 204, 191),
            1,
            cv2.LINE_AA,
        )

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

    if evaluation is not None:
        status_color = (48, 48, 197) if evaluation.primary_violation != ViolationType.NONE else (112, 124, 13)
        cv2.rectangle(out, (14, h - 88), (w - 14, h - 14), (24, 33, 20), -1)
        cv2.rectangle(out, (14, h - 88), (w - 14, h - 14), status_color, 2)
        lbl = VIOLATION_LABELS_TR[evaluation.primary_violation]
        cv2.putText(
            out,
            f"Skor: {evaluation.score}/100  |  Durum: {lbl}",
            (28, h - 56),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.70,
            (248, 247, 245),
            2,
            cv2.LINE_AA,
        )
        cv2.putText(
            out,
            f"Burun-Omuz Dusus: %{evaluation.nose_shoulder_drop_ratio*100:.1f}  |  "
            f"Omuz Orani: {evaluation.shoulder_width_ratio:.2f}x  |  "
            f"Omuz Egim: {evaluation.shoulder_tilt_delta_deg:.1f} deg",
            (28, h - 26),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.55,
            (218, 204, 191),
            1,
            cv2.LINE_AA,
        )

    return out
