"""
Yapay Zekâ Destekli Postür Ergonomisi Asistanı — PyQt6 Masaüstü İstemcisi.

SRS kapsamı:
- FR-01: KVKK açık rıza kontrolü
- FR-02: Kişisel kalibrasyon (30 kare)
- FR-03: Canlı 3 gösterge + 0–100 duruş skoru
- FR-04: Görsel / sesli uyarı ve 10/20/30/60 dk sabit duruş ayarı
- FR-05: Bölgesel esneme egzersizi rehberi
- FR-06: Tek tıkla kamera durdurma, gizli önizleme ve KVKK tam veri silme
- FR-07: Günlük yerel SQLite raporu + sistem tepsisi
"""

from __future__ import annotations

import time
from typing import Optional

import cv2
from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QAction, QIcon, QImage, QPixmap
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QMainWindow,
    QMenu,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QSpinBox,
    QStyle,
    QSystemTrayIcon,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from src.config import AppConfig, resource_path
from src.database import LocalDatabase
from src.exercises import EXERCISE_CATALOG, get_exercises_for_region
from src.notifier import LocalNotifier
from src.pose_detector import (
    MediaPipePoseDetector,
    SyntheticDemoDetector,
    draw_posture_overlay,
)
from src.posture_metrics import (
    CalibrationCollector,
    PostureAnalyzer,
    VIOLATION_LABELS_TR,
    ViolationType,
)
from src.ui.consent_dialog import KvkkConsentDialog


def _format_duration(seconds: float) -> str:
    """Saniyeyi "2 sa 25 dk" biçiminde okunur süreye çevirir."""
    minutes = int(round(seconds / 60))
    if minutes < 1:
        return "1 dakikadan az"
    hours, minutes = divmod(minutes, 60)
    if hours and minutes:
        return f"{hours} sa {minutes} dk"
    return f"{hours} sa" if hours else f"{minutes} dk"


def _score_color(score: float) -> str:
    """Canlı skor göstergesiyle aynı renkler."""
    return "#0D7C70" if score >= 75 else ("#E8920C" if score >= 50 else "#C53030")


class MainWindow(QMainWindow):
    def __init__(self, config: AppConfig, demo_mode: bool = False) -> None:
        super().__init__()
        self.config = config
        self.demo_mode = demo_mode
        self.db = LocalDatabase(config.db_path)

        self.setWindowTitle("Yapay Zekâ Destekli Postür Ergonomisi Asistanı")
        self.resize(1120, 720)
        self.setStyleSheet(
            """
            QMainWindow, QWidget { background-color: #F5F7F8; color: #14213D; font-family: 'DejaVu Sans', sans-serif; }
            QFrame#Card { background-color: #FFFFFF; border: 1px solid #DCE4EA; border-radius: 10px; }
            QPushButton#Primary { background-color: #0D7C70; color: white; font-weight: bold; padding: 9px 16px; border-radius: 6px; }
            QPushButton#Primary:hover { background-color: #0A635A; }
            QPushButton#Warn { background-color: #E8920C; color: white; font-weight: bold; padding: 9px 16px; border-radius: 6px; }
            QPushButton#Danger { background-color: #C53030; color: white; font-weight: bold; padding: 9px 16px; border-radius: 6px; }
            """
        )

        # Dedektör ve analiz bileşenleri
        self.detector = (
            SyntheticDemoDetector()
            if demo_mode
            else MediaPipePoseDetector(config.camera_index, config.frame_width, config.frame_height)
        )
        self.calibrator = CalibrationCollector(
            config.calibration_frames, timeout_seconds=config.calibration_timeout_seconds
        )
        self.is_calibrating = False
        self.is_monitoring = False
        self._last_log_time = 0.0
        self._closing = False

        saved_profile = self.db.get_latest_calibration()
        self.analyzer: Optional[PostureAnalyzer] = (
            self._build_analyzer(saved_profile) if saved_profile else None
        )

        # Sistem tepsisi ve yerel bildirimci
        self._setup_tray()
        self.notifier = LocalNotifier(
            alert_mode=config.alert_mode,
            tray_callback=self._tray_notify,
        )

        self._build_ui()
        self._refresh_daily_report()

        self.timer = QTimer(self)
        self.timer.timeout.connect(self._process_frame)

    def _build_analyzer(self, profile) -> PostureAnalyzer:
        return PostureAnalyzer(
            profile=profile,
            nose_shoulder_drop_threshold=self.config.nose_shoulder_drop_threshold,
            shoulder_width_increase_threshold=self.config.shoulder_width_increase_threshold,
            shoulder_tilt_angle_threshold_deg=self.config.shoulder_tilt_angle_threshold_deg,
            bad_posture_grace_seconds=self.config.bad_posture_grace_seconds,
            alert_cooldown_seconds=self.config.alert_cooldown_seconds,
            static_posture_minutes=self.config.static_posture_minutes,
        )

    def _setup_tray(self) -> None:
        self.tray = QSystemTrayIcon(self)
        ico_path = resource_path("assets/esogu_logo.ico")
        png_path = resource_path("assets/esogu_logo.png")
        if ico_path.exists():
            icon = QIcon(str(ico_path))
        elif png_path.exists():
            icon = QIcon(str(png_path))
        else:
            icon = self.style().standardIcon(QStyle.StandardPixmap.SP_ComputerIcon)
        self.tray.setIcon(icon)
        self.setWindowIcon(icon)

        menu = QMenu()
        show_act = QAction("Pencereyi Göster", self)
        show_act.triggered.connect(self.showNormal)
        toggle_act = QAction("İzlemeyi Başlat / Duraklat", self)
        toggle_act.triggered.connect(self.toggle_monitoring)
        quit_act = QAction("Çıkış", self)
        quit_act.triggered.connect(self.close)
        menu.addAction(show_act)
        menu.addAction(toggle_act)
        menu.addSeparator()
        menu.addAction(quit_act)
        self.tray.setContextMenu(menu)
        self.tray.show()

    def _tray_notify(self, title: str, message: str) -> None:
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.tray.showMessage(title, message, QSystemTrayIcon.MessageIcon.Warning, 5000)

    def _build_ui(self) -> None:
        tabs = QTabWidget()
        self.setCentralWidget(tabs)

        # --- Sekme 1: Canlı İzleme ---
        live_tab = QWidget()
        live_layout = QHBoxLayout(live_tab)
        live_layout.setContentsMargins(16, 16, 16, 16)
        live_layout.setSpacing(16)

        # Sol: Video / İskelet görünümü + alt gizlilik çubuğu
        left_col = QVBoxLayout()
        self.video_label = QLabel("İzlemeyi başlatmak için sağdaki 'Kamerayı Başlat' butonuna tıklayın.\n(%100 Yerel İşleme — Ham Görüntü Kaydedilmez)")
        self.video_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.video_label.setMinimumSize(680, 460)
        self.video_label.setStyleSheet(
            "background-color: #111A2E; color: #BFCCDA; font-size: 14px; border-radius: 10px;"
        )
        left_col.addWidget(self.video_label, 1)

        privacy_bar = QHBoxLayout()
        self.hide_preview_cb = QCheckBox("Gizli Önizleme (Kamera görüntüsünü gizle, yalnızca iskeleti göster)")
        self.hide_preview_cb.setChecked(self.config.hide_camera_preview)
        self.hide_preview_cb.toggled.connect(self._on_hide_preview_toggled)
        privacy_bar.addWidget(self.hide_preview_cb)
        privacy_bar.addStretch()
        privacy_badge = QLabel("● Çevrimdışı / %100 Yerel")
        privacy_badge.setStyleSheet("color: #0D7C70; font-weight: bold;")
        privacy_bar.addWidget(privacy_badge)
        left_col.addLayout(privacy_bar)

        live_layout.addLayout(left_col, 3)

        # Sağ: Kontrol ve metrik kartları
        right_col = QVBoxLayout()
        right_col.setSpacing(12)

        # Kontrol Kartı
        ctrl_card = QFrame()
        ctrl_card.setObjectName("Card")
        ctrl_l = QVBoxLayout(ctrl_card)
        ctrl_l.addWidget(QLabel("<b>İzleme ve Kalibrasyon Kontrolü</b>"))

        self.toggle_btn = QPushButton("Kamerayı Başlat" + (" (Demo)" if self.demo_mode else ""))
        self.toggle_btn.setObjectName("Primary")
        self.toggle_btn.clicked.connect(self.toggle_monitoring)
        ctrl_l.addWidget(self.toggle_btn)

        self.calib_btn = QPushButton("Dik Duruş Kalibrasyonu Yap (30 Kare)")
        self.calib_btn.setObjectName("Warn")
        self.calib_btn.clicked.connect(self.start_calibration)
        ctrl_l.addWidget(self.calib_btn)

        self.calib_bar = QProgressBar()
        self.calib_bar.setRange(0, 100)
        self.calib_bar.setValue(100 if self.analyzer else 0)
        self.calib_bar.setFormat("Kalibrasyon Hazır" if self.analyzer else "Kalibrasyon Bekleniyor (%p%)")
        ctrl_l.addWidget(self.calib_bar)
        right_col.addWidget(ctrl_card)

        # Skor & 3 Gösterge Kartı
        metric_card = QFrame()
        metric_card.setObjectName("Card")
        m_l = QVBoxLayout(metric_card)
        self.score_label = QLabel("Duruş Skoru: — / 100")
        self.score_label.setStyleSheet("font-size: 22px; font-weight: bold; color: #0D7C70;")
        self.status_label = QLabel("Durum: Beklemede")
        self.status_label.setStyleSheet("font-size: 13px; font-weight: bold; color: #4A5568;")
        self.status_label.setWordWrap(True)  # Uzun kalibrasyon mesajları pencereyi genişletmesin
        self.m1_label = QLabel("1. Burun–Omuz Düşüşü: —")
        self.m2_label = QLabel("2. Omuz Genişliği Oranı: —")
        self.m3_label = QLabel("3. Omuz Eğim Açısı: —")
        for w in (self.score_label, self.status_label, self.m1_label, self.m2_label, self.m3_label):
            m_l.addWidget(w)
        right_col.addWidget(metric_card)

        # Anket Tabanlı Uyarı Ayarları Kartı (FR-04)
        settings_card = QFrame()
        settings_card.setObjectName("Card")
        s_l = QVBoxLayout(settings_card)
        s_l.addWidget(QLabel("<b>Uyarı Tercihleri (Anket Bulguları)</b>"))

        row1 = QHBoxLayout()
        row1.addWidget(QLabel("Uyarı Şekli:"))
        self.alert_mode_cb = QComboBox()
        self.alert_mode_cb.addItems(["İkisi de (Ekran + Ses)", "Yalnızca Ekran Bildirimi", "Yalnızca Sesli"])
        self.alert_mode_cb.currentIndexChanged.connect(self._on_alert_mode_changed)
        row1.addWidget(self.alert_mode_cb)
        s_l.addLayout(row1)

        row2 = QHBoxLayout()
        row2.addWidget(QLabel("Sabit Duruş Uyarısı:"))
        self.interval_cb = QComboBox()
        self.interval_cb.addItems(["10 dakika", "20 dakika (Önerilen)", "30 dakika", "60 dakika"])
        self.interval_cb.setCurrentIndex(1)
        self.interval_cb.currentIndexChanged.connect(self._on_interval_changed)
        row2.addWidget(self.interval_cb)
        s_l.addLayout(row2)

        row3 = QHBoxLayout()
        row3.addWidget(QLabel("Bozuk Duruş Toleransı (sn):"))
        self.grace_spin = QSpinBox()
        self.grace_spin.setRange(3, 60)
        self.grace_spin.setValue(int(self.config.bad_posture_grace_seconds))
        self.grace_spin.valueChanged.connect(self._on_grace_changed)
        row3.addWidget(self.grace_spin)
        s_l.addLayout(row3)
        right_col.addWidget(settings_card)

        # Hızlı Egzersiz Öneri Kartı
        ex_card = QFrame()
        ex_card.setObjectName("Card")
        ex_l = QVBoxLayout(ex_card)
        ex_l.addWidget(QLabel("<b>Anlık Egzersiz Önerisi</b>"))
        self.quick_ex_label = QLabel("Dik oturuşunuzu koruyun. Sapma algılandığında ilgili bölge için esneme önerilir.")
        self.quick_ex_label.setWordWrap(True)
        self.quick_ex_label.setStyleSheet("color: #4A5568; font-size: 12px;")
        ex_l.addWidget(self.quick_ex_label)
        right_col.addWidget(ex_card)
        right_col.addStretch()

        live_layout.addLayout(right_col, 2)
        tabs.addTab(live_tab, "Canlı Postür İzleme")

        # --- Sekme 2: Egzersiz Rehberi (FR-05) ---
        ex_tab = QWidget()
        ex_layout = QVBoxLayout(ex_tab)
        ex_layout.setContentsMargins(18, 18, 18, 18)
        ex_layout.addWidget(QLabel("<h3>Bölgesel Masa Başı Esneme Rehberi</h3>"))
        self.ex_list = QListWidget()
        for ex in EXERCISE_CATALOG:
            self.ex_list.addItem(f"[{ex.region.upper()}] {ex.title} ({ex.duration_sec} sn) — {ex.description}")
        ex_layout.addWidget(self.ex_list)

        done_ex_btn = QPushButton("Seçili Egzersizi Tamamladım Olarak Kaydet")
        done_ex_btn.setObjectName("Primary")
        done_ex_btn.clicked.connect(self._mark_exercise_done)
        ex_layout.addWidget(done_ex_btn)
        tabs.addTab(ex_tab, "Egzersiz Rehberi")

        # --- Sekme 3: Günlük Rapor ve KVKK (FR-06, FR-07) ---
        rep_tab = QWidget()
        rep_layout = QVBoxLayout(rep_tab)
        rep_layout.setContentsMargins(18, 18, 18, 18)
        rep_layout.addWidget(QLabel("<h3>Günlük Duruş Özeti ve KVKK Veri Yönetimi</h3>"))

        self.report_label = QLabel()
        self.report_label.setStyleSheet("font-size: 14px; background: white; padding: 16px; border-radius: 8px; border: 1px solid #DCE4EA;")
        self.report_label.setWordWrap(True)
        rep_layout.addWidget(self.report_label)

        btn_bar = QHBoxLayout()
        refresh_btn = QPushButton("Raporu Yenile")
        refresh_btn.setObjectName("Primary")
        refresh_btn.clicked.connect(self._refresh_daily_report)

        wipe_btn = QPushButton("Tüm Yerel Verilerimi Kalıcı Olarak Sil (KVKK)")
        wipe_btn.setObjectName("Danger")
        wipe_btn.clicked.connect(self._wipe_all_data)
        btn_bar.addWidget(refresh_btn)
        btn_bar.addStretch()
        btn_bar.addWidget(wipe_btn)
        rep_layout.addLayout(btn_bar)
        rep_layout.addStretch()
        tabs.addTab(rep_tab, "Günlük Rapor && Gizlilik")  # "&&": Qt tek "&" işaretini kısayol sayar
        # Rapor sekmesine her geçişte güncel veriler gösterilir
        self._tabs = tabs
        self._report_tab = rep_tab
        tabs.currentChanged.connect(self._on_tab_changed)

    # --- Olay İşleyiciler ---
    def _ensure_kvkk_consent(self) -> bool:
        if self.db.has_kvkk_consent():
            return True
        dlg = KvkkConsentDialog(self)
        if dlg.exec() == KvkkConsentDialog.DialogCode.Accepted:
            self.db.set_kvkk_consent(True)
            return True
        return False

    def toggle_monitoring(self) -> None:
        if self.is_monitoring:
            self.stop_monitoring()
        else:
            if not self._ensure_kvkk_consent():
                return
            try:
                self.detector.start()
            except Exception as exc:
                self.detector.release()
                QMessageBox.critical(
                    self,
                    "Kamera / Model Hatası",
                    f"İzleme başlatılamadı:\n\n{exc}",
                )
                return
            self.is_monitoring = True
            self.toggle_btn.setText("Kamerayı Durdur (Donanımı Kapat)")
            self.toggle_btn.setObjectName("Danger")
            self.toggle_btn.style().unpolish(self.toggle_btn)
            self.toggle_btn.style().polish(self.toggle_btn)
            self.timer.start(33)  # ~30 FPS

    def stop_monitoring(self) -> None:
        self.timer.stop()
        self.detector.release()  # FR-06: Kamera anında serbest bırakılır
        self.is_monitoring = False
        self.is_calibrating = False
        self.toggle_btn.setText("Kamerayı Başlat" + (" (Demo)" if self.demo_mode else ""))
        self.toggle_btn.setObjectName("Primary")
        self.toggle_btn.style().unpolish(self.toggle_btn)
        self.toggle_btn.style().polish(self.toggle_btn)
        self.video_label.setPixmap(QPixmap())
        self.video_label.setText("Kamera kapatıldı ve donanım serbest bırakıldı.")
        self.status_label.setText("Durum: Durduruldu")

    def start_calibration(self) -> None:
        if not self.is_monitoring:
            self.toggle_monitoring()
            if not self.is_monitoring:
                return
        self.calibrator.start(time.time())
        self.is_calibrating = True
        self.calib_bar.setValue(0)
        self.calib_bar.setFormat("Lütfen dik oturun... (%p%)")
        self.status_label.setText("Durum: Kalibrasyon yapılıyor")

    def _calibration_frame(self, kp, now: float) -> None:
        profile = self.calibrator.add_frame(kp, now)
        self.calib_bar.setValue(int(self.calibrator.progress * 100))
        if profile is not None:
            self.is_calibrating = False
            self.db.save_calibration(profile)
            self.analyzer = self._build_analyzer(profile)
            self.calib_bar.setFormat("Kalibrasyon Tamamlandı")
            self.status_label.setText("Durum: Kalibrasyon tamamlandı")
            return
        if self.calibrator.last_problem:
            self.status_label.setText(f"Durum: {self.calibrator.last_problem}")
        else:
            self.status_label.setText("Durum: Kalibrasyon yapılıyor")
        if self.calibrator.timed_out(now):
            self._fail_calibration(self.calibrator.last_problem)

    def _fail_calibration(self, reason: Optional[str]) -> None:
        # Önce bayrak indirilir: uyarı penceresi açıkken zamanlayıcı yeni kare işlemeye devam eder
        self.is_calibrating = False
        if self.analyzer is not None:
            self.calib_bar.setValue(100)
            self.calib_bar.setFormat("Önceki Kalibrasyon Kullanılıyor")
        else:
            self.calib_bar.setValue(0)
            self.calib_bar.setFormat("Kalibrasyon Bekleniyor (%p%)")
        self.status_label.setText("Durum: Kalibrasyon tamamlanamadı")
        seconds = int(self.calibrator.timeout_seconds)
        QMessageBox.warning(
            self,
            "Kalibrasyon Tamamlanamadı",
            f"{seconds} saniye içinde yeterli net görüntü alınamadı.\n\n"
            f"{reason or 'Yüzünüzün ve iki omzunuzun kamerada net göründüğünden emin olun.'}\n\n"
            "Hazır olduğunuzda 'Dik Duruş Kalibrasyonu Yap' düğmesine tekrar basın.",
        )

    def _on_hide_preview_toggled(self, checked: bool) -> None:
        self.config.hide_camera_preview = checked

    def _on_alert_mode_changed(self, idx: int) -> None:
        mode = ["both", "visual", "audio"][idx]
        self.config.alert_mode = mode
        self.notifier.set_mode(mode)

    def _on_interval_changed(self, idx: int) -> None:
        mins = [10, 20, 30, 60][idx]
        self.config.static_posture_minutes = mins
        if self.analyzer:
            self.analyzer.static_posture_minutes = mins

    def _on_grace_changed(self, val: int) -> None:
        self.config.bad_posture_grace_seconds = float(val)
        if self.analyzer:
            self.analyzer.bad_posture_grace_seconds = float(val)

    def _process_frame(self) -> None:
        try:
            frame, kp = self.detector.read()
        except Exception as exc:
            self.stop_monitoring()
            QMessageBox.critical(
                self,
                "Çalışma Zamanı Hatası",
                f"Kamera veya poz kestirim akışı sırasında hata oluştu:\n\n{exc}",
            )
            return

        now = time.time()
        if frame is None:
            if self.is_calibrating and self.calibrator.timed_out(now):
                self._fail_calibration("Kameradan görüntü alınamıyor. Kameranın açık olduğunu kontrol edin.")
            return

        evaluation = None

        try:
            if self.is_calibrating:
                self._calibration_frame(kp, now)
            elif kp is not None and kp.is_reliable:
                if self.analyzer is not None:
                    evaluation = self.analyzer.evaluate(kp, now)
                    self._update_metrics_ui(evaluation)

                    if evaluation.should_alert:
                        exs = get_exercises_for_region(evaluation.recommended_region)
                        tip = f" Öneri: {exs[0].title}" if exs else ""
                        self.notifier.notify("Duruş Uyarısı", evaluation.alert_message + tip)
                        self.db.log_evaluation(evaluation)
                        self._last_log_time = now
                    elif (now - self._last_log_time) >= self.config.log_interval_seconds:
                        self.db.log_evaluation(evaluation)
                        self._last_log_time = now

            rendered = draw_posture_overlay(frame, kp, evaluation, hide_background=self.config.hide_camera_preview)
            rgb = cv2.cvtColor(rendered, cv2.COLOR_BGR2RGB)
            h, w, ch = rgb.shape
            qimg = QImage(rgb.data, w, h, ch * w, QImage.Format.Format_RGB888)
            pix = QPixmap.fromImage(qimg).scaled(
                self.video_label.size(),
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            self.video_label.setPixmap(pix)
        except Exception as exc:
            self.stop_monitoring()
            QMessageBox.critical(
                self,
                "Görüntü İşleme Hatası",
                f"Duruş değerlendirmesi sırasında beklenmedik bir hata oluştu:\n\n{exc}",
            )

    def _update_metrics_ui(self, ev) -> None:
        color = "#0D7C70" if ev.score >= 75 else ("#E8920C" if ev.score >= 50 else "#C53030")
        self.score_label.setText(f"Duruş Skoru: {ev.score} / 100")
        self.score_label.setStyleSheet(f"font-size: 22px; font-weight: bold; color: {color};")
        self.status_label.setText(f"Durum: {VIOLATION_LABELS_TR[ev.primary_violation]}")
        self.m1_label.setText(f"1. Burun–Omuz Düşüşü: %{ev.nose_shoulder_drop_ratio * 100:.1f}")
        self.m2_label.setText(f"2. Omuz Genişliği Oranı: {ev.shoulder_width_ratio:.2f}x")
        self.m3_label.setText(f"3. Omuz Eğim Açısı: {ev.shoulder_tilt_delta_deg:.1f}°")

        if ev.primary_violation != ViolationType.NONE:
            ex = get_exercises_for_region(ev.recommended_region)[0]
            self.quick_ex_label.setText(f"<b>{ex.title}</b> ({ex.duration_sec} sn): {ex.description}")

    def _mark_exercise_done(self) -> None:
        idx = self.ex_list.currentRow()
        if idx < 0:
            QMessageBox.information(self, "Seçim Gerekli", "Lütfen listeden bir egzersiz seçin.")
            return
        ex = EXERCISE_CATALOG[idx]
        self.db.log_exercise_completed(ex.code)
        self._refresh_daily_report()
        QMessageBox.information(self, "Kaydedildi", f"'{ex.title}' yerel günlüğe kaydedildi.")

    def _refresh_daily_report(self) -> None:
        s = self.db.get_daily_summary(sample_seconds=self.config.log_interval_seconds)
        if s["kayit_sayisi"] == 0:
            self.report_label.setText(
                f"<b>Tarih:</b> {s['tarih_tr']}<br><br>"
                "Bugün için henüz duruş kaydı yok. Kamerayı başlatıp izleme yaptıkça "
                "rapor burada oluşur.<br>"
                f"<b>Tamamlanan Egzersiz:</b> {s['tamamlanan_egzersiz']}"
            )
            return

        violations = sorted(s["ihlal_sureleri_sn"].items(), key=lambda kv: kv[1], reverse=True)
        violation_lines = "".join(
            f"&nbsp;&nbsp;• {self._violation_label(code)}: {_format_duration(sec)}<br>"
            for code, sec in violations
        ) or "&nbsp;&nbsp;• Yok — tebrikler!<br>"
        hourly = " &nbsp;·&nbsp; ".join(
            f"{hour:02d}:00 <b style='color:{_score_color(avg)}'>{avg}</b>"
            for hour, avg in s["saatlik_ortalama"].items()
        )

        self.report_label.setText(
            f"<b>Tarih:</b> {s['tarih_tr']}<br><br>"
            f"<b>İzlenen Süre:</b> {_format_duration(s['izleme_sn'])}<br>"
            f"<b>Düzgün Duruş:</b> {_format_duration(s['duzgun_sn'])} (%{s['duzgun_yuzde']})<br>"
            f"<b>En Uzun Düzgün Seri:</b> {_format_duration(s['en_uzun_seri_sn'])}<br>"
            f"<b>Günlük Ortalama Skor:</b> {s['ortalama_skor']} / 100 (En düşük: {s['min_skor']})<br><br>"
            f"<b>Hatalı Duruş Süreleri:</b><br>{violation_lines}<br>"
            f"<b>Saatlik Ortalama Skor:</b><br>{hourly}<br><br>"
            f"<b>Gönderilen Uyarı:</b> {s['toplam_uyari']} &nbsp;&nbsp; "
            f"<b>Tamamlanan Egzersiz:</b> {s['tamamlanan_egzersiz']}"
        )

    def _on_tab_changed(self, index: int) -> None:
        # Pencere kapanırken Qt sekmeleri silerken de bu sinyali gönderir; o anda
        # veri tabanı kapalı olduğundan rapor yenilenmez.
        if self._closing:
            return
        if self._tabs.widget(index) is self._report_tab:
            self._refresh_daily_report()

    @staticmethod
    def _violation_label(code: str) -> str:
        try:
            return VIOLATION_LABELS_TR[ViolationType(code)]
        except ValueError:
            return code

    def _wipe_all_data(self) -> None:
        ans = QMessageBox.question(
            self,
            "KVKK Veri Silme Onayı",
            "Tüm duruş logları, kalibrasyon profili ve egzersiz geçmişi kalıcı olarak silinsin mi?",
        )
        if ans == QMessageBox.StandardButton.Yes:
            self.stop_monitoring()
            self.db.delete_all_user_data()
            self.analyzer = None
            self.calib_bar.setValue(0)
            self.calib_bar.setFormat("Kalibrasyon Bekleniyor (%p%)")
            self._refresh_daily_report()
            QMessageBox.information(self, "Silindi", "Tüm yerel verileriniz kalıcı olarak silindi.")

    def closeEvent(self, event) -> None:
        self._closing = True
        self.stop_monitoring()
        self.db.close()
        super().closeEvent(event)
