"""İşlem 2: Kalibrasyon.

Kullanıcı yaklaşık 10 saniye doğru oturuş pozisyonunda bekler. Bu sürede geçerli
karelerin göstergeleri toplanır, ortalaması referans olarak VT1'e yazılır.
Yeterli geçerli kare toplanamazsa kalibrasyon başarısız sayılır ve kullanıcıdan
ışığı ya da kamera açısını düzeltmesi istenir.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional

from .config import VARSAYILAN
from .metrics import Gostergeler, ortalama


class KalibrasyonHatasi(RuntimeError):
    pass


@dataclass
class Kalibrator:
    sure_sn: float = float(VARSAYILAN.kalibrasyon_suresi_sn)
    min_gecerli_oran: float = 0.6   # Kareler en az bu oranda geçerli olmalı.
    min_ornek: int = 20
    _baslangic: Optional[float] = None
    _toplam_kare: int = 0
    _ornekler: List[Gostergeler] = field(default_factory=list)

    def ekle(self, g: Optional[Gostergeler], zaman: float) -> None:
        if self._baslangic is None:
            self._baslangic = zaman
        self._toplam_kare += 1
        if g is not None:
            self._ornekler.append(g)

    def ilerleme(self, zaman: float) -> float:
        """0.0–1.0 arasında ilerleme (arayüzdeki ilerleme çubuğu için)."""
        if self._baslangic is None:
            return 0.0
        return min(1.0, (zaman - self._baslangic) / self.sure_sn)

    def bitti_mi(self, zaman: float) -> bool:
        return self.ilerleme(zaman) >= 1.0

    @property
    def gecerli_oran(self) -> float:
        return len(self._ornekler) / self._toplam_kare if self._toplam_kare else 0.0

    def sonuc(self) -> Gostergeler:
        if len(self._ornekler) < self.min_ornek or self.gecerli_oran < self.min_gecerli_oran:
            raise KalibrasyonHatasi(
                "Yeterli sayıda net kare alınamadı. Yüzünüzün ve iki omzunuzun kamerada "
                "göründüğünden, ortamın yeterince aydınlık olduğundan emin olup tekrar deneyin.")
        return ortalama(self._ornekler)

    def sifirla(self) -> None:
        self._baslangic = None
        self._toplam_kare = 0
        self._ornekler.clear()
