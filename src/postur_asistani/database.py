"""Yerel veri depoları (VT1, VT2, VT3) — SQLite.

- VT1 ``kalibrasyon_profili``: kullanıcı, rıza, referans değerler ve ayarlar
- VT2 ``durus_loglari``: dakikalık duruş skorları ve ihlaller
- VT3 ``egzersiz`` ve ``egzersiz_gecmisi``: egzersiz rehberi ve önerilme geçmişi

Ham kamera kareleri hiçbir tabloda saklanmaz (İG-07).
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Dict, List, Optional, Union

from .config import VARSAYILAN
from .metrics import Gostergeler

SEMA = """
CREATE TABLE IF NOT EXISTS kalibrasyon_profili (
    id                  INTEGER PRIMARY KEY CHECK (id = 1),
    kullanici_adi       TEXT,
    riza_tarihi         TEXT,
    ref_burun_omuz      REAL,
    ref_omuz_genislik   REAL,
    ref_omuz_egim       REAL,
    kalibrasyon_tarihi  TEXT,
    uyari_gecikmesi_sn  INTEGER NOT NULL DEFAULT {gecikme},
    tekrar_araligi_sn   INTEGER NOT NULL DEFAULT {tekrar},
    ses_acik            INTEGER NOT NULL DEFAULT {ses}
);

CREATE TABLE IF NOT EXISTS durus_loglari (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    zaman         TEXT NOT NULL,
    kayit_turu    TEXT NOT NULL CHECK (kayit_turu IN ('skor', 'ihlal')),
    skor          INTEGER,
    ihlal_turu    TEXT,
    ihlal_suresi  REAL
);
CREATE INDEX IF NOT EXISTS ix_durus_loglari_zaman ON durus_loglari(zaman);

CREATE TABLE IF NOT EXISTS egzersiz (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    ad           TEXT NOT NULL UNIQUE,
    hedef_bolge  TEXT NOT NULL,
    ihlal_turu   TEXT NOT NULL,
    aciklama     TEXT NOT NULL,
    sure_sn      INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS egzersiz_gecmisi (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    egzersiz_id    INTEGER NOT NULL REFERENCES egzersiz(id) ON DELETE CASCADE,
    onerilme       TEXT NOT NULL,
    tamamlanma     TEXT
);
""".format(gecikme=VARSAYILAN.uyari_gecikmesi_sn, tekrar=VARSAYILAN.tekrar_araligi_sn,
           ses=int(VARSAYILAN.ses_acik))


@dataclass
class Profil:
    kullanici_adi: Optional[str]
    riza_tarihi: Optional[str]
    referans: Optional[Gostergeler]
    uyari_gecikmesi_sn: int
    tekrar_araligi_sn: int
    ses_acik: bool

    @property
    def riza_var(self) -> bool:
        return self.riza_tarihi is not None

    @property
    def kalibre(self) -> bool:
        return self.referans is not None


def _simdi() -> str:
    return datetime.now().isoformat(timespec="seconds")


class Veritabani:
    def __init__(self, yol: Union[str, Path]):
        self.yol = str(yol)
        self.baglanti = sqlite3.connect(self.yol, check_same_thread=False)
        self.baglanti.row_factory = sqlite3.Row
        self.baglanti.execute("PRAGMA foreign_keys = ON")
        self.baglanti.executescript(SEMA)
        self.baglanti.execute("INSERT OR IGNORE INTO kalibrasyon_profili (id) VALUES (1)")
        self.baglanti.commit()
        from .exercises import varsayilan_egzersizleri_yukle
        varsayilan_egzersizleri_yukle(self)

    def kapat(self) -> None:
        self.baglanti.close()

    # ---------- VT1: profil, rıza, kalibrasyon, ayarlar ----------
    def profil(self) -> Profil:
        r = self.baglanti.execute("SELECT * FROM kalibrasyon_profili WHERE id = 1").fetchone()
        referans = None
        if r["ref_burun_omuz"] is not None:
            referans = Gostergeler(r["ref_burun_omuz"], r["ref_omuz_genislik"], r["ref_omuz_egim"])
        return Profil(
            kullanici_adi=r["kullanici_adi"], riza_tarihi=r["riza_tarihi"], referans=referans,
            uyari_gecikmesi_sn=r["uyari_gecikmesi_sn"], tekrar_araligi_sn=r["tekrar_araligi_sn"],
            ses_acik=bool(r["ses_acik"]),
        )

    def riza_kaydet(self, kullanici_adi: str) -> None:
        self.baglanti.execute(
            "UPDATE kalibrasyon_profili SET kullanici_adi = ?, riza_tarihi = ? WHERE id = 1",
            (kullanici_adi.strip() or None, _simdi()),
        )
        self.baglanti.commit()

    def referans_kaydet(self, ref: Gostergeler) -> None:
        self.baglanti.execute(
            "UPDATE kalibrasyon_profili SET ref_burun_omuz = ?, ref_omuz_genislik = ?, "
            "ref_omuz_egim = ?, kalibrasyon_tarihi = ? WHERE id = 1",
            (round(ref.burun_omuz, 4), round(ref.omuz_genislik, 4), round(ref.omuz_egim, 1), _simdi()),
        )
        self.baglanti.commit()

    def ayarlari_kaydet(self, uyari_gecikmesi_sn: int, tekrar_araligi_sn: int, ses_acik: bool) -> None:
        self.baglanti.execute(
            "UPDATE kalibrasyon_profili SET uyari_gecikmesi_sn = ?, tekrar_araligi_sn = ?, "
            "ses_acik = ? WHERE id = 1",
            (int(uyari_gecikmesi_sn), int(tekrar_araligi_sn), int(ses_acik)),
        )
        self.baglanti.commit()

    # ---------- VT2: duruş logları ----------
    def skor_kaydet(self, skor: int, zaman: Optional[str] = None) -> None:
        self.baglanti.execute(
            "INSERT INTO durus_loglari (zaman, kayit_turu, skor) VALUES (?, 'skor', ?)",
            (zaman or _simdi(), int(skor)),
        )
        self.baglanti.commit()

    def ihlal_kaydet(self, ihlal_turu: str, sure_sn: float, zaman: Optional[str] = None) -> None:
        self.baglanti.execute(
            "INSERT INTO durus_loglari (zaman, kayit_turu, ihlal_turu, ihlal_suresi) "
            "VALUES (?, 'ihlal', ?, ?)",
            (zaman or _simdi(), ihlal_turu, round(float(sure_sn), 1)),
        )
        self.baglanti.commit()

    def gunun_kayitlari(self, gun: Optional[date] = None) -> List[sqlite3.Row]:
        gun = gun or date.today()
        return self.baglanti.execute(
            "SELECT * FROM durus_loglari WHERE substr(zaman, 1, 10) = ? ORDER BY zaman",
            (gun.isoformat(),),
        ).fetchall()

    # ---------- VT3: egzersiz ----------
    def egzersizler(self, ihlal_turu: Optional[str] = None) -> List[sqlite3.Row]:
        if ihlal_turu:
            return self.baglanti.execute(
                "SELECT * FROM egzersiz WHERE ihlal_turu = ? ORDER BY id", (ihlal_turu,)).fetchall()
        return self.baglanti.execute("SELECT * FROM egzersiz ORDER BY id").fetchall()

    def egzersiz_onerildi(self, egzersiz_id: int) -> int:
        cur = self.baglanti.execute(
            "INSERT INTO egzersiz_gecmisi (egzersiz_id, onerilme) VALUES (?, ?)", (egzersiz_id, _simdi()))
        self.baglanti.commit()
        return int(cur.lastrowid)

    def egzersiz_tamamlandi(self, gecmis_id: int) -> None:
        self.baglanti.execute(
            "UPDATE egzersiz_gecmisi SET tamamlanma = ? WHERE id = ?", (_simdi(), gecmis_id))
        self.baglanti.commit()

    # ---------- İşlem 8: veri silme ----------
    def tum_kisisel_verileri_sil(self) -> None:
        """Profil, rıza, referans, loglar ve egzersiz geçmişini siler (İG-10)."""
        with self.baglanti:
            self.baglanti.execute("DELETE FROM durus_loglari")
            self.baglanti.execute("DELETE FROM egzersiz_gecmisi")
            self.baglanti.execute("DELETE FROM kalibrasyon_profili")
            self.baglanti.execute("INSERT INTO kalibrasyon_profili (id) VALUES (1)")
        self.baglanti.execute("VACUUM")

    def sayac(self) -> Dict[str, int]:
        """Testler ve hata ayıklama için tablo satır sayıları."""
        return {t: self.baglanti.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
                for t in ("durus_loglari", "egzersiz", "egzersiz_gecmisi")}
