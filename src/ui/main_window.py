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

import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Callable, Dict, Iterable, Optional, Tuple

import cv2
from PyQt6.QtCore import QEvent, Qt, QThread, QTimer, pyqtSignal
from PyQt6.QtGui import QAction, QIcon, QImage, QKeySequence, QPixmap, QShortcut
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMenu,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QSpinBox,
    QStyle,
    QSystemTrayIcon,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from src.config import AppConfig, resource_path
from src.database import LocalDatabase
from src.exercises import get_exercises_for_region
from src.logger import close_log_handlers, get_logger, setup_logger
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
from src.ui.detector_worker import AdaptiveFpsScheduler, DetectorWorker
from src.ui.exercise_panel import ExercisePanel
from src.ui.help_dialog import HelpDialog
from src.ui.theme import DARK, LIGHT, add_shadow, app_stylesheet, score_color, set_palette
from src.ui.widgets import EmptyState, ScoreRing, WeeklyTrendChart


def _format_duration(seconds: float) -> str:
    """Saniyeyi "2 sa 25 dk" biçiminde okunur süreye çevirir."""
    minutes = int(round(seconds / 60))
    if minutes < 1:
        return "1 dakikadan az"
    hours, minutes = divmod(minutes, 60)
    if hours and minutes:
        return f"{hours} sa {minutes} dk"
    return f"{hours} sa" if hours else f"{minutes} dk"


def _card(title: str) -> Tuple[QFrame, QVBoxLayout]:
    """Gölgeli, başlıklı kart çerçevesi ve iç yerleşimi."""
    card = QFrame()
    card.setObjectName("Card")
    add_shadow(card)
    layout = QVBoxLayout(card)
    layout.setContentsMargins(18, 16, 18, 18)
    layout.setSpacing(10)
    heading = QLabel(title.upper())
    heading.setObjectName("CardTitle")
    layout.addWidget(heading)
    return card, layout


def _page_header(title: str, subtitle: str) -> QVBoxLayout:
    box = QVBoxLayout()
    box.setSpacing(2)
    t = QLabel(title)
    t.setObjectName("PageTitle")
    s = QLabel(subtitle)
    s.setObjectName("PageSubtitle")
    box.addWidget(t)
    box.addWidget(s)
    return box


# Uyarı tercihlerinin arayüzdeki sırası ile yapılandırma değerleri tek yerden eşlenir;
# açılır liste ile AppConfig arasında elle tutulan indeks eşlemesi kalmaz.
ALERT_MODE_OPTIONS: Tuple[Tuple[str, str], ...] = (
    ("İkisi de (Ekran + Ses)", "both"),
    ("Yalnızca Ekran Bildirimi", "visual"),
    ("Yalnızca Sesli", "audio"),
)

# Görünüm tercihi: "sistem" işletim sisteminin açık/koyu ayarını izler
THEME_OPTIONS: Tuple[Tuple[str, str], ...] = (
    ("Sistemle aynı", "sistem"),
    ("Açık", "acik"),
    ("Koyu", "koyu"),
)

# Canlı görünümdeki titremeyi önleyen yumuşatma ayarları.
# Kamera 30 FPS ile aktığı için ham değerler saniyede 30 kez yazılıyordu; skor
# halkası sıçrıyor, sayısal etiketlerdeki rakamlar okunamıyordu.
SCORE_SMOOTHING = 0.18          # Halkanın anlık skora yaklaşma oranı (0–1)
METRIC_REFRESH_SECONDS = 0.25   # Sayısal etiketlerin en sık yenilenme aralığı

# Haftalık eğilim satırlarındaki gün etiketleri (datetime.weekday() sırasıyla)
WEEKDAYS_TR: Tuple[str, ...] = ("Pzt", "Sal", "Çar", "Per", "Cum", "Cmt", "Paz")

STATIC_INTERVAL_OPTIONS: Tuple[Tuple[str, int], ...] = (
    ("10 dakika", 10),
    ("20 dakika (Önerilen)", 20),
    ("30 dakika", 30),
    ("60 dakika", 60),
)

# Açılışta donanım taraması (probe) yapmadan hızlı kamera seçimi
CAMERA_OPTIONS: Tuple[Tuple[str, int], ...] = (
    ("Kamera 0 (Varsayılan)", 0),
    ("Kamera 1", 1),
    ("Kamera 2", 2),
    ("Kamera 3", 3),
)

CALIB_TOOLTIP_DISABLED = (
    "Kalibrasyon yapmak için önce 'Kamerayı Başlat' düğmesine (Ctrl+M) basın."
)
CALIB_TOOLTIP_ENABLED = (
    "Dik oturun; uygulama birkaç saniyede referans duruşunuzu kaydeder (Ctrl+K)."
)


# Kalıcı tercihler: AppConfig alanı, veri tabanı anahtarı ve metinden geri dönüşüm
PREFERENCE_FIELDS: Tuple[Tuple[str, str, Callable[[str], object]], ...] = (
    ("alert_mode", "uyari_sekli", str),
    ("static_posture_minutes", "sabit_durus_dakika", int),
    ("bad_posture_grace_seconds", "tolerans_saniye", float),
    ("hide_camera_preview", "gizli_onizleme", lambda v: v in ("1", "True", "true")),
    ("theme", "tema", str),
    ("camera_index", "kamera_indeksi", int),
)


def _select_by_data(combo: QComboBox, value: object, fallback_index: int) -> None:
    """Yapılandırmadaki değeri açılır listede seçer; listede yoksa varsayılana döner."""
    index = combo.findData(value)
    combo.setCurrentIndex(index if index >= 0 else fallback_index)


class MainWindow(QMainWindow):
    # İşçiye "kareyi çizdim, sıradakini gönderebilirsin" demek için
    frame_consumed = pyqtSignal()

    def __init__(
        self,
        config: AppConfig,
        demo_mode: bool = False,
        cli_overrides: Optional[Iterable[str]] = None,
        detector_factory: Optional[Callable[[], object]] = None,
        threaded: bool = True,
    ) -> None:
        super().__init__()
        self.config = config
        self.demo_mode = demo_mode
        self._ui_ready = False
        self._logger = setup_logger(config.db_path.parent)
        self.db = LocalDatabase(config.db_path)
        # Önceki oturumun tercihleri yüklenir; komut satırından açıkça verilenler korunur
        self._load_saved_preferences(cli_overrides or ())

        self.setWindowTitle("Yapay Zekâ Destekli Postür Ergonomisi Asistanı")
        self.resize(1200, 780)
        self.setMinimumSize(1080, 700)
        self._apply_theme(self.config.theme)

        # Dedektör, kendi thread'inde kurulabilmesi için fabrika üzerinden üretilir
        self._detector_factory = detector_factory or (
            (lambda: SyntheticDemoDetector(config.frame_width, config.frame_height))
            if demo_mode
            else (
                lambda: MediaPipePoseDetector(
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
        )
        self._threaded = threaded
        self._thread: Optional[QThread] = None
        self._worker: Optional[DetectorWorker] = None
        # Senkron yol (threaded=False) ve testler bu dedektörü kullanır
        self.detector = None if threaded else self._detector_factory()
        self.calibrator = CalibrationCollector(
            config.calibration_frames, timeout_seconds=config.calibration_timeout_seconds
        )
        self.is_calibrating = False
        self.is_monitoring = False
        self._last_log_time = 0.0
        self._closing = False
        self._ever_shown = False
        # Canlı görünüm yumuşatma ve değişim-odaklı önbellek durumu
        self._display_score: Optional[float] = None
        self._last_metric_update = 0.0
        self._shown_violation: Optional[ViolationType] = None
        self._shown_region: Optional[str] = None
        self._shown_status_text: str = ""
        self._shown_metric_texts: Tuple[str, str, str] = ("", "", "")
        self._shown_quick_ex_text: str = ""
        self._last_evaluation = None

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
        self._setup_shortcuts()
        self._refresh_reports()
        self._ui_ready = True
        self._logger.info("Uygulama arayuzu hazir (demo=%s)", self.demo_mode)

        # Senkron yolda kareleri çeken zamanlayıcı (thread'li yolda işçi kendi zamanlar)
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
        # İşletim sistemine uygun ikon biçimi önceliklendirilir: Windows .ico, macOS/Linux .png
        icon = QIcon()
        if sys.platform.startswith("win"):
            candidates = (
                "assets/logo.ico",
                "assets/logo.png",
                "assets/esogu_logo.ico",
                "assets/esogu_logo.png",
            )
        else:
            candidates = (
                "assets/logo.png",
                "assets/esogu_logo.png",
                "assets/logo.ico",
                "assets/esogu_logo.ico",
            )
        for name in candidates:
            path = resource_path(name)
            if path.exists():
                icon = QIcon(str(path))
                break
        if icon.isNull():
            icon = self.style().standardIcon(QStyle.StandardPixmap.SP_ComputerIcon)
        self.tray.setIcon(icon)
        self.setWindowIcon(icon)

        menu = QMenu()
        show_act = QAction("Pencereyi Göster", self)
        show_act.triggered.connect(self._restore_from_tray)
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

    def _tray_notify(self, title: str, message: str) -> bool:
        if QSystemTrayIcon.isSystemTrayAvailable() and self.tray.isVisible():
            self.tray.showMessage(title, message, QSystemTrayIcon.MessageIcon.Warning, 5000)
            return True
        return False

    def _build_ui(self) -> None:
        # Üst sekme çubuğu yerine sol kenar çubuğu: kamera görünümüne dikey alan bırakır
        container = QWidget()
        container.setObjectName("Page")
        root = QHBoxLayout(container)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        self.setCentralWidget(container)

        sidebar = QWidget()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(208)
        side_l = QVBoxLayout(sidebar)
        side_l.setContentsMargins(16, 20, 16, 18)
        side_l.setSpacing(6)

        brand_row = QHBoxLayout()
        brand_row.setSpacing(10)
        logo_path = resource_path("assets/logo.png")
        if logo_path.exists():
            logo_label = QLabel()
            logo_label.setPixmap(
                QPixmap(str(logo_path)).scaled(
                    32, 32,
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
            )
            brand_row.addWidget(logo_label)
        brand = QLabel("Postür\nAsistanı")
        brand.setObjectName("Brand")
        brand_row.addWidget(brand, 1)
        side_l.addLayout(brand_row)
        side_l.addSpacing(16)

        self._nav_box = QVBoxLayout()
        self._nav_box.setSpacing(6)
        self._nav_buttons: list = []
        side_l.addLayout(self._nav_box)
        side_l.addStretch()

        self.help_btn = QPushButton("Yardım (F1)")
        self.help_btn.setObjectName("Secondary")
        self.help_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.help_btn.setToolTip("Kullanım kılavuzu ve klavye kısayollarını göster (F1)")
        self.help_btn.clicked.connect(self.show_help_dialog)
        side_l.addWidget(self.help_btn)
        side_l.addSpacing(6)

        privacy_badge = QLabel("●  Çevrimdışı\n%100 Yerel")
        privacy_badge.setObjectName("Badge")
        privacy_badge.setToolTip("Kamera görüntüsü yalnızca bu bilgisayarda işlenir, hiçbir yere gönderilmez ve kaydedilmez.")
        side_l.addWidget(privacy_badge)
        root.addWidget(sidebar)

        tabs = QStackedWidget()
        self._tabs = tabs
        root.addWidget(tabs, 1)

        # --- Sekme 1: Canlı İzleme ---
        live_tab = QWidget()
        live_tab.setObjectName("Page")
        live_layout = QHBoxLayout(live_tab)
        live_layout.setContentsMargins(22, 20, 22, 20)
        live_layout.setSpacing(20)

        # Sol: Video / İskelet görünümü + alt gizlilik çubuğu
        left_col = QVBoxLayout()
        left_col.setSpacing(12)
        self.video_label = QLabel(
            "Kamera kapalı\n\n"
            "İzlemeyi başlatmak için sağdaki 'Kamerayı Başlat' düğmesine basın.\n"
            "Görüntü yalnızca bu bilgisayarda işlenir ve kaydedilmez."
        )
        self.video_label.setObjectName("Video")
        self.video_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.video_label.setMinimumSize(660, 460)
        left_col.addWidget(self.video_label, 1)

        self.hide_preview_cb = QCheckBox("Gizli önizleme: kamera görüntüsünü gizle, yalnızca iskeleti göster")
        self.hide_preview_cb.setChecked(self.config.hide_camera_preview)
        self.hide_preview_cb.toggled.connect(self._on_hide_preview_toggled)
        left_col.addWidget(self.hide_preview_cb)

        live_layout.addLayout(left_col, 3)

        # Sağ: Kontrol ve metrik kartları
        right_col = QVBoxLayout()
        right_col.setSpacing(16)

        # Kontrol Kartı
        ctrl_card, ctrl_l = _card("İzleme ve Kalibrasyon")

        cam_row = QHBoxLayout()
        cam_row.addWidget(QLabel("Kamera:"))
        self.camera_cb = QComboBox()
        for label, cam_idx in CAMERA_OPTIONS:
            self.camera_cb.addItem(label, cam_idx)
        _select_by_data(self.camera_cb, self.config.camera_index, fallback_index=0)
        self.camera_cb.setToolTip("Kullanılacak kamera cihazı (bir sonraki başlatmada uygulanır)")
        self.camera_cb.currentIndexChanged.connect(self._on_camera_changed)
        cam_row.addWidget(self.camera_cb, 1)
        ctrl_l.addLayout(cam_row)

        self.toggle_btn = QPushButton("Kamerayı Başlat" + (" (Demo)" if self.demo_mode else ""))
        self.toggle_btn.setObjectName("Primary")
        self.toggle_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.toggle_btn.setToolTip("Kamerayı başlat veya durdur (Ctrl+M)")
        self.toggle_btn.clicked.connect(self.toggle_monitoring)
        ctrl_l.addWidget(self.toggle_btn)

        self.calib_btn = QPushButton("Dik Duruş Kalibrasyonu Yap")
        self.calib_btn.setObjectName("Secondary")
        self.calib_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.calib_btn.setEnabled(False)
        self.calib_btn.setToolTip(CALIB_TOOLTIP_DISABLED)
        self.calib_btn.clicked.connect(self.start_calibration)
        ctrl_l.addWidget(self.calib_btn)

        self.calib_bar = QProgressBar()
        self.calib_bar.setRange(0, 100)
        self.calib_bar.setValue(100 if self.analyzer else 0)
        self.calib_bar.setFormat("Kalibrasyon Hazır" if self.analyzer else "Kalibrasyon Bekleniyor (%p%)")
        ctrl_l.addWidget(self.calib_bar)
        right_col.addWidget(ctrl_card)

        # Skor & 3 Gösterge Kartı
        metric_card, m_l = _card("Canlı Duruş")
        top = QHBoxLayout()
        top.setSpacing(18)
        self.score_ring = ScoreRing(diameter=116)
        top.addWidget(self.score_ring, 0, Qt.AlignmentFlag.AlignTop)
        side = QVBoxLayout()
        side.setSpacing(10)
        self.status_label = QLabel("Durum: Beklemede")
        self.status_label.setObjectName("Status")
        self.status_label.setWordWrap(True)  # Uzun kalibrasyon mesajları pencereyi genişletmesin
        side.addWidget(self.status_label)
        top.addLayout(side, 1)
        m_l.addLayout(top)

        grid = QGridLayout()
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(8)
        self.m1_label, self.m2_label, self.m3_label = QLabel("—"), QLabel("—"), QLabel("—")
        for row, (name, value) in enumerate(
            (("Burun–omuz düşüşü", self.m1_label),
             ("Omuz genişliği oranı", self.m2_label),
             ("Omuz eğim açısı", self.m3_label))
        ):
            name_lbl = QLabel(name)
            name_lbl.setObjectName("MetricName")
            value.setObjectName("MetricValue")
            value.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            grid.addWidget(name_lbl, row, 0)
            grid.addWidget(value, row, 1)
        side.addLayout(grid)
        side.addStretch()
        right_col.addWidget(metric_card)

        # Anket Tabanlı Uyarı Ayarları Kartı (FR-04)
        settings_card, s_l = _card("Uyarı Tercihleri")

        row1 = QHBoxLayout()
        row1.addWidget(QLabel("Uyarı Şekli:"))
        self.alert_mode_cb = QComboBox()
        for label, mode in ALERT_MODE_OPTIONS:
            self.alert_mode_cb.addItem(label, mode)
        # --alert-mode ile gelen tercih arayüzde de seçili görünsün
        _select_by_data(self.alert_mode_cb, self.config.alert_mode, fallback_index=0)
        self.alert_mode_cb.currentIndexChanged.connect(self._on_alert_mode_changed)
        row1.addWidget(self.alert_mode_cb)
        s_l.addLayout(row1)

        row2 = QHBoxLayout()
        row2.addWidget(QLabel("Sabit Duruş Uyarısı:"))
        self.interval_cb = QComboBox()
        for label, minutes in STATIC_INTERVAL_OPTIONS:
            self.interval_cb.addItem(label, minutes)
        # --interval ile gelen tercih arayüzde de seçili görünsün
        _select_by_data(self.interval_cb, self.config.static_posture_minutes, fallback_index=1)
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

        row4 = QHBoxLayout()
        row4.addWidget(QLabel("Görünüm:"))
        self.theme_cb = QComboBox()
        for label, value in THEME_OPTIONS:
            self.theme_cb.addItem(label, value)
        _select_by_data(self.theme_cb, self.config.theme, fallback_index=0)
        self.theme_cb.currentIndexChanged.connect(self._on_theme_changed)
        row4.addWidget(self.theme_cb)
        s_l.addLayout(row4)
        # Açılır listede karşılığı olmayan (ya da sayaç sınırları dışında kalan) bir
        # değerle açıldıysa yapılandırmayı seçili seçeneklere göre düzelt.
        self._apply_alert_preferences()
        right_col.addWidget(settings_card)

        # Hızlı Egzersiz Öneri Kartı
        ex_card, ex_l = _card("Anlık Egzersiz Önerisi")
        self.quick_ex_label = QLabel("Dik oturuşunuzu koruyun. Sapma algılandığında ilgili bölge için esneme önerilir.")
        self.quick_ex_label.setObjectName("Hint")
        self.quick_ex_label.setWordWrap(True)
        ex_l.addWidget(self.quick_ex_label)
        right_col.addWidget(ex_card)
        right_col.addStretch()

        live_layout.addLayout(right_col, 2)
        self._add_page(live_tab, "Canlı İzleme")

        # --- Sekme 2: Egzersiz Rehberi (FR-05) ---
        ex_tab = QWidget()
        ex_tab.setObjectName("Page")
        ex_layout = QVBoxLayout(ex_tab)
        ex_layout.setContentsMargins(28, 24, 28, 24)
        ex_layout.setSpacing(16)
        ex_layout.addLayout(_page_header(
            "Masa Başı Esneme Rehberi",
            "Bölgeye göre kısa egzersizler. Başlat'a basın; süre dolunca egzersiz "
            "günlük rapora kendiliğinden işlenir.",
        ))
        self.exercise_panel = ExercisePanel()
        self.exercise_panel.exercise_completed.connect(self._on_exercise_completed)
        ex_layout.addWidget(self.exercise_panel, 1)
        self._add_page(ex_tab, "Egzersiz Rehberi")

        # --- Sekme 3: Günlük Rapor ve KVKK (FR-06, FR-07) ---
        rep_tab = QWidget()
        rep_tab.setObjectName("Page")
        rep_layout = QVBoxLayout(rep_tab)
        rep_layout.setContentsMargins(28, 24, 28, 24)
        rep_layout.setSpacing(16)
        rep_layout.addLayout(_page_header(
            "Günlük Duruş Özeti",
            "Bugünkü izleme kayıtlarınızdan hazırlanır. Tüm veriler yalnızca bu bilgisayarda tutulur.",
        ))

        # Hiç kayıt yokken rapor yerine yönlendirici blok gösterilir
        self.report_empty = EmptyState(
            "◴",
            "Henüz duruş kaydınız yok",
            "Kamerayı başlatıp birkaç dakika izleme yaptığınızda günlük özetiniz "
            "ve haftalık eğiliminiz burada oluşur.",
            action_text="Kamerayı Başlat",
        )
        self.report_empty.action_btn.clicked.connect(self._start_from_empty_state)
        # Boş alanı kaplasın ki içerik dikeyde ortalansın, yukarı yapışmasın
        self.report_empty.setSizePolicy(
            QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Expanding
        )
        rep_layout.addWidget(self.report_empty)

        self.report_label = QLabel()
        self.report_label.setObjectName("ReportCard")
        self.report_label.setWordWrap(True)
        add_shadow(self.report_label)
        rep_layout.addWidget(self.report_label)

        weekly_card, weekly_l = _card("Haftalık Eğilim")
        self._weekly_card = weekly_card
        self.trend_chart = WeeklyTrendChart()
        weekly_l.addWidget(self.trend_chart)
        self.weekly_label = QLabel()
        self.weekly_label.setWordWrap(True)
        self.weekly_label.setTextFormat(Qt.TextFormat.RichText)
        weekly_l.addWidget(self.weekly_label)
        rep_layout.addWidget(weekly_card)

        btn_bar = QHBoxLayout()
        self.refresh_btn = QPushButton("Raporu Yenile")
        self.refresh_btn.setObjectName("Secondary")
        self.refresh_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.refresh_btn.setToolTip("Günlük ve haftalık özeti yenile (Ctrl+R)")
        self.refresh_btn.clicked.connect(self._on_manual_refresh_reports)

        self.export_csv_btn = QPushButton("Raporu Dışa Aktar (CSV)")
        self.export_csv_btn.setObjectName("Secondary")
        self.export_csv_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.export_csv_btn.setToolTip("Duruş kayıtlarını Excel uyumlu CSV dosyası olarak kaydet (Ctrl+E)")
        self.export_csv_btn.clicked.connect(self.export_report_csv)

        wipe_btn = QPushButton("Tüm Yerel Verilerimi Kalıcı Olarak Sil (KVKK)")
        wipe_btn.setObjectName("DangerGhost")
        wipe_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        wipe_btn.clicked.connect(self._wipe_all_data)
        btn_bar.addWidget(self.refresh_btn)
        btn_bar.addWidget(self.export_csv_btn)
        btn_bar.addStretch()
        btn_bar.addWidget(wipe_btn)
        rep_layout.addLayout(btn_bar)
        rep_layout.addStretch()
        self._add_page(rep_tab, "Günlük Rapor && Gizlilik")
        # Rapor sekmesine her geçişte güncel veriler gösterilir
        self._report_tab = rep_tab
        tabs.currentChanged.connect(self._on_tab_changed)
        self.statusBar().showMessage("Hazır — Yardım ve kısayollar için F1 tuşuna basabilirsiniz.", 4000)

    def _setup_shortcuts(self) -> None:
        """Uygulama geneli klavye kısayollarını bağlar."""
        bindings: Tuple[Tuple[str, Callable[[], object]], ...] = (
            ("F1", self.show_help_dialog),
            ("Ctrl+1", lambda: self._tabs.setCurrentIndex(0)),
            ("Ctrl+2", lambda: self._tabs.setCurrentIndex(1)),
            ("Ctrl+3", lambda: self._tabs.setCurrentIndex(2)),
            ("Ctrl+M", self.toggle_monitoring),
            ("Ctrl+K", self._on_calibration_shortcut),
            ("Ctrl+R", self._on_manual_refresh_reports),
            ("Ctrl+E", self.export_report_csv),
        )
        self._shortcuts: Dict[str, QShortcut] = {}
        for key_seq, handler in bindings:
            sc = QShortcut(QKeySequence(key_seq), self)
            sc.activated.connect(handler)
            self._shortcuts[key_seq] = sc

    def _notify_feedback(self, message: str, timeout_ms: int = 3500) -> None:
        """Durum çubuğunda kullanıcıya sade ve geçici geri bildirim gösterir."""
        if not self._closing:
            self.statusBar().showMessage(message, timeout_ms)

    def show_help_dialog(self) -> None:
        dlg = HelpDialog(self)
        dlg.exec()

    def _on_calibration_shortcut(self) -> None:
        if not self.is_monitoring:
            self._notify_feedback("Kalibrasyon yapmak için önce kamerayı başlatın (Ctrl+M).")
            return
        self.start_calibration()

    def _on_manual_refresh_reports(self) -> None:
        self._refresh_reports()
        self._notify_feedback("Günlük ve haftalık rapor yenilendi.")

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
            if self._threaded:
                if not self._start_worker():
                    return
            else:
                try:
                    self.detector.start()
                except Exception as exc:
                    self.detector.release()
                    self._logger.error("Kamera/model baslatma hatasi (indeks=%d): %s", self.config.camera_index, type(exc).__name__)
                    QMessageBox.critical(
                        self,
                        "Kamera / Model Hatası",
                        f"İzleme başlatılamadı:\n\n{exc}",
                    )
                    return
                self.timer.start(max(15, int(round(1000.0 / max(1.0, self.config.preview_fps)))))
            self.is_monitoring = True
            self._sync_worker_state()
            self._set_monitoring_button(active=True)
            self._logger.info("Izleme baslatildi (kamera_indeksi=%d, demo=%s)", self.config.camera_index, self.demo_mode)
            self._notify_feedback("Kamera izleme başlatıldı.")

    def _set_monitoring_button(self, active: bool) -> None:
        """İzleme ve kalibrasyon düğmelerinin durumunu kamera açıklığına göre günceller."""
        if active:
            self.toggle_btn.setText("Kamerayı Durdur (Donanımı Kapat)")
            self.toggle_btn.setObjectName("Danger")
            self.calib_btn.setEnabled(True)
            self.calib_btn.setToolTip(CALIB_TOOLTIP_ENABLED)
        else:
            self.toggle_btn.setText("Kamerayı Başlat" + (" (Demo)" if self.demo_mode else ""))
            self.toggle_btn.setObjectName("Primary")
            self.calib_btn.setEnabled(False)
            self.calib_btn.setToolTip(CALIB_TOOLTIP_DISABLED)
        self.toggle_btn.style().unpolish(self.toggle_btn)
        self.toggle_btn.style().polish(self.toggle_btn)

    def _start_worker(self) -> bool:
        """Dedektörü kendi thread'inde adaptif FPS zamanlayıcısıyla başlatır."""
        scheduler = AdaptiveFpsScheduler(
            preview_fps=self.config.preview_fps,
            calibration_fps=self.config.calibration_inference_fps,
            active_fps=self.config.active_inference_fps,
            eco_fps=self.config.eco_inference_fps,
            background_fps=self.config.background_inference_fps,
            eco_stable_seconds=self.config.eco_stable_seconds,
        )
        self._thread = QThread(self)
        self._worker = DetectorWorker(self._detector_factory, scheduler=scheduler)
        self._worker.set_runtime_state(
            calibrating=self.is_calibrating,
            background=self._is_background_mode(),
            hide_preview=self.config.hide_camera_preview,
        )
        self._worker.moveToThread(self._thread)
        self._thread.started.connect(self._worker.start)
        self._worker.frame_ready.connect(self._on_worker_frame)
        self._worker.failed.connect(self._on_worker_failed)
        self.frame_consumed.connect(self._worker.frame_consumed)
        self._thread.start()
        return True

    def _teardown_worker(self) -> None:
        """İşçiyi durdurup thread'in gerçekten bittiğini bekler."""
        worker, thread = self._worker, self._thread
        self._worker, self._thread = None, None
        if worker is not None:
            # stop() çağrıyı işçinin kendi thread'ine aktarır (kamera orada açıldı)
            worker.stop()
        if thread is not None:
            thread.quit()
            if not thread.wait(3000):
                thread.terminate()
                thread.wait(1000)

    def _on_worker_failed(self, message: str) -> None:
        self._logger.error("Kamera iscisi hatasi bildirildi")
        self.stop_monitoring()
        QMessageBox.critical(
            self, "Kamera / Model Hatası", f"İzleme başlatılamadı:\n\n{message}"
        )

    def _on_worker_frame(self, frame, keypoints, is_new_inference: bool = True) -> None:
        try:
            self._handle_frame(frame, keypoints, is_new_inference=is_new_inference)
        finally:
            # Çizim bitti; işçi sıradaki kareyi gönderebilir
            self.frame_consumed.emit()

    def stop_monitoring(self) -> None:
        self.timer.stop()
        if self._threaded:
            self._teardown_worker()  # FR-06: Kamera donanımı burada iade edilir
        elif self.detector is not None:
            self.detector.release()
        was_monitoring = self.is_monitoring
        self.is_monitoring = False
        self.is_calibrating = False
        self._set_monitoring_button(active=False)
        self.video_label.setPixmap(QPixmap())
        self.video_label.setText("Kamera kapatıldı ve donanım serbest bırakıldı.")
        # İzleme bitince halka son skoru donmuş gibi tutmasın
        self._display_score = None
        self._shown_region = None
        self._shown_metric_texts = ("", "", "")
        self._last_evaluation = None
        self.score_ring.set_score(None)
        self._set_status("Durum: Durduruldu")
        if was_monitoring and not self._closing:
            self._logger.info("Izleme durduruldu ve kamera serbest birakildi")
            self._notify_feedback("Kamera izleme durduruldu.")

    def _restore_from_tray(self) -> None:
        """Sistem tepsisinden veya simge durumundan pencereyi öne getirip önizlemeyi uyandırır."""
        self.showNormal()
        self.raise_()
        self.activateWindow()
        self._sync_worker_state()

    def _is_background_mode(self) -> bool:
        """Pencere simge durumuna küçültülmüş veya sistem tepsisine gizlenmiş mi?"""
        if self.isMinimized():
            return True
        if bool(self.windowState() & Qt.WindowState.WindowMinimized):
            return True
        if self._ever_shown and not self.isVisible():
            return True
        return False

    def _should_render_preview(self) -> bool:
        """Video katmanı yalnızca pencere görünürken ve Canlı İzleme sekmesindeyken çizilir."""
        if self._is_background_mode():
            return False
        if hasattr(self, "_tabs") and self._tabs.currentIndex() != 0:
            return False
        return True

    def _sync_worker_state(self, has_violation: Optional[bool] = None) -> None:
        if self._worker is not None:
            self._worker.set_runtime_state(
                calibrating=self.is_calibrating,
                background=self._is_background_mode(),
                has_violation=has_violation,
                hide_preview=self.config.hide_camera_preview,
            )

    def showEvent(self, event) -> None:
        self._ever_shown = True
        super().showEvent(event)
        self._sync_worker_state()

    def hideEvent(self, event) -> None:
        super().hideEvent(event)
        self._sync_worker_state()

    def changeEvent(self, event) -> None:
        super().changeEvent(event)
        if event.type() == QEvent.Type.WindowStateChange:
            self._sync_worker_state()

    def start_calibration(self) -> None:
        if not self.is_monitoring:
            self.toggle_monitoring()
            if not self.is_monitoring:
                return
        self.calibrator.start(time.time())
        self.is_calibrating = True
        self._sync_worker_state(has_violation=False)
        self.calib_bar.setValue(0)
        self.calib_bar.setFormat("Lütfen dik oturun... (%p%)")
        self._set_status("Durum: Kalibrasyon yapılıyor")

    def _calibration_frame(self, kp, now: float) -> None:
        profile = self.calibrator.add_frame(kp, now)
        self.calib_bar.setValue(int(self.calibrator.progress * 100))
        if profile is not None:
            self.is_calibrating = False
            self._sync_worker_state(has_violation=False)
            self.db.save_calibration(profile)
            self.analyzer = self._build_analyzer(profile)
            self.calib_bar.setFormat("Kalibrasyon Tamamlandı")
            self._set_status("Durum: Kalibrasyon tamamlandı")
            self._logger.info("Kalibrasyon basariyla tamamlandi")
            self._notify_feedback("Kalibrasyon tamamlandı — kişisel referans duruşunuz kaydedildi.")
            return
        if self.calibrator.last_problem:
            self._set_status(f"Durum: {self.calibrator.last_problem}")
        else:
            self._set_status("Durum: Kalibrasyon yapılıyor")
        if self.calibrator.timed_out(now):
            self._fail_calibration(self.calibrator.last_problem)

    def _fail_calibration(self, reason: Optional[str]) -> None:
        # Önce bayrak indirilir: uyarı penceresi açıkken zamanlayıcı yeni kare işlemeye devam eder
        self.is_calibrating = False
        self._sync_worker_state(has_violation=False)
        if self.analyzer is not None:
            self.calib_bar.setValue(100)
            self.calib_bar.setFormat("Önceki Kalibrasyon Kullanılıyor")
        else:
            self.calib_bar.setValue(0)
            self.calib_bar.setFormat("Kalibrasyon Bekleniyor (%p%)")
        self._set_status("Durum: Kalibrasyon tamamlanamadı")
        self._logger.warning("Kalibrasyon zaman asimi nedeniyle tamamlanamadi")
        self._notify_feedback("Kalibrasyon tamamlanamadı.")
        seconds = int(self.calibrator.timeout_seconds)
        QMessageBox.warning(
            self,
            "Kalibrasyon Tamamlanamadı",
            f"{seconds} saniye içinde yeterli net görüntü alınamadı.\n\n"
            f"{reason or 'Yüzünüzün ve iki omzunuzun kamerada net göründüğünden emin olun.'}\n\n"
            "Hazır olduğunuzda 'Dik Duruş Kalibrasyonu Yap' düğmesine tekrar basın.",
        )

    def _on_camera_changed(self, _idx: int = 0) -> None:
        cam_idx = int(self.camera_cb.currentData())
        self.config.camera_index = cam_idx
        if not self.is_monitoring and self.detector is not None and hasattr(self.detector, "camera_index"):
            self.detector.camera_index = cam_idx
        self._save_preference("camera_index")
        if self._ui_ready:
            if self.is_monitoring:
                self._notify_feedback(
                    f"Kamera {cam_idx} seçildi — değişiklik bir sonraki başlatmada uygulanacak."
                )
            else:
                self._notify_feedback(f"Kamera seçimi kaydedildi: Kamera {cam_idx}.")

    def _on_hide_preview_toggled(self, checked: bool) -> None:
        self.config.hide_camera_preview = checked
        self._sync_worker_state()
        self._save_preference("hide_camera_preview")
        if self._ui_ready:
            durum = "etkinleştirildi" if checked else "kapatıldı"
            self._notify_feedback(f"Gizli önizleme {durum}.")

    def _on_alert_mode_changed(self, _idx: int = 0) -> None:
        mode = str(self.alert_mode_cb.currentData())
        self.config.alert_mode = mode
        self.notifier.set_mode(mode)
        self._save_preference("alert_mode")
        if self._ui_ready:
            self._notify_feedback(f"Uyarı şekli güncellendi: {self.alert_mode_cb.currentText()}.")

    def _on_interval_changed(self, _idx: int = 0) -> None:
        mins = int(self.interval_cb.currentData())
        self.config.static_posture_minutes = mins
        if self.analyzer:
            self.analyzer.static_posture_minutes = mins
        self._save_preference("static_posture_minutes")
        if self._ui_ready:
            self._notify_feedback(f"Sabit duruş uyarısı {mins} dakika olarak kaydedildi.")

    def _on_grace_changed(self, val: int) -> None:
        self.config.bad_posture_grace_seconds = float(val)
        if self.analyzer:
            self.analyzer.bad_posture_grace_seconds = float(val)
        self._save_preference("bad_posture_grace_seconds")
        if self._ui_ready:
            self._notify_feedback(f"Bozuk duruş toleransı {val} saniye olarak kaydedildi.")

    def _apply_alert_preferences(self) -> None:
        """Arayüzde seçili uyarı ve kamera tercihlerini yapılandırmaya yazar."""
        self._on_camera_changed()
        self._on_alert_mode_changed()
        self._on_interval_changed()
        self._on_grace_changed(self.grace_spin.value())

    def _on_theme_changed(self, _idx: int = 0) -> None:
        self.config.theme = str(self.theme_cb.currentData())
        self._save_preference("theme")
        self._apply_theme(self.config.theme)
        if self._ui_ready:
            self._notify_feedback(f"Görünüm teması değiştirildi: {self.theme_cb.currentText()}.")

    def _apply_theme(self, choice: str) -> None:
        """Seçilen temayı etkinleştirir ve açık pencereleri yeniden boyar."""
        set_palette(DARK if self._resolve_theme(choice) == "koyu" else LIGHT)
        self.setStyleSheet(app_stylesheet())
        # QPainter ile çizilen bileşenler stil sayfasından etkilenmez; elle yenilenir
        for widget in (getattr(self, "score_ring", None), getattr(self, "trend_chart", None)):
            if widget is not None:
                widget.update()

    @staticmethod
    def _resolve_theme(choice: str) -> str:
        """"sistem" seçiliyse işletim sisteminin açık/koyu ayarını okur."""
        if choice in ("acik", "koyu"):
            return choice
        try:
            from PyQt6.QtCore import Qt as _Qt
            from PyQt6.QtGui import QGuiApplication

            hints = QGuiApplication.styleHints()
            if hints.colorScheme() == _Qt.ColorScheme.Dark:
                return "koyu"
        except Exception:
            pass  # Qt 6.5 öncesi veya başsız ortam: açık tema
        return "acik"

    def _load_saved_preferences(self, cli_overrides: Iterable[str]) -> None:
        """Veri tabanındaki tercihleri yapılandırmaya uygular (KVKK silmesinden sonra boştur)."""
        overrides = set(cli_overrides)
        saved = self.db.get_preferences()
        for field_name, key, cast in PREFERENCE_FIELDS:
            if field_name in overrides or key not in saved:
                continue
            try:
                setattr(self.config, field_name, cast(saved[key]))
            except (TypeError, ValueError):
                continue  # Bozuk bir kayıt varsayılanın yerine geçmesin

    def _save_preference(self, field_name: str) -> None:
        """Yapılandırmadaki güncel değeri kalıcı ayarlara yazar."""
        for name, key, _cast in PREFERENCE_FIELDS:
            if name == field_name:
                value = getattr(self.config, name)
                self.db.save_preference(key, int(value) if isinstance(value, bool) else value)
                return

    def _process_frame(self) -> None:
        """Senkron yol: dedektörden bir kare çekip işler (thread'siz mod ve testler)."""
        try:
            frame, kp = self.detector.read()
        except Exception as exc:
            self._logger.error("Calisma zamani akis hatasi: %s", type(exc).__name__)
            self.stop_monitoring()
            QMessageBox.critical(
                self,
                "Çalışma Zamanı Hatası",
                f"Kamera veya poz kestirim akışı sırasında hata oluştu:\n\n{exc}",
            )
            return
        self._handle_frame(frame, kp)

    def _handle_frame(self, frame, kp, is_new_inference: bool = True) -> None:
        """Kareyi değerlendirir, kaydeder ve yalnızca görünürse ekrana çizer."""
        now = time.time()
        in_background = self._is_background_mode()

        if frame is None and not in_background and not self.config.hide_camera_preview:
            if self.is_calibrating and self.calibrator.timed_out(now):
                self._fail_calibration("Kameradan görüntü alınamıyor. Kameranın açık olduğunu kontrol edin.")
            return

        evaluation = self._last_evaluation

        try:
            if is_new_inference:
                if self.is_calibrating:
                    self._calibration_frame(kp, now)
                    evaluation = None
                    self._last_evaluation = None
                elif kp is not None and kp.is_reliable:
                    if self.analyzer is not None:
                        evaluation = self.analyzer.evaluate(kp, now)
                        self._last_evaluation = evaluation
                        has_viol = evaluation.primary_violation != ViolationType.NONE
                        self._sync_worker_state(has_violation=has_viol)

                        if not in_background:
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

            # Pencere simge durumundaysa, sistem tepsisindeyse veya başka sekmedeyse çizimi tamamen atla
            if not self._should_render_preview():
                return

            rendered = draw_posture_overlay(
                frame, kp, evaluation, hide_background=self.config.hide_camera_preview
            )
            rgb = cv2.cvtColor(rendered, cv2.COLOR_BGR2RGB)
            h, w, ch = rgb.shape
            qimg = QImage(rgb.data, w, h, ch * w, QImage.Format.Format_RGB888)
            pix = QPixmap.fromImage(qimg).scaled(
                self.video_label.size(),
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.FastTransformation,
            )
            self.video_label.setPixmap(pix)
        except Exception as exc:
            self._logger.error("Goruntu isleme hatasi: %s", type(exc).__name__)
            self.stop_monitoring()
            QMessageBox.critical(
                self,
                "Görüntü İşleme Hatası",
                f"Duruş değerlendirmesi sırasında beklenmedik bir hata oluştu:\n\n{exc}",
            )

    def _set_status(self, text: str) -> None:
        """Durum yazısını yalnızca metin değiştiğinde günceller."""
        self._shown_violation = None
        if text != self._shown_status_text:
            self._shown_status_text = text
            self.status_label.setText(text)

    def _update_metrics_ui(self, ev) -> None:
        # Halka her çıkarımda hedefe yaklaşır; ScoreRing aynı tam sayıdaysa yeniden boyamaz
        if self._display_score is None:
            self._display_score = float(ev.score)
        else:
            self._display_score += SCORE_SMOOTHING * (ev.score - self._display_score)
        self.score_ring.set_score(int(round(self._display_score)))

        # Durum yazısı yalnızca ihlal türü / metin değiştiğinde yeniden çizilir
        if ev.primary_violation != self._shown_violation:
            self._shown_violation = ev.primary_violation
            new_status = f"Durum: {VIOLATION_LABELS_TR[ev.primary_violation]}"
            if new_status != self._shown_status_text:
                self._shown_status_text = new_status
                self.status_label.setText(new_status)

        # Sayısal etiketler en sık METRIC_REFRESH_SECONDS aralığında ve yalnızca metin değiştiyse yenilenir
        if (ev.timestamp - self._last_metric_update) >= METRIC_REFRESH_SECONDS:
            self._last_metric_update = ev.timestamp
            new_metrics = (
                f"%{ev.nose_shoulder_drop_ratio * 100:.1f}",
                f"{ev.shoulder_width_ratio:.2f}x",
                f"{ev.shoulder_tilt_delta_deg:.1f}°",
            )
            if new_metrics != self._shown_metric_texts:
                m1, m2, m3 = new_metrics
                prev1, prev2, prev3 = self._shown_metric_texts
                if m1 != prev1:
                    self.m1_label.setText(m1)
                if m2 != prev2:
                    self.m2_label.setText(m2)
                if m3 != prev3:
                    self.m3_label.setText(m3)
                self._shown_metric_texts = new_metrics

        # Egzersiz önerisi yalnızca önerilen bölge / metin değişince güncellenir
        if ev.primary_violation == ViolationType.NONE:
            self._shown_region = None
        elif ev.recommended_region != self._shown_region:
            self._shown_region = ev.recommended_region
            ex = get_exercises_for_region(ev.recommended_region)[0]
            new_ex_text = f"<b>{ex.title}</b> ({ex.duration_sec} sn): {ex.description}"
            if new_ex_text != self._shown_quick_ex_text:
                self._shown_quick_ex_text = new_ex_text
                self.quick_ex_label.setText(new_ex_text)

    def _on_exercise_completed(self, code: str) -> None:
        """Geri sayım bittiğinde kart bu sinyali yayar; kayıt günlüğe işlenir."""
        self.db.log_exercise_completed(code)
        self._refresh_reports()
        self._logger.info("Egzersiz tamamlandi (kod=%s)", code)
        self._notify_feedback("Egzersiz tamamlandı — kayıt günlük raporunuza eklendi.")
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.tray.showMessage(
                "Egzersiz Tamamlandı",
                "Kayıt günlük raporunuza eklendi.",
                QSystemTrayIcon.MessageIcon.Information,
                3000,
            )

    def export_report_csv(self, target_path: Optional[Path] = None) -> int:
        """Duruş kayıtlarını UTF-8 BOM CSV olarak dışa aktarır ve yazılan satır sayısını döndürür."""
        # QPushButton.clicked sinyali bool argüman geçebildiği için filtrele
        if isinstance(target_path, bool):
            target_path = None

        if self.db.count_logs() == 0:
            self._notify_feedback("Dışa aktarılacak duruş kaydı bulunmuyor.")
            QMessageBox.information(
                self,
                "Kayıt Bulunamadı",
                "Dışa aktarılacak duruş kaydı henüz bulunmuyor.\n"
                "Kamerayı başlatıp izleme yaptıktan sonra CSV olarak kaydedebilirsiniz.",
            )
            return 0

        if target_path is None:
            default_name = f"durus_raporu_{datetime.now().strftime('%Y-%m-%d')}.csv"
            chosen, _ = QFileDialog.getSaveFileName(
                self,
                "Duruş Raporunu CSV Olarak Dışa Aktar",
                default_name,
                "CSV Dosyası (*.csv)",
            )
            if not chosen:
                return 0
            target_path = Path(chosen)

        try:
            count = self.db.export_logs_csv(Path(target_path))
            self._logger.info("CSV rapor disa aktarildi (kayit_sayisi=%d)", count)
            self._notify_feedback(f"{count} duruş kaydı CSV olarak dışa aktarıldı.")
            return count
        except OSError as exc:
            self._logger.error("CSV disa aktarma hatasi: %s", type(exc).__name__)
            QMessageBox.critical(
                self,
                "Dışa Aktarma Hatası",
                f"CSV dosyası kaydedilemedi:\n\n{exc}",
            )
            return 0

    def _refresh_reports(self) -> None:
        """Rapor sekmesindeki günlük ve haftalık özetleri birlikte yeniler."""
        # Dönüş değerleri kullanılır; aynı özetler ikinci kez sorgulanmasın
        has_today = self._refresh_daily_report()
        has_week = self._refresh_weekly_report()
        self._update_report_visibility(has_today or has_week)

    def _update_report_visibility(self, has_data: bool) -> None:
        """Hiç kayıt yoksa rapor blokları yerine boş durum gösterilir."""
        self.report_empty.setVisible(not has_data)
        self.report_label.setVisible(has_data)
        self._weekly_card.setVisible(has_data)

    def _start_from_empty_state(self) -> None:
        """Boş durumdaki düğme: canlı sekmeye geçip izlemeyi başlatır."""
        self._tabs.setCurrentIndex(0)
        if not self.is_monitoring:
            self.toggle_monitoring()

    def _refresh_daily_report(self) -> bool:
        """Günlük özeti yazar; bugün için kayıt varsa True döner."""
        s = self.db.get_daily_summary(sample_seconds=self.config.log_interval_seconds)
        if s["kayit_sayisi"] == 0:
            self.report_label.setText(
                f"<b>Tarih:</b> {s['tarih_tr']}<br><br>"
                "Bugün için henüz duruş kaydı yok. Kamerayı başlatıp izleme yaptıkça "
                "rapor burada oluşur.<br>"
                f"<b>Tamamlanan Egzersiz:</b> {s['tamamlanan_egzersiz']}"
            )
            return False

        violations = sorted(s["ihlal_sureleri_sn"].items(), key=lambda kv: kv[1], reverse=True)
        violation_lines = "".join(
            f"&nbsp;&nbsp;• {self._violation_label(code)}: {_format_duration(sec)}<br>"
            for code, sec in violations
        ) or "&nbsp;&nbsp;• Yok — tebrikler!<br>"
        hourly = " &nbsp;·&nbsp; ".join(
            f"{hour:02d}:00 <b style='color:{score_color(avg)}'>{avg}</b>"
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
        return True

    def _refresh_weekly_report(self) -> bool:
        """Haftalık eğilimi çizer; aralıkta izlenen gün varsa True döner."""
        w = self.db.get_weekly_summary(sample_seconds=self.config.log_interval_seconds)

        # Grafik, kaydı olmayan günleri de alır; boş günler soluk iz olarak çizilir
        self.trend_chart.set_days(
            [
                (
                    WEEKDAYS_TR[datetime.strptime(day["tarih"], "%Y-%m-%d").weekday()],
                    day["ortalama_skor"] if day["kayit_sayisi"] else None,
                )
                for day in w["gunler"]
            ]
        )

        header = f"<b>Son 7 Gün</b> &nbsp;·&nbsp; {w['baslangic_tr']} – {w['bitis_tr']}"
        if w["izlenen_gun"] == 0:
            self.weekly_label.setText(
                header + "<br><br>Bu aralıkta henüz kayıt yok. Birkaç gün izleme "
                "yaptıkça haftalık eğiliminiz burada oluşur."
            )
            return False

        self.weekly_label.setText(
            header
            + "<br><br>"
            + f"<b>Haftalık Ortalama:</b> {w['ortalama_skor']} / 100 &nbsp;&nbsp; "
            + f"<b>İzlenen Gün:</b> {w['izlenen_gun']} / 7<br>"
            + f"<b>Toplam İzleme:</b> {_format_duration(w['izleme_sn'])} &nbsp;&nbsp; "
            + f"<b>Düzgün Duruş:</b> %{w['duzgun_yuzde']}<br>"
            + f"<b>Gönderilen Uyarı:</b> {w['toplam_uyari']} &nbsp;&nbsp; "
            + f"<b>Tamamlanan Egzersiz:</b> {w['tamamlanan_egzersiz']}"
        )
        return True

    def _add_page(self, page: QWidget, label: str) -> None:
        """Sayfayı yığına ekler ve kenar çubuğuna gezinme düğmesini yerleştirir."""
        index = self._tabs.addWidget(page)
        button = QPushButton(label)
        button.setObjectName("NavItem")
        button.setCheckable(True)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.clicked.connect(lambda _checked, i=index: self._tabs.setCurrentIndex(i))
        self._nav_box.addWidget(button)
        self._nav_buttons.append(button)
        if index == 0:
            button.setChecked(True)

    def _sync_nav(self, index: int) -> None:
        """Etkin sayfanın gezinme düğmesini işaretler."""
        for position, button in enumerate(self._nav_buttons):
            button.setChecked(position == index)

    def _on_tab_changed(self, index: int) -> None:
        # Pencere kapanırken Qt sekmeleri silerken de bu sinyali gönderir; o anda
        # veri tabanı kapalı olduğundan rapor yenilenmez.
        if self._closing:
            return
        self._sync_nav(index)
        if self._tabs.widget(index) is self._report_tab:
            self._refresh_reports()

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
            "Tüm duruş logları, kalibrasyon profili, egzersiz geçmişi, kayıtlı "
            "tercihler ve yerel olay günlükleri kalıcı olarak silinsin mi?",
        )
        if ans == QMessageBox.StandardButton.Yes:
            self.stop_monitoring()
            self.db.delete_all_user_data()
            self.analyzer = None
            self.config.camera_index = 0
            _select_by_data(self.camera_cb, 0, fallback_index=0)
            self.calib_bar.setValue(0)
            self.calib_bar.setFormat("Kalibrasyon Bekleniyor (%p%)")
            self._refresh_reports()
            self._notify_feedback("Tüm yerel veriler ve olay günlükleri kalıcı olarak silindi.")
            QMessageBox.information(self, "Silindi", "Tüm yerel verileriniz kalıcı olarak silindi.")

    def closeEvent(self, event) -> None:
        self._closing = True
        # stop_monitoring işçiyi durdurup thread'in bitmesini bekler
        self.stop_monitoring()
        self.db.close()
        close_log_handlers(self.config.db_path.parent)
        super().closeEvent(event)
