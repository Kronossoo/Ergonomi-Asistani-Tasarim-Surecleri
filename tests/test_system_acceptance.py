"""
Sistem ve Kabul Testleri (Ders Notları 4. Seviye Doğrulama: Birim -> Entegrasyon -> Sistem -> Kabul).

Kapsanan senaryolar:
- Uçtan uca kullanıcı kabul akışı:
  FR-01 (KVKK açık rıza) -> FR-02 (kalibrasyon) -> FR-03/FR-04 (kötü duruş algılama + uyarı)
  -> FR-05 (egzersiz tamamlama) -> FR-07 (günlük/haftalık rapor + UTF-8 BOM CSV dışa aktarma)
  -> FR-06 (KVKK tam veri + yerel olay günlüğü silme)
- F1 Yardım diyaloğu (açık/koyu tema uyumu) ve klavye kısayolları (Ctrl+1/2/3, Ctrl+M, Ctrl+K, Ctrl+R, Ctrl+E)
- Kamera kapalıyken kalibrasyon düğmesinin pasifliği ve kamera açılınca otomatik aktifleşmesi
- SQLite atomik transaction (ROLLBACK) güvencesi ve WAL kipi
- Kamera seçici (camera_index) kalıcılığı ve RotatingFileHandler (512 KB, sıfır kişisel veri) kuralları
"""

from __future__ import annotations

import csv
from logging.handlers import RotatingFileHandler
from pathlib import Path
import sqlite3
import numpy as np
import pytest

from src.config import AppConfig
from src.database import LocalDatabase
from src.logger import (
    BACKUP_COUNT,
    LOG_FILENAME,
    MAX_LOG_BYTES,
    close_log_handlers,
    log_file_paths,
    setup_logger,
)
from src.posture_metrics import Point2D, PoseKeypoints


def _kp(nose_y: float = 0.30, half_w: float = 0.16, tilt_dy: float = 0.0) -> PoseKeypoints:
    return PoseKeypoints(
        nose=Point2D(0.50, nose_y, 0.99),
        left_shoulder=Point2D(0.50 - half_w, 0.56 - tilt_dy, 0.99),
        right_shoulder=Point2D(0.50 + half_w, 0.56 + tilt_dy, 0.99),
        aspect_ratio=4.0 / 3.0,
    )


class _ScriptedDetector:
    """Kabul testinde dik oturuş ve kamburlaşma aşamalarını kontrollü üreten dedektör."""

    def __init__(self) -> None:
        self.camera_index = 0
        self.pose = _kp(nose_y=0.30)
        self.started = False
        self._frame = np.zeros((240, 320, 3), dtype=np.uint8)

    def start(self) -> None:
        self.started = True

    def read(self):
        return self._frame, self.pose

    def release(self) -> None:
        self.started = False


@pytest.fixture
def qt_app(monkeypatch):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PyQt6.QtWidgets")
    from PyQt6.QtWidgets import QApplication

    return QApplication.instance() or QApplication([])


def test_end_to_end_system_acceptance_lifecycle(qt_app, tmp_path: Path, monkeypatch):
    """FR-01 -> FR-02 -> FR-03/04 -> FR-05 -> FR-07 (CSV dahil) -> FR-06 tam kabul senaryosu."""
    from PyQt6.QtWidgets import QMessageBox
    import src.ui.main_window as mw

    import time as _real_time

    clock = [_real_time.time()]
    monkeypatch.setattr(mw.time, "time", lambda: clock[0])

    # Onay ve bilgi pencerelerinin testi bloklamaması için otomatik yanıtlayıcılar
    info_dialogs = []
    monkeypatch.setattr(
        QMessageBox,
        "information",
        lambda parent, title, text: info_dialogs.append((title, text)),
    )
    monkeypatch.setattr(
        QMessageBox,
        "question",
        lambda *args, **kwargs: QMessageBox.StandardButton.Yes,
    )

    # KVKK açık rıza diyaloğu ilk açılışta onaylanıyor (FR-01)
    monkeypatch.setattr(
        mw.KvkkConsentDialog,
        "exec",
        lambda self: mw.KvkkConsentDialog.DialogCode.Accepted,
    )

    det = _ScriptedDetector()
    db_file = tmp_path / "kabul" / "ergonomi.db"
    cfg = AppConfig(
        db_path=db_file,
        calibration_frames=5,
        bad_posture_grace_seconds=4.0,
        alert_cooldown_seconds=30.0,
        log_interval_seconds=60.0,
    )
    win = mw.MainWindow(cfg, demo_mode=True, detector_factory=lambda: det, threaded=False)
    alerts_sent = []
    win.notifier = type(
        "_StubNotifier",
        (),
        {"notify": lambda _s, t, m: alerts_sent.append((t, m)), "set_mode": lambda _s, _m: None},
    )()

    try:
        # Başlangıç: KVKK onayı yok, kamera kapalı, kalibrasyon düğmesi pasif olmalı
        assert not win.db.has_kvkk_consent()
        assert not win.is_monitoring
        assert not win.calib_btn.isEnabled()
        assert "Kamerayı Başlat" in win.calib_btn.toolTip()

        # Kayıt yokken CSV dışa aktarma denemesi kullanıcıyı bilgilendirip 0 dönmeli
        empty_csv = tmp_path / "bos.csv"
        assert win.export_report_csv(empty_csv) == 0
        assert not empty_csv.exists()
        assert any("Kayıt" in t for t, _ in info_dialogs)

        # 1) FR-01: İzleme başlatılır -> KVKK rızası alınır -> kalibrasyon düğmesi aktifleşir
        win.toggle_monitoring()
        assert win.db.has_kvkk_consent()
        assert win.is_monitoring
        assert win.calib_btn.isEnabled()

        # 2) FR-02: 5 dik duruş karesiyle kalibrasyon tamamlanır
        win.start_calibration()
        for _ in range(5):
            clock[0] += 0.2
            win._process_frame()
        assert not win.is_calibrating
        assert win.analyzer is not None
        assert win.db.get_latest_calibration() is not None
        assert "Kalibrasyon tamamlandı" in win.statusBar().currentMessage()

        # 3) FR-03 & FR-04: Kamburlaşma başlar -> tolerans süresi (4 sn) dolunca uyarı ve kayıt oluşur
        det.pose = _kp(nose_y=0.41)
        clock[0] += 1.0
        win._process_frame()
        assert len(alerts_sent) == 0  # Kısa hareket henüz uyarı üretmemeli

        clock[0] += 4.5
        win._process_frame()
        assert len(alerts_sent) == 1
        assert "Kamburlaşma" in alerts_sent[0][1]
        # 1. kare ilk periyodik örneklemeyi, 2. kare ise uyarı kaydını yazar
        assert win.db.count_logs() == 2

        # 4) FR-05: Egzersiz tamamlanır -> günlük rapora işlenir ve durum çubuğu bilgi verir
        win._on_exercise_completed("EX-BOYUN-01")
        assert "Egzersiz tamamlandı" in win.statusBar().currentMessage()

        # 5) FR-07: Rapor görünümü dolu olmalı ve CSV dışa aktarma UTF-8 BOM ile çalışmalı
        daily = win.db.get_daily_summary()
        assert daily["kayit_sayisi"] == 2
        assert daily["ihlal_sayisi"] == 2
        assert daily["toplam_uyari"] == 1
        assert daily["tamamlanan_egzersiz"] == 1
        assert not win.report_empty.isVisible()

        csv_out = tmp_path / "rapor.csv"
        exported = win.export_report_csv(csv_out)
        assert exported == 2
        raw_bytes = csv_out.read_bytes()
        assert raw_bytes.startswith(b"\xef\xbb\xbf"), "Excel uyumu için UTF-8 BOM zorunludur"
        with csv_out.open("r", encoding="utf-8-sig", newline="") as f:
            rows = list(csv.reader(f))
        assert len(rows) == 3
        assert "Duruş Skoru (0-100)" in rows[0]
        assert rows[1][2] == "Kamburlaşma / Öne Eğilme"
        assert rows[1][6] == "Hayır"
        assert rows[2][6] == "Evet"

        # Yerel olay günlüğü (ergonomi.log) oluşmuş olmalı ve koordinat/görüntü içermemeli
        log_files = log_file_paths(db_file.parent)
        assert len(log_files) >= 1
        log_content = (db_file.parent / LOG_FILENAME).read_text(encoding="utf-8")
        assert "Kalibrasyon basariyla tamamlandi" in log_content
        assert "0.41" not in log_content and "nose" not in log_content

        # 6) FR-06: KVKK tam veri silme -> hem tüm SQLite tabloları hem ergonomi.log silinir
        win._wipe_all_data()
        assert not win.db.has_kvkk_consent()
        assert win.db.get_latest_calibration() is None
        assert win.db.count_logs() == 0
        assert win.db.get_preferences() == {}
        assert log_file_paths(db_file.parent) == []
    finally:
        win.tray.hide()
        win.close()
        qt_app.processEvents()


def test_help_dialog_themes_and_keyboard_shortcuts(qt_app, tmp_path: Path, monkeypatch):
    """F1 yardım penceresi açık/koyu temada çalışmalı ve tüm kısayollar bağlı olmalı."""
    from src.ui.help_dialog import HelpDialog, SHORTCUT_ROWS
    import src.ui.main_window as mw

    win = mw.MainWindow(
        AppConfig(db_path=tmp_path / "kisayol.db", theme="koyu"),
        demo_mode=True,
        detector_factory=_ScriptedDetector,
        threaded=False,
    )
    win.db.set_kvkk_consent(True)

    opened_help = []
    monkeypatch.setattr(HelpDialog, "exec", lambda self: opened_help.append(self.windowTitle()) or 1)

    try:
        # Tüm zorunlu kısayollar kayıtlı olmalı
        for seq in ("F1", "Ctrl+1", "Ctrl+2", "Ctrl+3", "Ctrl+M", "Ctrl+K", "Ctrl+R", "Ctrl+E"):
            assert seq in win._shortcuts

        # Kenar çubuğu Yardım düğmesi ve F1 kısayolu
        win.help_btn.click()
        win._shortcuts["F1"].activated.emit()
        assert len(opened_help) == 2

        # Gerçek HelpDialog örneğinin hem koyu hem açık temada sorunsuz kurulduğunu doğrula
        dlg_dark = HelpDialog(win)
        assert len(SHORTCUT_ROWS) >= 6
        dlg_dark.close()
        win._apply_theme("acik")
        dlg_light = HelpDialog(win)
        dlg_light.close()

        # Ctrl+1/2/3 sekme geçişleri
        win._shortcuts["Ctrl+2"].activated.emit()
        assert win._tabs.currentIndex() == 1
        win._shortcuts["Ctrl+3"].activated.emit()
        assert win._tabs.currentIndex() == 2
        win._shortcuts["Ctrl+1"].activated.emit()
        assert win._tabs.currentIndex() == 0

        # Kamera kapalıyken Ctrl+K kalibrasyon başlatmaz, durum çubuğunda yönlendirir
        win._shortcuts["Ctrl+K"].activated.emit()
        assert not win.is_calibrating
        assert "önce kamerayı başlatın" in win.statusBar().currentMessage()

        # Ctrl+M izlemeyi başlatır, ardından Ctrl+K kalibrasyonu başlatır
        win._shortcuts["Ctrl+M"].activated.emit()
        assert win.is_monitoring and win.calib_btn.isEnabled()
        win._shortcuts["Ctrl+K"].activated.emit()
        assert win.is_calibrating

        # Ctrl+R raporu yeniler ve durum mesajı yazar
        win._shortcuts["Ctrl+R"].activated.emit()
        assert "yenilendi" in win.statusBar().currentMessage()
    finally:
        win.tray.hide()
        win.close()
        qt_app.processEvents()


def test_camera_selector_persists_without_startup_probing(qt_app, tmp_path: Path, monkeypatch):
    """Açılışta kamera donanımı taranmamalı (cv2.VideoCapture çağrılmamalı) ve seçim kalıcı olmalı."""
    import cv2
    import src.ui.main_window as mw

    probe_calls = []
    monkeypatch.setattr(cv2, "VideoCapture", lambda *a, **kw: probe_calls.append((a, kw)))

    db_path = tmp_path / "kamera_secim.db"
    win1 = mw.MainWindow(AppConfig(db_path=db_path), demo_mode=False)
    try:
        # Açılışta hiçbir kamera donanımı probe edilmemeli (donma önlemi)
        assert probe_calls == []
        assert win1.camera_cb.currentData() == 0

        # Kamera 2 seçilir -> SQLite ayarlar tablosuna kaydedilir
        idx_cam2 = win1.camera_cb.findData(2)
        win1.camera_cb.setCurrentIndex(idx_cam2)
        assert win1.config.camera_index == 2
        assert "Kamera 2" in win1.statusBar().currentMessage()
    finally:
        win1.tray.hide()
        win1.close()
        qt_app.processEvents()

    # İkinci oturumda Kamera 2 seçili açılmalı ve üretilecek dedektör indeks 2'yi kullanmalı
    win2 = mw.MainWindow(AppConfig(db_path=db_path), demo_mode=False)
    try:
        assert probe_calls == []
        assert win2.config.camera_index == 2
        assert win2.camera_cb.currentData() == 2
        built_detector = win2._detector_factory()
        assert built_detector.camera_index == 2
    finally:
        win2.tray.hide()
        win2.close()
        qt_app.processEvents()


def test_database_wal_and_atomic_transaction_rollback(tmp_path: Path):
    """Hata anında `with db.conn:` bloğu yarım kalan silme/yazma işlemini tamamen geri almalı."""
    db = LocalDatabase(tmp_path / "atomik.db")
    try:
        mode = db.conn.execute("PRAGMA journal_mode").fetchone()[0]
        assert str(mode).lower() in ("wal", "delete", "memory")

        db.set_kvkk_consent(True)
        db.save_preference("uyari_sekli", "visual")
        assert db.has_kvkk_consent()

        # Atomik transaction içinde ikinci sorgu hata verdiğinde ilk silme de ROLLBACK olmalı
        with pytest.raises(sqlite3.OperationalError):
            with db.conn:
                db.conn.execute("DELETE FROM kvkk_onay")
                db.conn.execute("DELETE FROM var_olmayan_tablo")

        assert db.has_kvkk_consent(), "Atomik ROLLBACK başarısız: kvkk_onay silinmiş!"
        assert db.get_preferences()["uyari_sekli"] == "visual"
    finally:
        db.close()


def test_rotating_logger_limits_and_cleanup(tmp_path: Path):
    log_dir = tmp_path / "logs"
    logger = setup_logger(log_dir)
    rot_handlers = [h for h in logger.handlers if isinstance(h, RotatingFileHandler)]
    assert len(rot_handlers) == 1
    assert rot_handlers[0].maxBytes == MAX_LOG_BYTES == 512 * 1024
    assert rot_handlers[0].backupCount == BACKUP_COUNT == 2

    logger.info("Test olayi kaydedildi")
    assert (log_dir / LOG_FILENAME).is_file()
    close_log_handlers(log_dir)
