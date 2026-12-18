"""Uyarı tercihlerinin oturumlar arasında korunduğunu doğrulayan testler."""

from pathlib import Path

import pytest

from src.database import LocalDatabase


def test_preferences_are_stored_and_updated(tmp_path: Path):
    db = LocalDatabase(tmp_path / "ayar.db")
    try:
        assert db.get_preferences() == {}

        db.save_preference("uyari_sekli", "audio")
        db.save_preference("sabit_durus_dakika", 30)
        assert db.get_preferences() == {"uyari_sekli": "audio", "sabit_durus_dakika": "30"}

        # Aynı anahtar ikinci kez yazıldığında yeni satır değil güncelleme olmalı
        db.save_preference("uyari_sekli", "visual")
        assert db.get_preferences()["uyari_sekli"] == "visual"
        assert len(db.get_preferences()) == 2
    finally:
        db.close()


def test_kvkk_wipe_clears_preferences(tmp_path: Path):
    db = LocalDatabase(tmp_path / "ayar.db")
    try:
        db.save_preference("uyari_sekli", "audio")
        db.delete_all_user_data()
        assert db.get_preferences() == {}
    finally:
        db.close()


@pytest.fixture
def make_window(tmp_path: Path, monkeypatch):
    """Aynı veri tabanı dosyasını kullanarak pencereyi birden çok kez açan yardımcı."""
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PyQt6.QtWidgets")
    from PyQt6.QtWidgets import QApplication

    from src.config import AppConfig
    from src.ui.main_window import MainWindow

    app = QApplication.instance() or QApplication([])
    db_path = tmp_path / "oturum.db"
    opened = []

    def _make(cli_overrides=None, **config_kwargs):
        win = MainWindow(
            AppConfig(db_path=db_path, **config_kwargs),
            demo_mode=True,
            cli_overrides=cli_overrides,
        )
        opened.append(win)
        return win

    def _close(win):
        """Pencereyi kapatıp veri tabanı bağlantısını bırakır (sonraki oturum için)."""
        win.tray.hide()
        win.close()
        app.processEvents()
        opened.remove(win)

    yield _make, _close

    for win in list(opened):
        win.tray.hide()
        win.close()
    app.processEvents()


def test_preferences_survive_restart(make_window):
    make, close = make_window

    first = make()
    first.alert_mode_cb.setCurrentIndex(2)  # Yalnızca Sesli
    first.interval_cb.setCurrentIndex(0)  # 10 dakika
    first.grace_spin.setValue(30)
    first.hide_preview_cb.setChecked(True)
    close(first)

    second = make()
    assert second.alert_mode_cb.currentText() == "Yalnızca Sesli"
    assert second.interval_cb.currentText() == "10 dakika"
    assert second.grace_spin.value() == 30
    assert second.hide_preview_cb.isChecked() is True
    # Yapılandırma ve bildirimci de kayıtlı tercihi kullanmalı
    assert second.config.alert_mode == "audio"
    assert second.config.static_posture_minutes == 10
    assert second.notifier.alert_mode == "audio"


def test_command_line_flag_overrides_saved_preference(make_window):
    make, close = make_window

    first = make()
    first.interval_cb.setCurrentIndex(0)  # Kayıtlı tercih: 10 dakika
    close(first)

    # --interval 60 ile açılan oturumda komut satırı kazanır
    second = make(alert_mode="both", static_posture_minutes=60,
                  cli_overrides={"static_posture_minutes"})
    assert second.interval_cb.currentText() == "60 dakika"
    assert second.config.static_posture_minutes == 60


def test_wipe_resets_preferences_for_the_next_session(make_window):
    make, close = make_window

    first = make()
    first.interval_cb.setCurrentIndex(3)  # 60 dakika
    first.db.delete_all_user_data()
    close(first)

    second = make()
    assert second.interval_cb.currentText() == "20 dakika (Önerilen)"
    assert second.config.static_posture_minutes == 20
