"""Uygulama yapılandırma sabitleri, varsayılan eşikler ve paketleme yardımcıları."""

from __future__ import annotations

import locale
import os
import sys
from dataclasses import dataclass, field
from pathlib import Path


def ensure_c_numeric_locale() -> None:
    """
    Türkçe sistem dilinde (tr_TR) ondalık ayracı ',' olduğunda PyQt6 + MediaPipe
    C++ protobuf ayrıştırıcısının ('0.5' float sabitleri) hata vermesini kalıcı olarak önler.
    """
    os.environ["LC_NUMERIC"] = "C"
    try:
        locale.setlocale(locale.LC_NUMERIC, "C")
    except locale.Error:
        pass


def resource_path(relative_path: str | Path) -> Path:
    """
    Geliştirme ortamında proje kök dizinini, PyInstaller ile paketlenmiş (.exe)
    ortamda ise sys._MEIPASS dizinini baz alarak kaynak dosya yolunu döndürür.
    """
    meipass = getattr(sys, "_MEIPASS", None)
    base_dir = Path(meipass) if meipass else Path(__file__).resolve().parent.parent
    return base_dir / Path(relative_path)


def default_db_path(platform_override: str | None = None) -> Path:
    """
    Salt-okunur dizinlerden (ör. Program Files veya Masaüstü kısayolu) çalışırken
    yazma hatası almamak için işletim sistemine uygun kullanıcı veri dizinini döndürür:
      - Windows: %LOCALAPPDATA%\\ErgonomiAsistani\\ergonomi.db
      - macOS:   ~/Library/Application Support/ErgonomiAsistani/ergonomi.db
      - Linux:   $XDG_DATA_HOME/ergonomi_asistani/ergonomi.db (~/.local/share/...)
    """
    plat = platform_override or sys.platform
    if plat.startswith("win"):
        local_app_data = os.environ.get("LOCALAPPDATA")
        base = (
            Path(local_app_data)
            if local_app_data
            else (Path.home() / "AppData" / "Local")
        )
        return base / "ErgonomiAsistani" / "ergonomi.db"

    if plat == "darwin":
        return Path.home() / "Library" / "Application Support" / "ErgonomiAsistani" / "ergonomi.db"

    xdg_data = os.environ.get("XDG_DATA_HOME")
    base = Path(xdg_data) if xdg_data else (Path.home() / ".local" / "share")
    return base / "ergonomi_asistani" / "ergonomi.db"


@dataclass
class AppConfig:
    # Yerel SQLite veri tabanı (yalnızca sayısal özetler; ham kareler ASLA yazılmaz)
    db_path: Path = field(default_factory=default_db_path)

    # Kamera yakalama ve CPU optimizasyon parametreleri
    camera_index: int = 0
    frame_width: int = 640
    frame_height: int = 480
    target_fps: int = 15
    inference_width: int = 320       # MediaPipe öncesi hafif giriş genişliği (en-boy korunur)
    opencv_num_threads: int = 2      # Çekirdek çakışması (oversubscription) kaynaklı takılmayı önler

    # Adaptif çıkarım (inference) ve önizleme FPS kademeleri
    preview_fps: float = 15.0                # Kamera önizleme akıcılığı
    calibration_inference_fps: float = 14.0  # Kalibrasyon sırasında hızlı toplama (~12–15 FPS)
    active_inference_fps: float = 6.0        # Normal izleme / ihlal veya belirgin hareket (~5–8 FPS)
    eco_inference_fps: float = 2.5           # Duruş kararlı ve iyiyken ekonomik hız (~2–3 FPS)
    background_inference_fps: float = 1.5    # Simge durumunda / sistem tepsisinde (~1–2 FPS)
    eco_stable_seconds: float = 6.0          # İhlalsiz + düşük hareketli süre sonunda eko moda geçiş

    # Hafif hareket algılama + zorunlu kalp atışı (yavaş kamburlaşmayı kaçırmamak için)
    motion_detection_enabled: bool = True
    motion_diff_threshold: float = 2.5       # 64x48 gri kare ortalama piksel farkı eşiği (0–255)
    heartbeat_interval_seconds: float = 1.75 # Hareketsiz görünse bile en geç bu sürede zorunlu çıkarım

    # Kalibrasyon kare sayısı
    calibration_frames: int = 30
    # Bu süre içinde yeterli net kare toplanamazsa kalibrasyon durur ve sebebi gösterilir
    calibration_timeout_seconds: float = 15.0

    # Tablo 4: 3 duruş göstergesi sapma eşikleri
    nose_shoulder_drop_threshold: float = 0.15       # %15+ dikey düşüş -> kamburlaşma / öne eğilme
    shoulder_width_increase_threshold: float = 0.14  # %14+ genişlik artışı -> ekrana aşırı yaklaşma
    shoulder_tilt_angle_threshold_deg: float = 7.0   # >= 7° omuz eğimi -> yana kaykılma

    # Uyarı zamanlaması (Planlama Raporu A.4 & Anket B.2.4)
    bad_posture_grace_seconds: float = 8.0           # Kısa hareketler uyarı oluşturmaz
    alert_cooldown_seconds: float = 60.0             # Tekrarlayan uyarılar arası bekleme
    static_posture_minutes: int = 20                 # Anket en popüler tercih: 20 dk (10/20/30/60)

    # Uyarı tercihi: "visual", "audio", "both" (Anket: %83,3 ekran bildirimi dahil)
    alert_mode: str = "both"

    # Gizlilik: True ise canlı kamera arka planı gizlenir, yalnızca iskelet gösterilir
    hide_camera_preview: bool = False

    # Görünüm: "sistem" (işletim sistemini izle), "acik" veya "koyu"
    theme: str = "sistem"

    # SQLite özet log aralığı (saniye) — 60 sn = 8 saatte ~480 kayıt (A.2.4)
    log_interval_seconds: float = 60.0
