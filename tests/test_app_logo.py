"""Uygulama logosunun testleri: varlık, biçim, paketlenme ve arayüzde kullanım."""

from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"


@pytest.fixture
def qt_app(monkeypatch):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PyQt6.QtWidgets")
    from PyQt6.QtWidgets import QApplication

    return QApplication.instance() or QApplication([])


def test_logo_files_exist():
    assert (ASSETS / "logo.png").is_file()
    assert (ASSETS / "logo.ico").is_file()


def test_logo_png_is_square_and_large_enough():
    pytest.importorskip("PIL", reason="Pillow gerekli")
    from PIL import Image as PILImage

    with PILImage.open(ASSETS / "logo.png") as img:
        assert img.width == img.height, "Logo kare olmalı"
        assert img.width >= 512, "macOS ve yüksek DPI için en az 512 piksel gerekir"
        assert img.mode == "RGBA", "Köşelerin saydam olması için RGBA olmalı"


def test_ico_carries_small_sizes():
    """Görev çubuğu 16 ve 32 pikseli kullanır; bu boyutlar .ico içinde bulunmalı."""
    from PIL import Image as PILImage

    with PILImage.open(ASSETS / "logo.ico") as img:
        sizes = {boyut for boyut in img.info.get("sizes", set())}
    assert (16, 16) in sizes
    assert (32, 32) in sizes
    assert (256, 256) in sizes


def test_logo_is_reproducible_from_the_script():
    """Logo elle çizilmiş bir dosya değil; betikten yeniden üretilebilmeli."""
    import sys

    sys.path.insert(0, str(ROOT / "scripts"))
    from generate_logo import build_logo

    produced = build_logo(256)
    assert produced.size == (256, 256)
    assert produced.mode == "RGBA"
    # Köşeler yuvarlatıldığı için saydam, orta nokta dolu olmalı
    assert produced.getpixel((2, 2))[3] == 0
    assert produced.getpixel((128, 128))[3] == 255


def test_spec_bundles_and_uses_the_logo():
    """Paketlemeye eklenmezse derlenen uygulama logosuz çıkar."""
    spec = (ROOT / "ergonomi_asistani.spec").read_text(encoding="utf-8")
    assert '"logo.png"' in spec and '"logo.ico"' in spec
    # Her platformun ikon adayları arasında da bulunmalı
    assert spec.count('"logo.ico", "esogu_logo.ico"') == 1
    assert '"logo.png", "esogu_logo.png"' in spec


def test_window_and_tray_use_the_logo(qt_app, tmp_path: Path):
    from src.config import AppConfig
    from src.ui.main_window import MainWindow

    win = MainWindow(AppConfig(db_path=tmp_path / "logo.db"), demo_mode=True)
    try:
        assert not win.windowIcon().isNull()
        assert not win.tray.icon().isNull()
    finally:
        win.tray.hide()
        win.close()
        qt_app.processEvents()


def test_university_emblem_is_kept_as_a_fallback():
    """Kurum amblemi silinmemeli; rapor ve sunum için duruyor."""
    assert (ASSETS / "esogu_logo.png").is_file()

    source = (ROOT / "src" / "ui" / "main_window.py").read_text(encoding="utf-8")
    assert "esogu_logo" in source, "Amblem yedek ikon olarak kalmalı"
