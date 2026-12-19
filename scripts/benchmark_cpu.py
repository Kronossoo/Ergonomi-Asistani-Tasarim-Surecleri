#!/usr/bin/env python3
"""
Önceki (30 FPS 1280x720 tam çıkarım + önbelleksiz Pillow + SmoothTransformation) ile
Yeni Optimize Mimari (640x480 yakalama, 320px MediaPipe, önbellekli HUD, FastTransformation,
Adaptif FPS + Hareket Geçidi) arasındaki gerçek CPU süresi ve yükü karşılaştırması.

Kullanım:
    python3 scripts/benchmark_cpu.py
"""

from __future__ import annotations

import os
from pathlib import Path
import sys
import time

os.environ.setdefault("MPLCONFIGDIR", "/tmp/mpl")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import cv2
import mediapipe as mp
import numpy as np
from PIL import Image, ImageDraw
from PyQt6.QtCore import QSize, Qt
from PyQt6.QtGui import QImage, QPixmap
from PyQt6.QtWidgets import QApplication

from src.config import ensure_c_numeric_locale
from src.pose_detector import (
    MediaPipePoseDetector,
    configure_opencv_threads,
    draw_posture_overlay,
)
from src.posture_metrics import (
    CalibrationProfile,
    Point2D,
    PoseKeypoints,
    PostureAnalyzer,
)
from src.text_overlay import _load_font, clear_overlay_caches


def _uncached_pil_draw_text(frame: np.ndarray, text: str, org: tuple[int, int], size: int, color, bold: bool = False) -> None:
    """Önceki mimarideki önbelleksiz kare-başı Pillow metin çizimi."""
    font = _load_font(size, bold)
    left, top, right, bottom = font.getbbox(text, anchor="ls")
    h, w = frame.shape[:2]
    x0, y0 = max(0, org[0] + int(left)), max(0, org[1] + int(top))
    x1, y1 = min(w, org[0] + int(right) + 1), min(h, org[1] + int(bottom) + 1)
    if x0 >= x1 or y0 >= y1:
        return
    region = Image.fromarray(np.ascontiguousarray(frame[y0:y1, x0:x1]))
    ImageDraw.Draw(region).text((org[0] - x0, org[1] - y0), text, font=font, fill=color, anchor="ls")
    frame[y0:y1, x0:x1] = np.asarray(region)


def _synthetic_person_frame(width: int, height: int, shift_px: int = 0) -> np.ndarray:
    frame = np.full((height, width, 3), (225, 228, 232), dtype=np.uint8)
    cx = width // 2 + shift_px
    head_y = int(height * 0.28)
    sh_y = int(height * 0.56)
    cv2.circle(frame, (cx, head_y), int(height * 0.09), (140, 160, 190), -1)
    cv2.ellipse(frame, (cx, int(height * 0.78)), (int(width * 0.22), int(height * 0.28)), 0, 180, 360, (70, 90, 120), -1)
    cv2.line(frame, (cx - int(width * 0.16), sh_y), (cx + int(width * 0.16), sh_y), (60, 80, 110), 12)
    return frame


def main() -> None:
    ensure_c_numeric_locale()
    app = QApplication.instance() or QApplication([])
    target_view = QSize(720, 500)
    n_cores = os.cpu_count() or 1

    kp = PoseKeypoints(
        nose=Point2D(0.50, 0.30, 0.99),
        left_shoulder=Point2D(0.34, 0.56, 0.99),
        right_shoulder=Point2D(0.66, 0.56, 0.99),
        aspect_ratio=4.0 / 3.0,
    )
    profile = CalibrationProfile(0.26, 0.32 * (4.0 / 3.0), 0.0)
    ev = PostureAnalyzer(profile).evaluate(kp, timestamp=1.0)

    pose = mp.solutions.pose.Pose(
        static_image_mode=False,
        model_complexity=0,
        smooth_landmarks=True,
        min_detection_confidence=0.5,
        min_tracking_confidence=0.5,
    )

    frame_720 = _synthetic_person_frame(1280, 720)
    frame_480 = _synthetic_person_frame(640, 480)

    # Isınma (warm-up)
    for _ in range(5):
        pose.process(cv2.cvtColor(frame_480, cv2.COLOR_BGR2RGB))

    iters = 40

    # --- 1) ÖNCEKİ MİMARİ: 1280x720 tam kare çıkarım + önbelleksiz Pillow + SmoothTransformation ---
    t_wall0 = time.perf_counter()
    t_cpu0 = time.process_time()
    inf_old_ms_list = []
    ui_old_ms_list = []

    for i in range(iters):
        t0 = time.perf_counter()
        flipped = cv2.flip(frame_720, 1)
        rgb = cv2.cvtColor(flipped, cv2.COLOR_BGR2RGB)
        pose.process(rgb)
        t1 = time.perf_counter()

        out = flipped.copy()
        cv2.rectangle(out, (14, 720 - 88), (1280 - 14, 720 - 14), (24, 33, 20), -1)
        _uncached_pil_draw_text(out, "Skor: 100/100  |  Durum: Duruş Normal", (28, 720 - 56), 20, (248, 247, 245), bold=True)
        _uncached_pil_draw_text(
            out,
            "Burun-Omuz Düşüşü: %0.0  |  Omuz Oranı: 1.00x  |  Omuz Eğimi: 0.0°",
            (28, 720 - 26),
            15,
            (218, 204, 191),
        )
        disp_rgb = cv2.cvtColor(out, cv2.COLOR_BGR2RGB)
        qimg = QImage(disp_rgb.data, 1280, 720, 3 * 1280, QImage.Format.Format_RGB888)
        _ = QPixmap.fromImage(qimg).scaled(
            target_view, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation
        )
        t2 = time.perf_counter()
        inf_old_ms_list.append((t1 - t0) * 1000.0)
        ui_old_ms_list.append((t2 - t1) * 1000.0)

    old_cpu_per_frame_ms = ((time.process_time() - t_cpu0) / iters) * 1000.0
    old_wall_per_frame_ms = ((time.perf_counter() - t_wall0) / iters) * 1000.0

    # --- 2) YENİ MİMARİ: 640x480 yakalama, 320x240 çıkarım (writeable=False), önbellekli HUD, FastTransformation ---
    configure_opencv_threads(2)
    clear_overlay_caches()
    det = MediaPipePoseDetector(width=640, height=480, inference_width=320, motion_detection_enabled=False)
    det._pose = pose

    inf_new_ms_list = []
    ui_new_ms_list = []

    t_wall1 = time.perf_counter()
    t_cpu1 = time.process_time()
    for i in range(iters):
        t0 = time.perf_counter()
        flipped = cv2.flip(frame_480, 1)
        det.infer_keypoints(flipped, now=float(i), force=True, already_mirrored=True)
        t1 = time.perf_counter()

        rendered = draw_posture_overlay(flipped, kp, ev, hide_background=False)
        disp_rgb = cv2.cvtColor(rendered, cv2.COLOR_BGR2RGB)
        h, w, ch = disp_rgb.shape
        qimg = QImage(disp_rgb.data, w, h, ch * w, QImage.Format.Format_RGB888)
        _ = QPixmap.fromImage(qimg).scaled(
            target_view, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.FastTransformation
        )
        t2 = time.perf_counter()
        inf_new_ms_list.append((t1 - t0) * 1000.0)
        ui_new_ms_list.append((t2 - t1) * 1000.0)

    new_full_cpu_ms = ((time.process_time() - t_cpu1) / iters) * 1000.0
    new_inf_ms = float(np.mean(inf_new_ms_list))
    new_ui_ms = float(np.mean(ui_new_ms_list))

    # Ara önizleme karesi (MediaPipe çalışmaz, yalnızca önbellekli HUD + FastTransformation)
    t_cpu_prev = time.process_time()
    for _ in range(iters):
        flipped = cv2.flip(frame_480, 1)
        rendered = draw_posture_overlay(flipped, kp, ev, hide_background=False)
        disp_rgb = cv2.cvtColor(rendered, cv2.COLOR_BGR2RGB)
        h, w, ch = disp_rgb.shape
        qimg = QImage(disp_rgb.data, w, h, ch * w, QImage.Format.Format_RGB888)
        _ = QPixmap.fromImage(qimg).scaled(
            target_view, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.FastTransformation
        )
    preview_only_cpu_ms = ((time.process_time() - t_cpu_prev) / iters) * 1000.0

    pose.close()

    # Saniye başına toplam CPU çekirdek süresi (ms CPU / saniye) -> %100 = 1 tam çekirdek
    old_30fps_cpu_pct = (30.0 * old_cpu_per_frame_ms) / 10.0  # (ms / 1000) * 100
    # Yeni Aktif Mod: 15 FPS çizim + 6 FPS çıkarım -> 6 tam kare + 9 ara önizleme karesi
    new_active_cpu_pct = (6.0 * new_full_cpu_ms + 9.0 * preview_only_cpu_ms) / 10.0
    # Yeni Eko Mod (duruş iyi & hafif hareketli): 15 FPS çizim + 2.5 FPS çıkarım
    new_eco_cpu_pct = (2.5 * new_full_cpu_ms + 12.5 * preview_only_cpu_ms) / 10.0
    # Yeni Eko + Tam Hareketsiz (Kalp atışı 1.75 sn -> ~0.57 FPS çıkarım + 15 FPS önizleme)
    new_still_cpu_pct = (0.57 * new_full_cpu_ms + 14.43 * preview_only_cpu_ms) / 10.0
    # Yeni Arka Plan / Sistem Tepsisi (1.5 FPS çıkarım, 0 çizim)
    new_bg_cpu_pct = (1.5 * (new_full_cpu_ms - preview_only_cpu_ms)) / 10.0

    print("=" * 76)
    print(f"POSTÜR ERGONOMİSİ ASİSTANI — CPU PERFORMANS KARŞILAŞTIRMASI ({n_cores} mantıksal çekirdek)")
    print("=" * 76)
    print(f"Önceki Kare Başına Süre (1280x720): Çıkarım={np.mean(inf_old_ms_list):.2f} ms | "
          f"Arayüz/HUD={np.mean(ui_old_ms_list):.2f} ms | Toplam Wall={old_wall_per_frame_ms:.2f} ms | CPU={old_cpu_per_frame_ms:.2f} ms")
    print(f"Yeni   Kare Başına Süre (640->320): Çıkarım={new_inf_ms:.2f} ms | "
          f"Arayüz/HUD={new_ui_ms:.2f} ms | Tam Kare CPU={new_full_cpu_ms:.2f} ms | Ara Kare CPU={preview_only_cpu_ms:.2f} ms")
    print("-" * 76)
    print("Saniye Başına Tek Çekirdek Eşdeğeri CPU Yükü (%100 = 1 tam CPU çekirdeği):")
    print(f"  • Önceki Mimari (Sabit 30 FPS tam çıkarım + çizim) : %{old_30fps_cpu_pct:6.1f}  (Toplam sistem: %{old_30fps_cpu_pct/n_cores:5.1f})")
    print(f"  • Yeni — Aktif İzleme (15 FPS önizleme, 6 FPS MP)  : %{new_active_cpu_pct:6.1f}  (Toplam sistem: %{new_active_cpu_pct/n_cores:5.1f})  [-%{(1 - new_active_cpu_pct/old_30fps_cpu_pct)*100:.1f}]")
    print(f"  • Yeni — Eko Mod (15 FPS önizleme, 2.5 FPS MP)     : %{new_eco_cpu_pct:6.1f}  (Toplam sistem: %{new_eco_cpu_pct/n_cores:5.1f})  [-%{(1 - new_eco_cpu_pct/old_30fps_cpu_pct)*100:.1f}]")
    print(f"  • Yeni — Hareketsiz / Kalp Atışı (1.75 sn MP)      : %{new_still_cpu_pct:6.1f}  (Toplam sistem: %{new_still_cpu_pct/n_cores:5.1f})  [-%{(1 - new_still_cpu_pct/old_30fps_cpu_pct)*100:.1f}]")
    print(f"  • Yeni — Arka Plan / Sistem Tepsisi (1.5 FPS, 0 UI): %{new_bg_cpu_pct:6.1f}  (Toplam sistem: %{new_bg_cpu_pct/n_cores:5.1f})  [-%{(1 - new_bg_cpu_pct/old_30fps_cpu_pct)*100:.1f}]")
    print("=" * 76)


if __name__ == "__main__":
    main()
