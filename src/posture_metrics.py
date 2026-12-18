"""
Ön cephe kamera görüntüsünden çıkarılan 33 vücut noktası üzerinden
3 duruş göstergesini hesaplayan ve karar veren saf NumPy modülü.

Tablo 4 (Planlama Raporu):
1. Burun–omuz mesafesi  -> Öne eğilme / kamburlaşma göstergesi
2. Omuz genişliği oranı -> Ekrana aşırı yaklaşma göstergesi
3. Omuz eğim açısı      -> Yana kaykılma göstergesi
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Dict, List, Optional, Sequence

import numpy as np


class ViolationType(str, Enum):
    NONE = "none"
    SLOUCHING = "slouching"          # Kamburlaşma / öne eğilme
    TOO_CLOSE = "too_close"          # Ekrana aşırı yaklaşma
    LATERAL_TILT = "lateral_tilt"    # Yana kaykılma
    STATIC_POSTURE = "static_posture"  # Uzun süre aynı duruşta kalma


VIOLATION_LABELS_TR: Dict[ViolationType, str] = {
    ViolationType.NONE: "Duruş Normal",
    ViolationType.SLOUCHING: "Kamburlaşma / Öne Eğilme",
    ViolationType.TOO_CLOSE: "Ekrana Aşırı Yaklaşma",
    ViolationType.LATERAL_TILT: "Yana Kaykılma",
    ViolationType.STATIC_POSTURE: "Uzun Süre Sabit Duruş",
}


MIN_VISIBILITY = 0.5  # MediaPipe görünürlük puanı bunun altındaysa nokta güvenilmez


@dataclass(frozen=True)
class Point2D:
    x: float  # [0, 1] normalize yatay koordinat
    y: float  # [0, 1] normalize dikey koordinat (aşağı doğru artar)
    visibility: float = 1.0


@dataclass(frozen=True)
class PoseKeypoints:
    """Duruş ölçümü için gerekli temel üst vücut noktaları."""

    nose: Point2D
    left_shoulder: Point2D
    right_shoulder: Point2D
    left_ear: Optional[Point2D] = None
    right_ear: Optional[Point2D] = None
    aspect_ratio: float = 16 / 9  # Kare genişliği / yüksekliği (açı hesabı için)

    @property
    def is_reliable(self) -> bool:
        return not self.unclear_parts

    @property
    def unclear_parts(self) -> List[str]:
        """Net görünmeyen ölçüm noktalarının Türkçe adları (boşsa kare güvenilirdir)."""
        parts = (
            ("yüzünüz", self.nose),
            ("sol omzunuz", self.left_shoulder),
            ("sağ omzunuz", self.right_shoulder),
        )
        return [name for name, pt in parts if pt.visibility < MIN_VISIBILITY]


def visibility_problem(kp: Optional[PoseKeypoints]) -> Optional[str]:
    """Karede ölçüm yapılamıyorsa kullanıcıya ne yapması gerektiğini söyleyen mesaj."""
    if kp is None:
        return (
            "Kişi algılanamadı. Kameranın karşısına oturun; yüzünüz ve iki omzunuz "
            "görüntüde olsun."
        )
    parts = kp.unclear_parts
    if not parts:
        return None
    names = parts[0] if len(parts) == 1 else ", ".join(parts[:-1]) + " ve " + parts[-1]
    return (
        f"{names[0].upper()}{names[1:]} net görünmüyor. Kameraya ortalanın, omuzlarınızın "
        "kadrajda olduğundan ve ortamın aydınlık olduğundan emin olun."
    )


@dataclass(frozen=True)
class RawPostureMetrics:
    nose_shoulder_dist: float  # Burun ile omuz orta noktası dikey mesafesi (>0: burun omuzların üstünde)
    shoulder_width: float      # Sağ-sol omuz Öklid mesafesi
    shoulder_tilt_deg: float   # Omuz çizgisinin yatayla yaptığı açı (derece)


@dataclass
class CalibrationProfile:
    baseline_nose_shoulder_dist: float
    baseline_shoulder_width: float
    baseline_shoulder_tilt_deg: float
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    profile_id: Optional[int] = None


@dataclass
class PostureEvaluation:
    timestamp: float
    raw: RawPostureMetrics
    nose_shoulder_drop_ratio: float    # Pozitif değer: omuz genişliğine göre burun-omuz mesafesi kısaldı
    shoulder_width_ratio: float        # 1.0 = referans; >1.14 = ekrana yaklaştı
    shoulder_tilt_delta_deg: float     # Referansa göre mutlak eğim farkı (derece)
    score: int                         # 0–100 arası anlık duruş skoru
    violations: List[ViolationType]
    primary_violation: ViolationType
    bad_posture_duration_sec: float
    static_duration_sec: float
    should_alert: bool
    alert_message: str
    recommended_region: str            # "boyun", "omuz", "bel", "genel"


def extract_raw_metrics(kp: PoseKeypoints) -> RawPostureMetrics:
    """Üç temel geometrik ölçütü NumPy ile hesaplar."""
    ls = np.array([kp.left_shoulder.x, kp.left_shoulder.y], dtype=float)
    rs = np.array([kp.right_shoulder.x, kp.right_shoulder.y], dtype=float)
    nose = np.array([kp.nose.x, kp.nose.y], dtype=float)

    shoulder_mid = 0.5 * (ls + rs)
    # Görüntü koordinatlarında y aşağı doğru artar; dik duruşta omuz y > burun y
    nose_shoulder_dist = float(max(0.0, shoulder_mid[1] - nose[1]))

    # Omuz çizgisinin yatayla yaptığı açı (sağ ve sol omuz yükseklik farkından).
    # x genişliğe, y yüksekliğe göre normalize olduğundan x en-boy oranıyla düzeltilir;
    # aksi halde 16:9 görüntüde gerçek 4° eğim 7° ölçülür.
    dx = abs(float(kp.left_shoulder.x - kp.right_shoulder.x)) * kp.aspect_ratio
    dy = float(kp.left_shoulder.y - kp.right_shoulder.y)
    shoulder_tilt_deg = math.degrees(math.atan2(dy, max(dx, 1e-6)))

    # Omuzlar arası gerçek mesafe, görüntü genişliğinin oranı olarak; eğilince yapay olarak uzamaz
    shoulder_width = math.hypot(dx, dy) / kp.aspect_ratio

    return RawPostureMetrics(
        nose_shoulder_dist=nose_shoulder_dist,
        shoulder_width=shoulder_width,
        shoulder_tilt_deg=shoulder_tilt_deg,
    )


class CalibrationCollector:
    """Kullanıcı dik otururken N kareden medyan tabanlı gürbüz kalibrasyon profili üretir."""

    def __init__(self, target_frames: int = 30, timeout_seconds: float = 15.0) -> None:
        self.target_frames = max(1, target_frames)
        self.timeout_seconds = timeout_seconds
        self._samples: List[RawPostureMetrics] = []
        self._started_at: Optional[float] = None
        self.last_problem: Optional[str] = None

    @property
    def progress(self) -> float:
        return min(1.0, len(self._samples) / self.target_frames)

    @property
    def is_complete(self) -> bool:
        return len(self._samples) >= self.target_frames

    def reset(self) -> None:
        self._samples.clear()
        self._started_at = None
        self.last_problem = None

    def start(self, timestamp: float) -> None:
        """Yeni kalibrasyonu başlatır; süre sayacı kamera kare vermese de buradan işler."""
        self.reset()
        self._started_at = timestamp

    def add_frame(self, kp: Optional[PoseKeypoints], timestamp: float) -> Optional[CalibrationProfile]:
        """Kameradan gelen her kareyi işler; ölçülemeyen karenin sebebini last_problem'e yazar."""
        if self._started_at is None:
            self._started_at = timestamp
        self.last_problem = visibility_problem(kp)
        if self.last_problem is not None:
            return None
        return self.add_sample(kp)

    def timed_out(self, timestamp: float) -> bool:
        """Kalibrasyon süresi içinde yeterli net kare toplanamadıysa True."""
        return (
            self._started_at is not None
            and not self.is_complete
            and timestamp - self._started_at >= self.timeout_seconds
        )

    def add_sample(self, kp: PoseKeypoints) -> Optional[CalibrationProfile]:
        if not kp.is_reliable:
            return None
        self._samples.append(extract_raw_metrics(kp))
        if self.is_complete:
            return self.build_profile()
        return None

    def build_profile(self) -> CalibrationProfile:
        if not self._samples:
            raise ValueError("Kalibrasyon için yeterli kare toplanmadı.")
        dists = np.array([s.nose_shoulder_dist for s in self._samples], dtype=float)
        widths = np.array([s.shoulder_width for s in self._samples], dtype=float)
        tilts = np.array([s.shoulder_tilt_deg for s in self._samples], dtype=float)
        return CalibrationProfile(
            baseline_nose_shoulder_dist=float(max(np.median(dists), 1e-4)),
            baseline_shoulder_width=float(max(np.median(widths), 1e-4)),
            baseline_shoulder_tilt_deg=float(np.median(tilts)),
        )


class PostureAnalyzer:
    """Kişisel kalibrasyon profiline göre gerçek zamanlı duruş değerlendiricisi."""

    def __init__(
        self,
        profile: CalibrationProfile,
        nose_shoulder_drop_threshold: float = 0.15,
        shoulder_width_increase_threshold: float = 0.14,
        shoulder_tilt_angle_threshold_deg: float = 7.0,
        bad_posture_grace_seconds: float = 8.0,
        alert_cooldown_seconds: float = 60.0,
        static_posture_minutes: int = 20,
    ) -> None:
        self.profile = profile
        self.nose_shoulder_drop_threshold = nose_shoulder_drop_threshold
        self.shoulder_width_increase_threshold = shoulder_width_increase_threshold
        self.shoulder_tilt_angle_threshold_deg = shoulder_tilt_angle_threshold_deg
        self.bad_posture_grace_seconds = bad_posture_grace_seconds
        self.alert_cooldown_seconds = alert_cooldown_seconds
        self.static_posture_minutes = static_posture_minutes

        self._bad_since: Optional[float] = None
        self._last_alert_time: Optional[float] = None
        self._static_since: Optional[float] = None
        self._last_anchor_raw: Optional[RawPostureMetrics] = None

    def update_profile(self, profile: CalibrationProfile) -> None:
        self.profile = profile
        self._bad_since = None
        self._static_since = None
        self._last_anchor_raw = None

    def evaluate(self, kp: PoseKeypoints, timestamp: float) -> PostureEvaluation:
        raw = extract_raw_metrics(kp)
        base = self.profile

        # 1. Omuz genişliği oranı
        width_ratio = raw.shoulder_width / max(base.baseline_shoulder_width, 1e-4)
        # 2. Burun-omuz mesafesi düşüş oranı. Ekrana yaklaşınca mesafe de büyüdüğü için
        #    omuz genişliğine bölünür; yoksa yaklaşma öne eğilmeyi gizler.
        dist_ratio = raw.nose_shoulder_dist / max(base.baseline_nose_shoulder_dist, 1e-4)
        drop_ratio = 1.0 - dist_ratio / max(width_ratio, 1e-4)
        # 3. Omuz eğim açısı farkı (mutlak derece)
        tilt_delta = abs(raw.shoulder_tilt_deg - base.baseline_shoulder_tilt_deg)

        violations: List[ViolationType] = []
        if drop_ratio >= self.nose_shoulder_drop_threshold:
            violations.append(ViolationType.SLOUCHING)
        if (width_ratio - 1.0) >= self.shoulder_width_increase_threshold:
            violations.append(ViolationType.TOO_CLOSE)
        if tilt_delta >= self.shoulder_tilt_angle_threshold_deg:
            violations.append(ViolationType.LATERAL_TILT)

        # 0–100 skor hesabı
        penalty = 0.0
        if drop_ratio > 0:
            penalty += min(45.0, (drop_ratio / max(self.nose_shoulder_drop_threshold, 1e-4)) * 28.0)
        if width_ratio > 1.0:
            penalty += min(35.0, ((width_ratio - 1.0) / max(self.shoulder_width_increase_threshold, 1e-4)) * 22.0)
        penalty += min(30.0, (tilt_delta / max(self.shoulder_tilt_angle_threshold_deg, 1e-4)) * 20.0)
        score = int(round(max(0.0, min(100.0, 100.0 - penalty))))

        # Kısa hareket filtresi (sapma süresi sayacı)
        if violations:
            if self._bad_since is None:
                self._bad_since = timestamp
            bad_duration = max(0.0, timestamp - self._bad_since)
        else:
            self._bad_since = None
            bad_duration = 0.0

        # Uzun süre aynı pozisyonda kalma (hareketsizlik) sayacı
        if self._last_anchor_raw is None:
            self._last_anchor_raw = raw
            self._static_since = timestamp
        else:
            moved = (
                abs(raw.nose_shoulder_dist - self._last_anchor_raw.nose_shoulder_dist) > 0.04
                or abs(raw.shoulder_width - self._last_anchor_raw.shoulder_width) > 0.04
                or abs(raw.shoulder_tilt_deg - self._last_anchor_raw.shoulder_tilt_deg) > 4.0
            )
            if moved:
                self._last_anchor_raw = raw
                self._static_since = timestamp
        static_duration = max(0.0, timestamp - (self._static_since or timestamp))

        static_threshold_sec = self.static_posture_minutes * 60.0
        if static_duration >= static_threshold_sec and ViolationType.STATIC_POSTURE not in violations:
            violations.append(ViolationType.STATIC_POSTURE)

        primary = violations[0] if violations else ViolationType.NONE

        # Uyarı kararı (cooldown ile spam engelleme)
        cooldown_ok = (
            self._last_alert_time is None
            or (timestamp - self._last_alert_time) >= self.alert_cooldown_seconds
        )
        should_alert = False
        alert_message = ""

        if cooldown_ok:
            if bad_duration >= self.bad_posture_grace_seconds and primary != ViolationType.NONE:
                should_alert = True
                alert_message = f"{VIOLATION_LABELS_TR[primary]} tespit edildi — lütfen dik oturun."
                self._last_alert_time = timestamp
            elif static_duration >= static_threshold_sec:
                should_alert = True
                alert_message = (
                    f"{self.static_posture_minutes} dakikadır aynı pozisyondasınız — kısa bir esneme molası verin."
                )
                self._last_alert_time = timestamp
                self._static_since = timestamp

        region_map = {
            ViolationType.SLOUCHING: "boyun",
            ViolationType.TOO_CLOSE: "boyun",
            ViolationType.LATERAL_TILT: "omuz",
            ViolationType.STATIC_POSTURE: "bel",
            ViolationType.NONE: "genel",
        }

        return PostureEvaluation(
            timestamp=timestamp,
            raw=raw,
            nose_shoulder_drop_ratio=round(drop_ratio, 4),
            shoulder_width_ratio=round(width_ratio, 4),
            shoulder_tilt_delta_deg=round(tilt_delta, 2),
            score=score,
            violations=violations,
            primary_violation=primary,
            bad_posture_duration_sec=round(bad_duration, 1),
            static_duration_sec=round(static_duration, 1),
            should_alert=should_alert,
            alert_message=alert_message,
            recommended_region=region_map[primary],
        )


def keypoints_from_mediapipe(landmarks: Sequence, aspect_ratio: float = 16 / 9) -> PoseKeypoints:
    """MediaPipe Pose 33 nokta listesinden gerekli üst vücut noktalarını seçer."""
    # MediaPipe indeksleri: 0=Burun, 7=Sol Kulak, 8=Sağ Kulak, 11=Sol Omuz, 12=Sağ Omuz
    def _pt(idx: int) -> Point2D:
        lm = landmarks[idx]
        return Point2D(x=float(lm.x), y=float(lm.y), visibility=float(getattr(lm, "visibility", 1.0)))

    return PoseKeypoints(
        nose=_pt(0),
        left_ear=_pt(7),
        right_ear=_pt(8),
        left_shoulder=_pt(11),
        right_shoulder=_pt(12),
        aspect_ratio=aspect_ratio,
    )
