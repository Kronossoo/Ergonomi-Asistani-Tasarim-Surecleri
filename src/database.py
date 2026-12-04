"""
Yerel SQLite veri depolama katmanı (Tablo 7 ve DFD-1: D1, D2, D3).

Gizlilik ilkesi (NFR-02):
- Yalnızca zaman damgalı duruş skorları, ihlal türleri, kalibrasyon referansı
  ve tamamlanan egzersiz kayıtları saklanır.
- Ham kamera kareleri kesinlikle veri tabanına veya diske yazılmaz.
- KVKK kapsamında tek komutla tüm kullanıcı verileri kalıcı olarak silinebilir.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from src.exercises import EXERCISE_CATALOG
from src.posture_metrics import CalibrationProfile, PostureEvaluation


class LocalDatabase:
    def __init__(self, db_path: Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._init_schema()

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
            """
        )
        # D3 egzersiz kataloğunu başlangıçta doldur
        for ex in EXERCISE_CATALOG:
            cur.execute(
                """
                INSERT OR IGNORE INTO egzersiz (kod, baslik, bolge, sure_sn, aciklama)
                VALUES (?, ?, ?, ?, ?)
                """,
                (ex.code, ex.title, ex.region, ex.duration_sec, ex.description),
            )
        self._conn.commit()

    # --- KVKK Rıza Yönetimi (FR-01) ---
    def has_kvkk_consent(self) -> bool:
        row = self._conn.execute(
            "SELECT onaylandi FROM kvkk_onay ORDER BY id DESC LIMIT 1"
        ).fetchone()
        return bool(row and row["onaylandi"] == 1)

    def set_kvkk_consent(self, approved: bool) -> None:
        self._conn.execute(
            "INSERT INTO kvkk_onay (onaylandi, onay_tarihi) VALUES (?, ?)",
            (1 if approved else 0, datetime.now(timezone.utc).isoformat()),
        )
        self._conn.commit()

    # --- D1: Kalibrasyon Profili (FR-02) ---
    def save_calibration(self, profile: CalibrationProfile) -> int:
        cur = self._conn.execute(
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
        self._conn.commit()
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
        cur = self._conn.execute(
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
        self._conn.commit()
        return int(cur.lastrowid)

    def log_exercise_completed(self, exercise_code: str) -> None:
        self._conn.execute(
            "INSERT INTO egzersiz_gecmisi (egzersiz_kodu, tamamlanma_tarihi) VALUES (?, ?)",
            (exercise_code, datetime.now(timezone.utc).isoformat()),
        )
        self._conn.commit()

    def get_daily_summary(self, date_str: Optional[str] = None) -> Dict[str, Any]:
        target_date = date_str or datetime.now(timezone.utc).strftime("%Y-%m-%d")
        agg = self._conn.execute(
            """
            SELECT
                COUNT(*) AS kayit_sayisi,
                AVG(durus_skoru) AS ort_skor,
                MIN(durus_skoru) AS min_skor,
                SUM(uyari_gonderildi) AS toplam_uyari,
                SUM(CASE WHEN ihlal_turu != 'none' THEN 1 ELSE 0 END) AS ihlal_sayisi
            FROM durus_loglari
            WHERE tarih = ?
            """,
            (target_date,),
        ).fetchone()

        top_row = self._conn.execute(
            """
            SELECT ihlal_turu, COUNT(*) AS adet
            FROM durus_loglari
            WHERE tarih = ? AND ihlal_turu != 'none'
            GROUP BY ihlal_turu
            ORDER BY adet DESC
            LIMIT 1
            """,
            (target_date,),
        ).fetchone()

        ex_row = self._conn.execute(
            "SELECT COUNT(*) AS adet FROM egzersiz_gecmisi WHERE tamamlanma_tarihi LIKE ?",
            (f"{target_date}%",),
        ).fetchone()

        return {
            "tarih": target_date,
            "kayit_sayisi": int(agg["kayit_sayisi"] or 0),
            "ortalama_skor": round(float(agg["ort_skor"] or 0.0), 1),
            "min_skor": int(agg["min_skor"] or 0),
            "toplam_uyari": int(agg["toplam_uyari"] or 0),
            "ihlal_sayisi": int(agg["ihlal_sayisi"] or 0),
            "en_sik_ihlal": str(top_row["ihlal_turu"]) if top_row else "none",
            "tamamlanan_egzersiz": int(ex_row["adet"] or 0),
        }

    def get_recent_logs(self, limit: int = 30) -> List[Dict[str, Any]]:
        rows = self._conn.execute(
            "SELECT * FROM durus_loglari ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
        return [dict(r) for r in rows]

    # --- KVKK Veri Silme Hakkı (FR-06) ---
    def delete_all_user_data(self) -> None:
        self._conn.executescript(
            """
            DELETE FROM durus_loglari;
            DELETE FROM kalibrasyon_profili;
            DELETE FROM egzersiz_gecmisi;
            DELETE FROM kvkk_onay;
            """
        )
        self._conn.commit()

    def close(self) -> None:
        self._conn.close()
