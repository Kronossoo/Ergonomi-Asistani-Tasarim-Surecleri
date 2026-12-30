#!/usr/bin/env python3
"""
Yapay Zekâ Destekli Postür Ergonomisi Asistanı — Giriş Noktası.

Kullanım:
    # Masaüstü GUI (PyQt6 + MediaPipe + OpenCV):
    python3 -m src.main

    # Kamerasız demo GUI:
    python3 -m src.main --demo

    # Terminal / başsız doğrulama modu (PyQt6 veya kamera olmadan çalışır):
    python3 -m src.main --demo --headless --duration 12
"""

from __future__ import annotations

import argparse
import os
import sys
import tempfile
import time
from pathlib import Path
from typing import Iterable

# Doğrudan `python src/main.py` ile çalıştırıldığında proje kökünü sys.path'e ekle
if __package__ in (None, "") and not getattr(sys, "frozen", False):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# Salt-okunur $HOME/.config ortamlarında Matplotlib önbellek uyarısını önle
os.environ.setdefault("MPLCONFIGDIR", str(Path(tempfile.gettempdir()) / "ergonomi_mplconfig"))


def _configure_cpu_thread_env(default_threads: str = "2") -> None:
    """
    NumPy (OpenBLAS/MKL), OpenMP, OpenCV ve MediaPipe TFLite XNNPACK arasında
    Windows/Linux üzerinde çekirdek çakışmasını (thread oversubscription) önlemek için
    ağır kütüphaneler import edilmeden önce güvenli varsayılan thread sınırı tanımlar.
    Kullanıcı dışarıdan ortam değişkeni verdiyse üzerine yazmaz.
    """
    for var in (
        "OMP_NUM_THREADS",
        "OPENBLAS_NUM_THREADS",
        "MKL_NUM_THREADS",
        "NUMEXPR_NUM_THREADS",
    ):
        os.environ.setdefault(var, default_threads)


_configure_cpu_thread_env("2")


def _ensure_stdio_streams() -> None:
    """
    PyInstaller --windowed (console=False) ile derlenen Windows .exe dosyalarında
    sys.stdout ve sys.stderr None olur. argparse / print çağrılarının çökmesini önler.
    Çıktı, sistem diline (ör. cp1254) bağlı kalmadan Türkçe karakterler için UTF-8 yapılır.
    """
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w", encoding="utf-8")
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w", encoding="utf-8")
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")


_ensure_stdio_streams()

from src.config import AppConfig, default_db_path, ensure_c_numeric_locale  # noqa: E402

# Başlangıçta Türkçe locale (',') kaynaklı MediaPipe protobuf ayrıştırma hatasını önle
ensure_c_numeric_locale()

from src.database import LocalDatabase  # noqa: E402
from src.exercises import get_exercises_for_region  # noqa: E402
from src.logger import setup_logger  # noqa: E402
from src.notifier import LocalNotifier  # noqa: E402
from src.pose_detector import (  # noqa: E402
    MediaPipePoseDetector,
    SyntheticDemoDetector,
    configure_opencv_threads,
)
from src.posture_metrics import (  # noqa: E402
    CalibrationCollector,
    PostureAnalyzer,
    VIOLATION_LABELS_TR,
)


def run_headless(config: AppConfig, demo_mode: bool, duration_sec: float) -> None:
    ensure_c_numeric_locale()
    configure_opencv_threads(config.opencv_num_threads)
    logger = setup_logger(config.db_path.parent)
    logger.info("Bassiz mod baslatildi (demo=%s)", demo_mode)
    db = LocalDatabase(config.db_path)
    db.set_kvkk_consent(True)
    notifier = LocalNotifier(alert_mode=config.alert_mode)

    detector = (
        SyntheticDemoDetector(config.frame_width, config.frame_height)
        if demo_mode
        else MediaPipePoseDetector(
            camera_index=config.camera_index,
            width=config.frame_width,
            height=config.frame_height,
            target_fps=config.target_fps,
            inference_width=config.inference_width,
            opencv_threads=config.opencv_num_threads,
            motion_detection_enabled=config.motion_detection_enabled,
            motion_diff_threshold=config.motion_diff_threshold,
            heartbeat_interval_seconds=config.heartbeat_interval_seconds,
        )
    )
    detector.start()

    calibrator = CalibrationCollector(target_frames=min(10, config.calibration_frames))
    analyzer: PostureAnalyzer | None = None
    t0 = time.monotonic()
    last_print = 0.0

    print(f"[BAŞLADI] Postür Ergonomisi Asistanı ({'DEMO' if demo_mode else 'KAMERA'} / Başsız Mod)")
    print("[KALİBRASYON] Referans dik duruş toplanıyor...")

    try:
        while (time.monotonic() - t0) < duration_sec:
            _, kp = detector.read()
            now = time.time()
            if kp is None or not kp.is_reliable:
                time.sleep(0.05)
                continue

            if analyzer is None:
                profile = calibrator.add_sample(kp)
                if profile is not None:
                    db.save_calibration(profile)
                    analyzer = PostureAnalyzer(
                        profile=profile,
                        nose_shoulder_drop_threshold=config.nose_shoulder_drop_threshold,
                        shoulder_width_increase_threshold=config.shoulder_width_increase_threshold,
                        shoulder_tilt_angle_threshold_deg=config.shoulder_tilt_angle_threshold_deg,
                        bad_posture_grace_seconds=2.5 if demo_mode else config.bad_posture_grace_seconds,
                        alert_cooldown_seconds=6.0 if demo_mode else config.alert_cooldown_seconds,
                        static_posture_minutes=config.static_posture_minutes,
                    )
                    print(
                        f"[KALİBRASYON TAMAM] burun-omuz={profile.baseline_nose_shoulder_dist:.3f}, "
                        f"omuz-genislik={profile.baseline_shoulder_width:.3f}, "
                        f"egim={profile.baseline_shoulder_tilt_deg:.1f}°"
                    )
            else:
                ev = analyzer.evaluate(kp, now)
                if ev.should_alert:
                    ex = get_exercises_for_region(ev.recommended_region)[0]
                    notifier.notify("Duruş Uyarısı", f"{ev.alert_message} Öneri: {ex.title}")
                    db.log_evaluation(ev)
                elif (time.monotonic() - last_print) >= 2.0:
                    last_print = time.monotonic()
                    db.log_evaluation(ev)
                    print(
                        f"  Skor={ev.score:3d}/100 | {VIOLATION_LABELS_TR[ev.primary_violation]:26s} | "
                        f"Düşüş=%{ev.nose_shoulder_drop_ratio*100:4.1f} | "
                        f"Oran={ev.shoulder_width_ratio:.2f}x | Eğim={ev.shoulder_tilt_delta_deg:4.1f}°"
                    )
            time.sleep(0.08)
    finally:
        detector.release()
        summary = db.get_daily_summary()
        db.close()
        print(
            f"[ÖZET] Tarih={summary['tarih']} | Kayıt={summary['kayit_sayisi']} | "
            f"Ort.Skor={summary['ortalama_skor']}/100 | İhlal={summary['ihlal_sayisi']} | "
            f"Uyarı={summary['toplam_uyari']}"
        )


def run_gui(config: AppConfig, demo_mode: bool, cli_overrides: Iterable[str] = ()) -> None:
    try:
        from PyQt6.QtWidgets import QApplication, QMessageBox
    except ImportError:
        print(
            "PyQt6 kurulu değil. Masaüstü arayüzü için kurun: pip install -r requirements.txt\n"
            "Terminal demo modu için: python3 -m src.main --demo --headless",
            file=sys.stderr,
        )
        sys.exit(1)

    # Windows görev çubuğu ikon gruplaması için AppUserModelID tanımla
    if sys.platform.startswith("win"):
        try:
            import ctypes

            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
                "esogu.tasarim.ergonomi_asistani.1"
            )
        except Exception:
            pass

    app = QApplication(sys.argv)
    # QApplication başlatıldığında işletim sistemi yerel ayarlarını (tr_TR) yeniden yüklediği için
    # MediaPipe C++ protobuf ayrıştırıcısı için LC_NUMERIC='C' değerini hemen geri sabitle!
    ensure_c_numeric_locale()

    try:
        from src.ui.main_window import MainWindow

        win = MainWindow(config=config, demo_mode=demo_mode, cli_overrides=cli_overrides)
        win.show()
        sys.exit(app.exec())
    except Exception as exc:
        setup_logger(config.db_path.parent).error("GUI baslatma hatasi: %s", type(exc).__name__)
        QMessageBox.critical(
            None,
            "Uygulama Başlatma Hatası",
            f"Uygulama başlatılırken beklenmedik bir hata oluştu:\n\n{exc}",
        )
        sys.exit(1)


def main() -> None:
    ensure_c_numeric_locale()
    configure_opencv_threads(2)
    parser = argparse.ArgumentParser(description="Yapay Zekâ Destekli Postür Ergonomisi Asistanı")
    parser.add_argument("--demo", action="store_true", help="Kamera yerine yerleşik sentetik duruş simülatörüyle çalıştır")
    parser.add_argument("--headless", action="store_true", help="GUI olmadan terminal modunda çalıştır")
    parser.add_argument("--duration", type=float, default=14.0, help="Başsız mod çalışma süresi (saniye)")
    parser.add_argument("--camera", type=int, default=None,
                        help="OpenCV kamera indeksi — verilmezse kayıtlı tercih kullanılır")
    parser.add_argument("--db", type=Path, default=default_db_path(), help="Yerel SQLite dosya yolu")
    parser.add_argument("--interval", type=int, choices=[10, 20, 30, 60], default=None,
                        help="Sabit duruş uyarı aralığı (dk) — verilmezse kayıtlı tercih kullanılır")
    parser.add_argument("--alert-mode", choices=["both", "visual", "audio"], default=None,
                        help="Uyarı kanalı — verilmezse kayıtlı tercih kullanılır")
    args = parser.parse_args()

    # Yalnızca açıkça verilen bayraklar kayıtlı tercihin yerine geçer
    overrides = set()
    cfg = AppConfig(db_path=args.db)
    if args.camera is not None:
        cfg.camera_index = args.camera
        overrides.add("camera_index")
    if args.interval is not None:
        cfg.static_posture_minutes = args.interval
        overrides.add("static_posture_minutes")
    if args.alert_mode is not None:
        cfg.alert_mode = args.alert_mode
        overrides.add("alert_mode")

    if args.headless:
        run_headless(cfg, demo_mode=args.demo, duration_sec=args.duration)
    else:
        run_gui(cfg, demo_mode=args.demo, cli_overrides=overrides)


if __name__ == "__main__":
    main()
