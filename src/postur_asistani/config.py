"""Varsayılan ayarlar ve eşik değerleri.

Değerler analiz raporundaki önerilerdir (B.1.6, B.2.3). JAD oturumlarında alınan
kararlara göre güncellenmelidir.
"""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Esikler:
    """Referans duruşa göre izin verilen sapmalar."""

    # Burun–omuz oranı referansın bu katının altına inerse öne eğilme / baş düşmesi.
    burun_omuz_alt_oran: float = 0.85
    # Omuz genişliği referansın bu katını aşarsa kullanıcı ekrana fazla yaklaşmıştır.
    omuz_genislik_ust_oran: float = 1.15
    # Omuz eğimi referanstan bu kadar dereceden fazla saparsa yana eğilme.
    omuz_egim_derece: float = 8.0
    # MediaPipe nokta görünürlüğü bunun altındaysa kare değerlendirilmez.
    min_gorunurluk: float = 0.6


@dataclass(frozen=True)
class Varsayilanlar:
    """Kullanıcının değiştirebileceği ayarların başlangıç değerleri."""

    uyari_gecikmesi_sn: int = 30      # Hatalı duruş bu kadar sürerse uyar.
    tekrar_araligi_sn: int = 300      # Aynı ihlal için en erken bu kadar sonra tekrar uyar.
    ses_acik: bool = True
    kalibrasyon_suresi_sn: int = 10
    skor_kayit_araligi_sn: int = 60   # Dakikalık duruş skoru.
    mola_hatirlatma_dk: int = 45      # Rıza yoksa yalnızca mola hatırlatıcısı çalışır.


@dataclass(frozen=True)
class Kamera:
    indeks: int = 0
    genislik: int = 1280
    yukseklik: int = 720
    hedef_fps: int = 15               # Analiz için yeterli; işlemci yükünü düşük tutar.


ESIKLER = Esikler()
VARSAYILAN = Varsayilanlar()
KAMERA = Kamera()


def veri_klasoru() -> Path:
    """Veri tabanının tutulacağı, kullanıcıya özel uygulama klasörü (B.2.4)."""
    if sys.platform.startswith("win"):
        taban = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
        klasor = taban / "PosturAsistani"
    elif sys.platform == "darwin":
        klasor = Path.home() / "Library" / "Application Support" / "PosturAsistani"
    else:
        taban = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share"))
        klasor = taban / "postur-asistani"
    klasor.mkdir(parents=True, exist_ok=True)
    return klasor


def veritabani_yolu() -> Path:
    return veri_klasoru() / "ergonomi.db"
