"""
Yerel SQLite veri depolama katmanı (Tablo 7 ve DFD-1: D1, D2, D3).

Gizlilik ilkesi (NFR-02):
- Yalnızca zaman damgalı duruş skorları, ihlal türleri, kalibrasyon referansı,
  tamamlanan egzersiz kayıtları ve kullanıcının uyarı tercihleri saklanır.
- Ham kamera kareleri kesinlikle veri tabanına veya diske yazılmaz.
- KVKK kapsamında tek komutla tüm kullanıcı verileri kalıcı olarak silinebilir.
"""

from __future__ import annotations

import csv
import sqlite3
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from src.exercises import EXERCISE_CATALOG
from src.logger import wipe_log_files
from src.posture_metrics import (
    CalibrationProfile,
    PostureEvaluation,
    VIOLATION_LABELS_TR,
    ViolationType,
)

GOOD_SCORE = 75  # Arayüzde yeşil gösterilen skor; bu ve üstü "düzgün duruş" sayılır


def _local_day_bounds(day: date) -> Tuple[datetime, datetime]:
    """Bilgisayarın yerel saatine göre günün başlangıç ve bitişi (saat dilimli)."""
    start = datetime.combine(day, datetime.min.time()).astimezone()
    end = datetime.combine(day + timedelta(days=1), datetime.min.time()).astimezone()
    return start, end


def _utc_date_range(start: datetime, end: datetime) -> Tuple[str, str]:
    """Yerel gün aralığını kapsayan UTC tarih aralığı (tarih sütunu UTC tutuluyor)."""
    return (
        start.astimezone(timezone.utc).strftime("%Y-%m-%d"),
        end.astimezone(timezone.utc).strftime("%Y-%m-%d"),
    )


class LocalDatabase:
    def __init__(self, db_path: Path) -> None:
        self.db_path = Path(db_path)
        if str(self.db_path) != ":memory:":
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._configure_pragmas()
        self._init_schema()

    @property
    def conn(self) -> sqlite3.Connection:
        return self._conn

    def _configure_pragmas(self) -> None:
        """Eşzamanlı okuma/yazma dayanıklılığı için WAL kipini (güvenli yedeklemeyle) etkinleştirir."""
        for pragma in (
            "PRAGMA foreign_keys = ON;",
            "PRAGMA journal_mode = WAL;",
            "PRAGMA synchronous = NORMAL;",
        ):
            try:
                self._conn.execute(pragma)
            except sqlite3.Error:
                pass

    def _init_schema(self) -> None:
        cur = self._conn.cursor()
        cur.executescript(
            """
            CREATE TABLE IF NOT EXISTS kvkk_onay (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                onaylandi INTEGER NOT NULL,
                onay_tarihi TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS kalibrasyon_profili (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                burun_omuz_mesafesi REAL NOT NULL,
                omuz_genisligi REAL NOT NULL,
                omuz_egim_acisi REAL NOT NULL,
                olusturma_tarihi TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS durus_loglari (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                zaman_damgasi TEXT NOT NULL,
                tarih TEXT NOT NULL,
                durus_skoru INTEGER NOT NULL,
                burun_omuz_dusus REAL NOT NULL,
                omuz_genislik_orani REAL NOT NULL,
                omuz_egim_farki REAL NOT NULL,
                ihlal_turu TEXT NOT NULL,
                uyari_gonderildi INTEGER NOT NULL DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS egzersiz (
                kod TEXT PRIMARY KEY,
                baslik TEXT NOT NULL,
                bolge TEXT NOT NULL,
                sure_sn INTEGER NOT NULL,
                aciklama TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS egzersiz_gecmisi (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                egzersiz_kodu TEXT NOT NULL,
                tamamlanma_tarihi TEXT NOT NULL,
                FOREIGN KEY (egzersiz_kodu) REFERENCES egzersiz(kod)
            );

            CREATE TABLE IF NOT EXISTS ayarlar (
                anahtar TEXT PRIMARY KEY,
                deger TEXT NOT NULL,
                guncelleme_tarihi TEXT NOT NULL
            );

            -- Günlük ve haftalık rapor sorguları tarih sütunu üzerinden tarar;
            -- 8 saatlik bir oturum ~480 kayıt bıraktığı için indeks gerekir.
            CREATE INDEX IF NOT EXISTS idx_durus_loglari_tarih
                ON durus_loglari(tarih);
            CREATE INDEX IF NOT EXISTS idx_egzersiz_gecmisi_tarih
                ON egzersiz_gecmisi(tamamlanma_tarihi);
            """
        )
        # D3 egzersiz kataloğunu tek atomik transaction içinde doldur
        with self.conn:
            for ex in EXERCISE_CATALOG:
                self.conn.execute(
                    """
                    INSERT OR IGNORE INTO egzersiz (kod, baslik, bolge, sure_sn, aciklama)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (ex.code, ex.title, ex.region, ex.duration_sec, ex.description),
                )

    # --- KVKK Rıza Yönetimi (FR-01) ---
    def has_kvkk_consent(self) -> bool:
        row = self._conn.execute(
            "SELECT onaylandi FROM kvkk_onay ORDER BY id DESC LIMIT 1"
        ).fetchone()
        return bool(row and row["onaylandi"] == 1)

    def set_kvkk_consent(self, approved: bool) -> None:
        with self.conn:
            self.conn.execute(
                "INSERT INTO kvkk_onay (onaylandi, onay_tarihi) VALUES (?, ?)",
                (1 if approved else 0, datetime.now(timezone.utc).isoformat()),
            )

    # --- D1: Kalibrasyon Profili (FR-02) ---
    def save_calibration(self, profile: CalibrationProfile) -> int:
        with self.conn:
            cur = self.conn.execute(
                """
                INSERT INTO kalibrasyon_profili
                    (burun_omuz_mesafesi, omuz_genisligi, omuz_egim_acisi, olusturma_tarihi)
                VALUES (?, ?, ?, ?)
                """,
                (
                    profile.baseline_nose_shoulder_dist,
                    profile.baseline_shoulder_width,
                    profile.baseline_shoulder_tilt_deg,
                    profile.created_at,
                ),
            )
        profile.profile_id = int(cur.lastrowid)
        return profile.profile_id

    def get_latest_calibration(self) -> Optional[CalibrationProfile]:
        row = self._conn.execute(
            "SELECT * FROM kalibrasyon_profili ORDER BY id DESC LIMIT 1"
        ).fetchone()
        if not row:
            return None
        return CalibrationProfile(
            profile_id=row["id"],
            baseline_nose_shoulder_dist=float(row["burun_omuz_mesafesi"]),
            baseline_shoulder_width=float(row["omuz_genisligi"]),
            baseline_shoulder_tilt_deg=float(row["omuz_egim_acisi"]),
            created_at=str(row["olusturma_tarihi"]),
        )

    # --- D2: Duruş Logları (FR-07) ---
    def log_evaluation(self, ev: PostureEvaluation) -> int:
        dt = datetime.fromtimestamp(ev.timestamp, tz=timezone.utc)
        with self.conn:
            cur = self.conn.execute(
                """
                INSERT INTO durus_loglari (
                    zaman_damgasi, tarih, durus_skoru, burun_omuz_dusus,
                    omuz_genislik_orani, omuz_egim_farki, ihlal_turu, uyari_gonderildi
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    dt.isoformat(),
                    dt.strftime("%Y-%m-%d"),
                    ev.score,
                    ev.nose_shoulder_drop_ratio,
                    ev.shoulder_width_ratio,
                    ev.shoulder_tilt_delta_deg,
                    ev.primary_violation.value,
                    1 if ev.should_alert else 0,
                ),
            )
        return int(cur.lastrowid)

    def log_exercise_completed(self, exercise_code: str) -> None:
        with self.conn:
            self.conn.execute(
                "INSERT INTO egzersiz_gecmisi (egzersiz_kodu, tamamlanma_tarihi) VALUES (?, ?)",
                (exercise_code, datetime.now(timezone.utc).isoformat()),
            )

    def get_daily_summary(
        self, date_str: Optional[str] = None, sample_seconds: float = 60.0
    ) -> Dict[str, Any]:
        """
        Yerel saate göre bir günün özeti. date_str "YYYY-AA-GG" biçimindedir.

        Kayıtlar yaklaşık sample_seconds aralıkla alınır. Her kayıt bir sonrakine kadar
        geçen süreyi temsil eder; iki kayıt arası 2 aralıktan uzunsa izleme durdurulmuş
        sayılır ve o kayıt yalnızca bir aralık kadar süre alır.
        """
        day = datetime.strptime(date_str, "%Y-%m-%d").date() if date_str else date.today()
        start, end = _local_day_bounds(day)
        utc_from, utc_to = _utc_date_range(start, end)

        rows = self._conn.execute(
            """
            SELECT zaman_damgasi, durus_skoru, ihlal_turu, uyari_gonderildi
            FROM durus_loglari WHERE tarih BETWEEN ? AND ?
            """,
            (utc_from, utc_to),
        ).fetchall()
        points = sorted(
            (
                (ts, r)
                for r in rows
                if start <= (ts := datetime.fromisoformat(r["zaman_damgasi"])) < end
            ),
            key=lambda p: p[0],  # Aynı zamanlı kayıtlarda satırlar karşılaştırılamaz
        )

        max_gap = 2 * sample_seconds
        monitored = good = streak = best_streak = 0.0
        violation_seconds: Dict[str, float] = defaultdict(float)
        hourly: Dict[int, List[int]] = defaultdict(list)
        for i, (ts, r) in enumerate(points):
            gap = (points[i + 1][0] - ts).total_seconds() if i + 1 < len(points) else sample_seconds
            continuous = gap <= max_gap
            duration = gap if continuous else sample_seconds

            monitored += duration
            hourly[ts.astimezone().hour].append(r["durus_skoru"])
            if r["ihlal_turu"] != "none":
                violation_seconds[r["ihlal_turu"]] += duration
            if r["durus_skoru"] >= GOOD_SCORE:
                good += duration
                streak += duration
                best_streak = max(best_streak, streak)
            else:
                streak = 0.0
            if not continuous:
                streak = 0.0

        scores = [r["durus_skoru"] for _, r in points]
        exercises = self._conn.execute(
            "SELECT tamamlanma_tarihi FROM egzersiz_gecmisi WHERE substr(tamamlanma_tarihi, 1, 10) BETWEEN ? AND ?",
            (utc_from, utc_to),
        ).fetchall()
        exercise_count = sum(
            1 for e in exercises if start <= datetime.fromisoformat(e["tamamlanma_tarihi"]) < end
        )
        top_violation = max(violation_seconds, key=violation_seconds.get, default="none")

        return {
            "tarih": day.strftime("%Y-%m-%d"),
            "tarih_tr": day.strftime("%d.%m.%Y"),
            "kayit_sayisi": len(points),
            "ortalama_skor": round(sum(scores) / len(scores), 1) if scores else 0.0,
            "min_skor": min(scores, default=0),
            "toplam_uyari": sum(r["uyari_gonderildi"] for _, r in points),
            "ihlal_sayisi": sum(1 for _, r in points if r["ihlal_turu"] != "none"),
            "en_sik_ihlal": top_violation,
            "tamamlanan_egzersiz": exercise_count,
            # 5. adım: süre ve dağılım bilgileri (saniye cinsinden)
            "izleme_sn": round(monitored),
            "duzgun_sn": round(good),
            "duzgun_yuzde": round(100 * good / monitored) if monitored else 0,
            "en_uzun_seri_sn": round(best_streak),
            "ihlal_sureleri_sn": {k: round(v) for k, v in violation_seconds.items()},
            "saatlik_ortalama": {h: round(sum(v) / len(v)) for h, v in sorted(hourly.items())},
        }

    def get_weekly_summary(
        self,
        end_date: Optional[str] = None,
        days: int = 7,
        sample_seconds: float = 60.0,
    ) -> Dict[str, Any]:
        """
        Son `days` günün (varsayılan 7) günlük özetlerini ve haftalık toplamlarını verir.

        "gunler" listesi eskiden yeniye sıralıdır ve kayıt bulunmayan günleri de
        içerir; böylece rapordaki eğilim grafiği boş günleri atlamaz.
        """
        end_day = datetime.strptime(end_date, "%Y-%m-%d").date() if end_date else date.today()
        span = max(1, days)
        daily = [
            self.get_daily_summary(
                (end_day - timedelta(days=offset)).strftime("%Y-%m-%d"), sample_seconds
            )
            for offset in range(span - 1, -1, -1)
        ]

        monitored = sum(d["izleme_sn"] for d in daily)
        good = sum(d["duzgun_sn"] for d in daily)
        active = [d for d in daily if d["kayit_sayisi"]]
        # Ortalama skor gün sayısına değil kayıt sayısına göre ağırlıklandırılır;
        # 10 dakikalık bir gün, 8 saatlik günle aynı ağırlığı almamalı.
        total_records = sum(d["kayit_sayisi"] for d in active)
        weighted = sum(d["ortalama_skor"] * d["kayit_sayisi"] for d in active)

        violation_seconds: Dict[str, float] = defaultdict(float)
        for d in daily:
            for code, seconds in d["ihlal_sureleri_sn"].items():
                violation_seconds[code] += seconds

        return {
            "baslangic": daily[0]["tarih"],
            "bitis": daily[-1]["tarih"],
            "baslangic_tr": daily[0]["tarih_tr"],
            "bitis_tr": daily[-1]["tarih_tr"],
            "gunler": daily,
            "izlenen_gun": len(active),
            "izleme_sn": monitored,
            "duzgun_sn": good,
            "duzgun_yuzde": round(100 * good / monitored) if monitored else 0,
            "ortalama_skor": round(weighted / total_records, 1) if total_records else 0.0,
            "en_iyi_gun": max(active, key=lambda d: d["ortalama_skor"])["tarih"] if active else None,
            "en_kotu_gun": min(active, key=lambda d: d["ortalama_skor"])["tarih"] if active else None,
            "en_uzun_seri_sn": max((d["en_uzun_seri_sn"] for d in daily), default=0),
            "ihlal_sureleri_sn": {k: round(v) for k, v in violation_seconds.items()},
            "toplam_uyari": sum(d["toplam_uyari"] for d in daily),
            "tamamlanan_egzersiz": sum(d["tamamlanan_egzersiz"] for d in daily),
        }

    def count_logs(self) -> int:
        row = self._conn.execute("SELECT COUNT(*) AS adet FROM durus_loglari").fetchone()
        return int(row["adet"] or 0)

    def export_logs_csv(self, output_path: Path) -> int:
        """
        Tüm duruş kayıtlarını Excel Türkçe uyumlu UTF-8 BOM (utf-8-sig) biçiminde
        CSV dosyasına aktarır ve yazılan kayıt sayısını döndürür.
        """
        target = Path(output_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        rows = self._conn.execute(
            """
            SELECT
                zaman_damgasi,
                durus_skoru,
                ihlal_turu,
                burun_omuz_dusus,
                omuz_genislik_orani,
                omuz_egim_farki,
                uyari_gonderildi
            FROM durus_loglari
            ORDER BY zaman_damgasi ASC, id ASC
            """
        ).fetchall()

        with target.open("w", encoding="utf-8-sig", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(
                [
                    "Tarih/Saat (Yerel)",
                    "Duruş Skoru (0-100)",
                    "Birincil İhlal",
                    "Burun-Omuz Düşüşü (%)",
                    "Omuz Genişliği Oranı (x)",
                    "Omuz Eğim Farkı (°)",
                    "Uyarı Gönderildi",
                ]
            )
            for r in rows:
                try:
                    local_dt = datetime.fromisoformat(r["zaman_damgasi"]).astimezone()
                    ts_str = local_dt.strftime("%Y-%m-%d %H:%M:%S")
                except ValueError:
                    ts_str = str(r["zaman_damgasi"])
                code = str(r["ihlal_turu"])
                try:
                    viol_tr = VIOLATION_LABELS_TR[ViolationType(code)]
                except ValueError:
                    viol_tr = code
                writer.writerow(
                    [
                        ts_str,
                        int(r["durus_skoru"]),
                        viol_tr,
                        f"{float(r['burun_omuz_dusus']) * 100.0:.1f}",
                        f"{float(r['omuz_genislik_orani']):.2f}",
                        f"{float(r['omuz_egim_farki']):.1f}",
                        "Evet" if int(r["uyari_gonderildi"]) else "Hayır",
                    ]
                )
        return len(rows)

    def get_recent_logs(self, limit: int = 30) -> List[Dict[str, Any]]:
        rows = self._conn.execute(
            "SELECT * FROM durus_loglari ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
        return [dict(r) for r in rows]

    # --- Kullanıcı Tercihleri (uygulama yeniden açıldığında korunur) ---
    def get_preferences(self) -> Dict[str, str]:
        """Kayıtlı uyarı ve gizlilik tercihlerini anahtar-değer olarak döndürür."""
        rows = self._conn.execute("SELECT anahtar, deger FROM ayarlar").fetchall()
        return {str(r["anahtar"]): str(r["deger"]) for r in rows}

    def save_preference(self, key: str, value: Any) -> None:
        """Tek bir tercihi atomik olarak yazar; anahtar kayıtlıysa değerini günceller."""
        with self.conn:
            self.conn.execute(
                """
                INSERT INTO ayarlar (anahtar, deger, guncelleme_tarihi) VALUES (?, ?, ?)
                ON CONFLICT(anahtar) DO UPDATE SET
                    deger = excluded.deger,
                    guncelleme_tarihi = excluded.guncelleme_tarihi
                """,
                (key, str(value), datetime.now(timezone.utc).isoformat()),
            )

    # --- KVKK Veri Silme Hakkı (FR-06) ---
    def delete_all_user_data(self) -> None:
        """
        Tüm kullanıcı tablolarını tek bir atomik transaction içinde temizler;
        herhangi bir adımda hata oluşursa otomatik ROLLBACK ile veri bütünlüğü korunur.
        Ardından aynı dizindeki yerel olay günlüklerini (ergonomi.log*) siler.
        """
        with self.conn:
            self.conn.execute("DELETE FROM durus_loglari")
            self.conn.execute("DELETE FROM kalibrasyon_profili")
            self.conn.execute("DELETE FROM egzersiz_gecmisi")
            self.conn.execute("DELETE FROM kvkk_onay")
            self.conn.execute("DELETE FROM ayarlar")
        if str(self.db_path) != ":memory:":
            wipe_log_files(self.db_path.parent)

    def close(self) -> None:
        self._conn.close()
