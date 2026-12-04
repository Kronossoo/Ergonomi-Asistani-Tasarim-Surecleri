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

    # .spec dosyasının geçerli Python sözdizimine sahip olduğunu doğrula
    ast.parse(spec_file.read_text(encoding="utf-8"), filename=str(spec_file))

    req_text = req_file.read_text(encoding="utf-8")
    assert "mediapipe==0.10.21" in req_text
    assert "numpy>=1.24.0,<2.0.0" in req_text
