"""Windows .exe paketleme yardımcıları, locale, veri yolu ve hata yakalama testleri."""

from __future__ import annotations

import ast
import locale
import sys
import types
from pathlib import Path

import pytest

from src.config import (
    AppConfig,
    default_db_path,
    ensure_c_numeric_locale,
    resource_path,
)
from src.pose_detector import MediaPipePoseDetector

ROOT = Path(__file__).resolve().parent.parent


def test_default_db_path_windows_and_linux(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "AppDataLocal"))
    win_db = default_db_path(platform_override="win32")
    assert win_db == tmp_path / "AppDataLocal" / "ErgonomiAsistani" / "ergonomi.db"

    mac_db = default_db_path(platform_override="darwin")
    assert mac_db == Path.home() / "Library" / "Application Support" / "ErgonomiAsistani" / "ergonomi.db"

    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "xdg_data"))
    lin_db = default_db_path(platform_override="linux")
    assert lin_db == tmp_path / "xdg_data" / "ergonomi_asistani" / "ergonomi.db"

    cfg = AppConfig()
    assert cfg.db_path.name == "ergonomi.db"
    assert cfg.db_path != Path("ergonomi_yerel.db")


def test_resource_path_normal_and_frozen_meipass(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    # Normal geliştirme ortamı
    ico = resource_path("assets/esogu_logo.ico")
    assert ico == ROOT / "assets" / "esogu_logo.ico"
    assert ico.exists()

    # PyInstaller sys._MEIPASS simülasyonu
    fake_meipass = tmp_path / "_MEI12345"
    (fake_meipass / "assets").mkdir(parents=True)
    fake_ico = fake_meipass / "assets" / "esogu_logo.ico"
    fake_ico.write_bytes(b"ICO")

    monkeypatch.setattr(sys, "_MEIPASS", str(fake_meipass), raising=False)
    resolved = resource_path("assets/esogu_logo.ico")
    assert resolved == fake_ico
    assert resolved.exists()


def test_ensure_c_numeric_locale():
    ensure_c_numeric_locale()
    assert locale.localeconv()["decimal_point"] == "."


def test_mediapipe_incompatible_version_attribute_error_handled(monkeypatch: pytest.MonkeyPatch):
    # MediaPipe 1.x gibi mp.solutions içermeyen sahte modül simülasyonu
    fake_mp = types.ModuleType("mediapipe")
    fake_mp.__version__ = "1.99.0"
    monkeypatch.setitem(sys.modules, "mediapipe", fake_mp)

    detector = MediaPipePoseDetector()
    with pytest.raises(RuntimeError) as exc_info:
        detector.start()
    assert "0.10.21" in str(exc_info.value)


def test_packaging_files_exist_and_spec_syntax_valid():
    spec_file = ROOT / "ergonomi_asistani.spec"
    bat_file = ROOT / "scripts" / "build_windows.bat"
    ico_file = ROOT / "assets" / "esogu_logo.ico"
    workflow_file = ROOT / ".github" / "workflows" / "build-windows-exe.yml"
    req_file = ROOT / "requirements.txt"

    assert spec_file.exists()
    assert bat_file.exists()
    assert ico_file.exists() and ico_file.stat().st_size > 1000
    assert workflow_file.exists()

    spec_text = spec_file.read_text(encoding="utf-8")
    # .spec dosyasının geçerli Python sözdizimine sahip olduğunu doğrula
    ast.parse(spec_text, filename=str(spec_file))

    # src/ ve src/ui/ altındaki tüm çalışma zamanı modülleri hiddenimports içinde yer almalı
    for required_mod in (
        "src.config",
        "src.database",
        "src.exercises",
        "src.logger",
        "src.notifier",
        "src.pose_detector",
        "src.posture_metrics",
        "src.text_overlay",
        "src.ui.main_window",
        "src.ui.consent_dialog",
        "src.ui.detector_worker",
        "src.ui.exercise_panel",
        "src.ui.help_dialog",
        "src.ui.theme",
        "src.ui.widgets",
        "PIL.ImageFont",
        "matplotlib",
    ):
        assert f'"{required_mod}"' in spec_text, f"{required_mod} spec hiddenimports listesinde eksik!"

    req_text = req_file.read_text(encoding="utf-8")
    assert "mediapipe==0.10.21" in req_text
    assert "numpy>=1.24.0,<2.0.0" in req_text

    # Linux workflow Ubuntu 22.04 (GLIBC 2.35) hedefli olmalı, .gitignore yerel paketleri dışlamalı
    linux_wf = (ROOT / ".github" / "workflows" / "build-linux-macos.yml").read_text(encoding="utf-8")
    assert "ubuntu-22.04" in linux_wf
    gitignore_text = (ROOT / ".gitignore").read_text(encoding="utf-8")
    assert "Ergonomi-Asistani-*" in gitignore_text


def test_windows_camera_dshow_priority_and_capture_props(monkeypatch: pytest.MonkeyPatch):
    import cv2
    import os

    calls = []
    props_set = {}

    class _FakeCap:
        def __init__(self, opened: bool) -> None:
            self._opened = opened
            self.released = False

        def isOpened(self) -> bool:
            return self._opened

        def set(self, prop: int, val) -> bool:
            props_set[prop] = val
            return True

        def release(self) -> None:
            self.released = True

    # 1) CAP_DSHOW doğrudan açıldığında MSMF hiç denenmemeli
    def _vc_dshow_ok(idx, api=None):
        calls.append((idx, api))
        return _FakeCap(opened=True)

    monkeypatch.setattr(cv2, "VideoCapture", _vc_dshow_ok)
    monkeypatch.delenv("OPENCV_VIDEOIO_MSMF_ENABLE_HW_TRANSFORMS", raising=False)

    det = MediaPipePoseDetector(camera_index=0, width=640, height=480, target_fps=15)
    cap = det._open_camera(platform_override="win32")
    assert cap is not None and cap.isOpened()
    assert calls == [(0, cv2.CAP_DSHOW)]
    assert os.environ.get("OPENCV_VIDEOIO_MSMF_ENABLE_HW_TRANSFORMS") == "0"

    det._apply_capture_properties(cap)
    assert props_set[cv2.CAP_PROP_BUFFERSIZE] == 1
    assert props_set[cv2.CAP_PROP_FRAME_WIDTH] == 640
    assert props_set[cv2.CAP_PROP_FRAME_HEIGHT] == 480
    assert props_set[cv2.CAP_PROP_FPS] == 15

    # 2) CAP_DSHOW açılamazsa varsayılan arka uca temizce geri dönmeli
    calls.clear()
    first_cap = _FakeCap(opened=False)

    def _vc_fallback(idx, api=None):
        calls.append((idx, api))
        return first_cap if api == cv2.CAP_DSHOW else _FakeCap(opened=True)

    monkeypatch.setattr(cv2, "VideoCapture", _vc_fallback)
    cap2 = det._open_camera(platform_override="win32")
    assert cap2 is not None and cap2.isOpened()
    assert first_cap.released is True
    assert calls == [(0, cv2.CAP_DSHOW), (0, None)]

    # 3) Linux CAP_V4L2 ve macOS CAP_AVFOUNDATION öncelik/yedekleme kontrolü
    for plat_name, api_attr in (("linux", "CAP_V4L2"), ("darwin", "CAP_AVFOUNDATION")):
        expected_api = getattr(cv2, api_attr, None)
        if expected_api is None:
            continue
        calls.clear()
        closed_first = _FakeCap(opened=False)
        monkeypatch.setattr(
            cv2,
            "VideoCapture",
            lambda idx, api=None, _f=closed_first, _e=expected_api: (
                calls.append((idx, api)) or (_f if api == _e else _FakeCap(opened=True))
            ),
        )
        cap_unix = det._open_camera(platform_override=plat_name)
        assert cap_unix is not None and cap_unix.isOpened()
        assert closed_first.released is True
        assert calls == [(0, expected_api), (0, None)]


def test_cpu_thread_env_defaults_do_not_override_user(monkeypatch: pytest.MonkeyPatch):
    import os
    from src.main import _configure_cpu_thread_env

    monkeypatch.delenv("OMP_NUM_THREADS", raising=False)
    monkeypatch.setenv("OPENBLAS_NUM_THREADS", "4")
    _configure_cpu_thread_env("2")
    assert os.environ["OMP_NUM_THREADS"] == "2"
    assert os.environ["OPENBLAS_NUM_THREADS"] == "4"


def test_windows_minimized_state_and_tray_restore(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PyQt6.QtWidgets")
    from PyQt6.QtCore import Qt
    from PyQt6.QtWidgets import QApplication
    from src.ui.main_window import MainWindow

    app = QApplication.instance() or QApplication([])
    win = MainWindow(AppConfig(db_path=tmp_path / "min.db"), demo_mode=True, threaded=False)
    try:
        win.show()
        app.processEvents()
        assert win._should_render_preview() is True

        # Windows WindowMinimized durumu
        win.setWindowState(Qt.WindowState.WindowMinimized)
        app.processEvents()
        assert win._is_background_mode() is True
        assert win._should_render_preview() is False

        # Sistem tepsisinden geri getirme
        win._restore_from_tray()
        app.processEvents()
        assert win._is_background_mode() is False
        assert win._should_render_preview() is True
    finally:
        win.tray.hide()
        win.close()
        app.processEvents()
