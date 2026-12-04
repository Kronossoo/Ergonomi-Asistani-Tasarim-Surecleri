"""İşlem 3: Poz kestirimi (OpenCV + MediaPipe).

Kameradan alınan kare yalnızca RAM'de işlenir; diske yazılmaz ve ağ üzerinden
gönderilmez (İG-07). Bu modül görüntüden 33 vücut noktasını çıkarır ve
``metrics`` modülünün kullandığı ``Nokta`` listesine dönüştürür.

İki MediaPipe arayüzü desteklenir:
- Eski ``mp.solutions.pose`` (mediapipe ≤ 0.10.14 sürümlerinde bulunur, model gömülüdür).
- Yeni ``PoseLandmarker`` (Tasks API). Model dosyası (~5 MB) ilk çalıştırmada bir kez
  indirilir ve yerel veri klasöründe saklanır. Bu indirme dışında uygulama ağ kullanmaz.
"""

from __future__ import annotations

import time
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional

from .config import KAMERA, Kamera, veri_klasoru
from .metrics import Nokta

MODEL_URL = ("https://storage.googleapis.com/mediapipe-models/pose_landmarker/"
             "pose_landmarker_lite/float16/latest/pose_landmarker_lite.task")
MODEL_ADI = "pose_landmarker_lite.task"


class KameraHatasi(RuntimeError):
    pass


class ModelHatasi(RuntimeError):
    pass


@dataclass
class KareSonucu:
    noktalar: Optional[List[Nokta]]  # Kişi bulunamazsa None
    en_boy: float                    # Görüntü genişlik / yükseklik oranı
    kare: "object"                   # Önizleme için BGR kare (numpy dizisi); kaydedilmez


def model_yolu() -> Path:
    """Tasks API modelinin yolunu döndürür; yoksa bir kez indirir."""
    klasor = veri_klasoru() / "modeller"
    klasor.mkdir(parents=True, exist_ok=True)
    yol = klasor / MODEL_ADI
    if yol.exists() and yol.stat().st_size > 0:
        return yol
    gecici = yol.with_suffix(".indiriliyor")
    try:
        urllib.request.urlretrieve(MODEL_URL, gecici)
        gecici.replace(yol)
    except OSError as e:
        gecici.unlink(missing_ok=True)
        raise ModelHatasi(
            f"Poz modeli indirilemedi ({e}). İnternet bağlantınızı kontrol edin ya da "
            f"{MODEL_URL} dosyasını indirip {yol} konumuna kopyalayın.") from e
    return yol


class _EskiArayuz:
    def __init__(self, karmasiklik: int):
        import mediapipe as mp

        # model_complexity=0: dizüstü bilgisayarlarda ≥15 FPS hedefi için en hafif model.
        self._pose = mp.solutions.pose.Pose(
            static_image_mode=False, model_complexity=karmasiklik, smooth_landmarks=True,
            min_detection_confidence=0.5, min_tracking_confidence=0.5)

    def bul(self, rgb) -> Optional[List[Nokta]]:
        sonuc = self._pose.process(rgb)
        if sonuc.pose_landmarks is None:
            return None
        return [Nokta(lm.x, lm.y, lm.visibility) for lm in sonuc.pose_landmarks.landmark]

    def kapat(self) -> None:
        self._pose.close()


class _TasksArayuzu:
    def __init__(self):
        import mediapipe as mp
        from mediapipe.tasks import python as mp_python
        from mediapipe.tasks.python import vision

        self._mp = mp
        secenekler = vision.PoseLandmarkerOptions(
            base_options=mp_python.BaseOptions(model_asset_path=str(model_yolu())),
            running_mode=vision.RunningMode.VIDEO, num_poses=1,
            min_pose_detection_confidence=0.5, min_pose_presence_confidence=0.5,
            min_tracking_confidence=0.5)
        self._landmarker = vision.PoseLandmarker.create_from_options(secenekler)
        self._son_ms = 0

    def bul(self, rgb) -> Optional[List[Nokta]]:
        goruntu = self._mp.Image(image_format=self._mp.ImageFormat.SRGB, data=rgb)
        # VIDEO modunda zaman damgası kesin artan olmalı.
        ms = max(int(time.monotonic() * 1000), self._son_ms + 1)
        self._son_ms = ms
        sonuc = self._landmarker.detect_for_video(goruntu, ms)
        if not sonuc.pose_landmarks:
            return None
        return [Nokta(lm.x, lm.y, lm.visibility if lm.visibility is not None else 1.0)
                for lm in sonuc.pose_landmarks[0]]

    def kapat(self) -> None:
        self._landmarker.close()


class PozKestirici:
    """Kamerayı açar, kare okur ve MediaPipe ile vücut noktalarını bulur."""

    def __init__(self, kamera: Kamera = KAMERA, model_karmasikligi: int = 0):
        import cv2
        import mediapipe as mp

        self._cv2 = cv2
        self._model = (_EskiArayuz(model_karmasikligi) if hasattr(mp, "solutions")
                       else _TasksArayuzu())
        self._cap = cv2.VideoCapture(kamera.indeks)
        if not self._cap.isOpened():
            self._model.kapat()
            raise KameraHatasi("Kamera açılamadı. Başka bir uygulamanın kamerayı kullanmadığından emin olun.")
        self._cap.set(cv2.CAP_PROP_FRAME_WIDTH, kamera.genislik)
        self._cap.set(cv2.CAP_PROP_FRAME_HEIGHT, kamera.yukseklik)

    def oku(self) -> Optional[KareSonucu]:
        ok, kare = self._cap.read()
        if not ok or kare is None:
            return None
        yukseklik, genislik = kare.shape[:2]
        rgb = self._cv2.cvtColor(kare, self._cv2.COLOR_BGR2RGB)
        return KareSonucu(noktalar=self._model.bul(rgb), en_boy=genislik / yukseklik, kare=kare)

    def kapat(self) -> None:
        try:
            self._model.kapat()
        finally:
            self._cap.release()

    def __enter__(self) -> "PozKestirici":
        return self

    def __exit__(self, *_exc) -> None:
        self.kapat()


def iskelet_ciz(kare, noktalar: Optional[List[Nokta]]) -> None:
    """Önizleme için burun ve omuz noktalarını kare üzerine çizer (yerinde)."""
    import cv2

    if not noktalar or len(noktalar) < 13:
        return
    y, x = kare.shape[:2]
    pts = {i: (int(noktalar[i].x * x), int(noktalar[i].y * y)) for i in (0, 11, 12)}
    cv2.line(kare, pts[11], pts[12], (80, 200, 120), 3)
    orta = ((pts[11][0] + pts[12][0]) // 2, (pts[11][1] + pts[12][1]) // 2)
    cv2.line(kare, pts[0], orta, (80, 200, 120), 2)
    for p in pts.values():
        cv2.circle(kare, p, 6, (40, 120, 240), -1)
