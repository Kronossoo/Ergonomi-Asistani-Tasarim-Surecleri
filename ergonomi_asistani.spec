# -*- mode: python ; coding: utf-8 -*-
"""
Yapay Zekâ Destekli Postür Ergonomisi Asistanı — PyInstaller Yapılandırması.

Desteklenen derleme modları (ERGONOMI_BUILD_MODE ortam değişkeni ile):
  1. onedir  (Varsayılan — hızlı açılış, taşınabilir klasör: dist/ErgonomiAsistani/ErgonomiAsistani.exe)
  2. onefile (Tek dosya dağıtımı: dist/ErgonomiAsistani.exe)

Aynı dosya Windows, macOS ve Linux üzerinde çalışır; PyInstaller her zaman
çalıştığı işletim sistemi için derler (çapraz derleme yapmaz).

Örnek kullanım (Windows CMD / PowerShell):
  set ERGONOMI_BUILD_MODE=onedir  && pyinstaller --noconfirm --clean ergonomi_asistani.spec

Örnek kullanım (macOS / Linux):
  ERGONOMI_BUILD_MODE=onedir pyinstaller --noconfirm --clean ergonomi_asistani.spec
"""

from __future__ import annotations

import os
import sys
from pathlib import Path
from PyInstaller.utils.hooks import (
    collect_data_files,
    collect_dynamic_libs,
    collect_submodules,
)

block_cipher = None

ROOT = Path(globals().get("SPECPATH", ".")).resolve()
BUILD_MODE = os.environ.get("ERGONOMI_BUILD_MODE", "onedir").strip().lower()
if BUILD_MODE not in ("onedir", "onefile"):
    raise SystemExit(f"Geçersiz ERGONOMI_BUILD_MODE='{BUILD_MODE}'. 'onedir' veya 'onefile' kullanın.")

# 1. MediaPipe gömülü model dosyaları (.tflite, .binarypb), dinamik kütüphaneler ve alt modüller
mp_datas = collect_data_files("mediapipe", include_py_files=False)
mp_binaries = collect_dynamic_libs("mediapipe")
mp_hidden = collect_submodules(
    "mediapipe",
    filter=lambda name: not name.startswith(
        ("mediapipe.model_maker", "mediapipe.tasks.python.test")
    ),
    on_error="ignore",
)

# 2. OpenCV yardımcı veri ve video/kamera DLL dosyaları (Windows ffmpeg / MSMF / DShow desteği)
cv2_datas = collect_data_files("cv2", include_py_files=False)
cv2_binaries = collect_dynamic_libs("cv2")

# 3. Uygulama görsel varlıkları (uygulama logosu, ESOGÜ amblemi ve .ico ikonları)
project_datas = []
for asset_name in ("logo.png", "logo.ico", "esogu_logo.png", "esogu_logo.ico"):
    asset_file = ROOT / "assets" / asset_name
    if asset_file.exists():
        project_datas.append((str(asset_file), "assets"))
# Arayüz temasındaki ok simgeleri (açılır liste ve sayı kutusu)
for icon_file in sorted((ROOT / "assets" / "icons").glob("*.svg")):
    project_datas.append((str(icon_file), "assets/icons"))

datas = project_datas + mp_datas + cv2_datas
binaries = mp_binaries + cv2_binaries

# 4. Gizli içe aktarımlar (PyQt6, OpenCV, MediaPipe çalışma zamanı ve proje modülleri)
# Not: mediapipe.python.solutions.drawing_utils üst seviyede matplotlib import ettiği için
# matplotlib dışlanmamalıdır (excludes listesine eklenmez).
hiddenimports = [
    "PyQt6",
    "PyQt6.sip",
    "PyQt6.QtCore",
    "PyQt6.QtGui",
    "PyQt6.QtWidgets",
    "cv2",
    "numpy",
    "sqlite3",
    "google.protobuf",
    "absl",
    "absl.logging",
    "attrs",
    "flatbuffers",
    "matplotlib",
    "matplotlib.pyplot",
    "PIL",
    "PIL.Image",
    "PIL.ImageDraw",
    "PIL.ImageFont",
    "src",
    "src.config",
    "src.database",
    "src.exercises",
    "src.logger",
    "src.notifier",
    "src.pose_detector",
    "src.posture_metrics",
    "src.text_overlay",
    "src.ui",
    "src.ui.main_window",
    "src.ui.consent_dialog",
    "src.ui.detector_worker",
    "src.ui.exercise_panel",
    "src.ui.help_dialog",
    "src.ui.theme",
    "src.ui.widgets",
] + mp_hidden

excludes = [
    "pytest",
    "pptx",
    "tkinter",
    "IPython",
    "jupyter",
    "notebook",
]

IS_WINDOWS = sys.platform.startswith("win")
IS_MACOS = sys.platform == "darwin"


def _platform_icon() -> str | None:
    """Her işletim sistemi kendi ikon biçimini ister: Windows .ico, macOS .icns, Linux .png."""
    # Uygulamanın kendi logosu önceliklidir; ESOGÜ amblemi yedekte kalır
    if IS_WINDOWS:
        candidates = ("logo.ico", "esogu_logo.ico")
    elif IS_MACOS:
        # .icns yoksa PyInstaller .png dosyasını Pillow ile dönüştürür
        candidates = ("logo.icns", "logo.png", "esogu_logo.icns", "esogu_logo.png")
    else:
        candidates = ("logo.png", "esogu_logo.png")
    for name in candidates:
        path = ROOT / "assets" / name
        if path.exists():
            return str(path)
    return None


icon_arg = _platform_icon()

a = Analysis(
    [str(ROOT / "src" / "main.py")],
    pathex=[str(ROOT)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=excludes,
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

if BUILD_MODE == "onefile":
    exe = EXE(
        pyz,
        a.scripts,
        a.binaries,
        a.zipfiles,
        a.datas,
        [],
        name="ErgonomiAsistani",
        debug=False,
        bootloader_ignore_signals=False,
        strip=False,
        upx=False,
        upx_exclude=[],
        runtime_tmpdir=None,
        console=False,  # Pencere modu: arka planda siyah konsol açılmaz
        disable_windowed_traceback=False,
        argv_emulation=False,
        target_arch=None,
        codesign_identity=None,
        entitlements_file=None,
        icon=icon_arg,
    )
else:
    exe = EXE(
        pyz,
        a.scripts,
        [],
        exclude_binaries=True,
        name="ErgonomiAsistani",
        debug=False,
        bootloader_ignore_signals=False,
        strip=False,
        upx=False,
        console=False,  # Pencere modu: arka planda siyah konsol açılmaz
        disable_windowed_traceback=False,
        argv_emulation=False,
        target_arch=None,
        codesign_identity=None,
        entitlements_file=None,
        icon=icon_arg,
    )
    coll = COLLECT(
        exe,
        a.binaries,
        a.zipfiles,
        a.datas,
        strip=False,
        upx=False,
        upx_exclude=[],
        name="ErgonomiAsistani",
    )

# macOS: kamera erişimi yalnızca NSCameraUsageDescription bildiren bir .app paketinde
# verilir; bu anahtar olmadan macOS uygulamayı kamera açarken sonlandırır.
if IS_MACOS:
    app = BUNDLE(
        coll if BUILD_MODE == "onedir" else exe,
        name="ErgonomiAsistani.app",
        icon=icon_arg,
        bundle_identifier="edu.ogu.ergonomi.asistani",
        info_plist={
            "CFBundleDisplayName": "Postür Ergonomisi Asistanı",
            "CFBundleShortVersionString": "1.0.0",
            "LSMinimumSystemVersion": "11.0",
            "NSHighResolutionCapable": True,
            "LSApplicationCategoryType": "public.app-category.healthcare-fitness",
            "NSCameraUsageDescription": (
                "Duruş analizi için kamera görüntüsü yalnızca bu bilgisayarda işlenir; "
                "kaydedilmez ve hiçbir yere gönderilmez."
            ),
        },
    )
