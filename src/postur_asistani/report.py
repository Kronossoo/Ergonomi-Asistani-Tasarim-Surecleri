"""İşlem 7: Günlük rapor hazırlama (VT2'deki kayıtlardan)."""

from __future__ import annotations

import csv
from collections import Counter
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import TYPE_CHECKING, Dict, List, Optional, Union

from .decision import IhlalTuru

if TYPE_CHECKING:
    from .database import Veritabani

IYI_SKOR = 70  # Bu skorun üzerindeki dakikalar "düzgün" sayılır.


@dataclass
class GunlukRapor:
    gun: date
    olcum_dakikasi: int = 0
    ortalama_skor: Optional[float] = None
    duzgun_dakika: int = 0
    en_uzun_duzgun_seri_dk: int = 0
    ihlal_sayilari: Dict[str, int] = field(default_factory=dict)
    saatlik_ortalama: Dict[int, float] = field(default_factory=dict)

    @property
    def toplam_ihlal(self) -> int:
        return sum(self.ihlal_sayilari.values())

    def ozet_satirlari(self) -> List[str]:
        if self.olcum_dakikasi == 0:
            return ["Bugün için henüz ölçüm yok."]
        satirlar = [
            f"Ölçüm süresi: {self.olcum_dakikasi} dakika",
            f"Ortalama duruş skoru: {self.ortalama_skor:.0f} / 100",
            f"Düzgün duruş: {self.duzgun_dakika} dakika "
            f"(%{100 * self.duzgun_dakika / self.olcum_dakikasi:.0f})",
            f"En uzun düzgün seri: {self.en_uzun_duzgun_seri_dk} dakika",
            f"Uyarı sayısı: {self.toplam_ihlal}",
        ]
        for tur in IhlalTuru:
            if self.ihlal_sayilari.get(tur.value):
                satirlar.append(f"  • {tur.etiket}: {self.ihlal_sayilari[tur.value]}")
        return satirlar


def gunluk_rapor(db: "Veritabani", gun: Optional[date] = None) -> GunlukRapor:
    gun = gun or date.today()
    kayitlar = db.gunun_kayitlari(gun)
    rapor = GunlukRapor(gun=gun)
    skorlar = [(k["zaman"], k["skor"]) for k in kayitlar if k["kayit_turu"] == "skor"]
    rapor.ihlal_sayilari = dict(Counter(k["ihlal_turu"] for k in kayitlar if k["kayit_turu"] == "ihlal"))
    if not skorlar:
        return rapor

    rapor.olcum_dakikasi = len(skorlar)
    rapor.ortalama_skor = sum(s for _, s in skorlar) / len(skorlar)
    rapor.duzgun_dakika = sum(1 for _, s in skorlar if s >= IYI_SKOR)

    seri = en_uzun = 0
    for _, s in skorlar:
        seri = seri + 1 if s >= IYI_SKOR else 0
        en_uzun = max(en_uzun, seri)
    rapor.en_uzun_duzgun_seri_dk = en_uzun

    saatlik: Dict[int, List[int]] = {}
    for zaman, s in skorlar:
        saatlik.setdefault(int(zaman[11:13]), []).append(s)
    rapor.saatlik_ortalama = {saat: sum(v) / len(v) for saat, v in sorted(saatlik.items())}
    return rapor


def csv_olarak_kaydet(db: "Veritabani", hedef: Union[str, Path], gun: Optional[date] = None) -> Path:
    """Günün kayıtlarını CSV olarak dışa aktarır (kullanıcı isteğiyle, B.2.3)."""
    hedef = Path(hedef)
    with hedef.open("w", newline="", encoding="utf-8") as f:
        yazici = csv.writer(f)
        yazici.writerow(["zaman", "kayit_turu", "skor", "ihlal_turu", "ihlal_suresi_sn"])
        for k in db.gunun_kayitlari(gun):
            yazici.writerow([k["zaman"], k["kayit_turu"], k["skor"], k["ihlal_turu"], k["ihlal_suresi"]])
    return hedef
