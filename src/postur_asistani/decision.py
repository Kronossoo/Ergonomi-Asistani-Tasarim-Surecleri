"""İşlem 4.3–4.4: Referansla karşılaştırma ve süre kontrolü.

Göstergeler kalibrasyondaki referansla karşılaştırılır. Eşiği aşan her sapma bir
ihlal türüdür. Bir ihlal ancak belirlenen süre boyunca kesintisiz sürerse uyarı
üretir; kısa hareketler uyarı üretmez (İG-05). Aynı ihlal için uyarı en erken
tekrar aralığı dolduğunda yinelenir.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, List, Optional

from .config import ESIKLER, Esikler
from .metrics import Gostergeler


class IhlalTuru(str, Enum):
    ONE_EGILME = "one_egilme"
    EKRANA_YAKLASMA = "ekrana_yaklasma"
    YANA_EGILME = "yana_egilme"

    @property
    def etiket(self) -> str:
        return {
            IhlalTuru.ONE_EGILME: "Öne eğilme / baş düşmesi",
            IhlalTuru.EKRANA_YAKLASMA: "Ekrana fazla yaklaşma",
            IhlalTuru.YANA_EGILME: "Yana eğilme",
        }[self]


@dataclass(frozen=True)
class Degerlendirme:
    skor: int                       # 0–100, 100 = referans duruş
    ihlaller: List[IhlalTuru]
    oranlar: Dict[IhlalTuru, float]  # 1.0 = eşik sınırı


def degerlendir(g: Gostergeler, ref: Gostergeler, esik: Esikler = ESIKLER) -> Degerlendirme:
    """Tek bir karenin göstergelerini referansla karşılaştırır.

    Her gösterge için sapma, eşik sapmasına bölünerek bir oran bulunur
    (0 = referansla aynı, 1 = eşik sınırı). Skor en kötü orana göre hesaplanır:
    oran 0 → 100, oran 1 → 50, oran 2 ve üzeri → 0.
    """
    oranlar: Dict[IhlalTuru, float] = {}

    if ref.burun_omuz > 0:
        dusus = max(0.0, 1.0 - g.burun_omuz / ref.burun_omuz)
        oranlar[IhlalTuru.ONE_EGILME] = dusus / (1.0 - esik.burun_omuz_alt_oran)
    if ref.omuz_genislik > 0:
        artis = max(0.0, g.omuz_genislik / ref.omuz_genislik - 1.0)
        oranlar[IhlalTuru.EKRANA_YAKLASMA] = artis / (esik.omuz_genislik_ust_oran - 1.0)
    oranlar[IhlalTuru.YANA_EGILME] = abs(g.omuz_egim - ref.omuz_egim) / esik.omuz_egim_derece

    ihlaller = [tur for tur, oran in oranlar.items() if oran >= 1.0]
    en_kotu = max(oranlar.values()) if oranlar else 0.0
    skor = round(100 * (1 - min(1.0, en_kotu / 2)))
    return Degerlendirme(skor=skor, ihlaller=ihlaller, oranlar=oranlar)


@dataclass
class Uyari:
    tur: IhlalTuru
    sure_sn: float


@dataclass
class IhlalTakipci:
    """İhlallerin ne kadar sürdüğünü izler ve ne zaman uyarı verileceğine karar verir."""

    uyari_gecikmesi_sn: float = 30.0
    tekrar_araligi_sn: float = 300.0
    _baslangic: Dict[IhlalTuru, float] = field(default_factory=dict)
    _son_uyari: Dict[IhlalTuru, float] = field(default_factory=dict)

    def guncelle(self, ihlaller: List[IhlalTuru], zaman: float) -> List[Uyari]:
        """Bu karedeki ihlalleri işler; verilmesi gereken uyarıları döndürür."""
        uyarilar: List[Uyari] = []
        aktif = set(ihlaller)
        # Biten ihlallerin sayaçlarını sıfırla.
        for tur in list(self._baslangic):
            if tur not in aktif:
                del self._baslangic[tur]
        for tur in aktif:
            baslangic = self._baslangic.setdefault(tur, zaman)
            sure = zaman - baslangic
            son = self._son_uyari.get(tur)
            tekrar_uygun = son is None or zaman - son >= self.tekrar_araligi_sn
            if sure >= self.uyari_gecikmesi_sn and tekrar_uygun:
                uyarilar.append(Uyari(tur=tur, sure_sn=sure))
                self._son_uyari[tur] = zaman
        return uyarilar

    def sure(self, tur: IhlalTuru, zaman: float) -> Optional[float]:
        baslangic = self._baslangic.get(tur)
        return None if baslangic is None else zaman - baslangic

    def sifirla(self) -> None:
        """Analiz duraklatıldığında çağrılır."""
        self._baslangic.clear()


@dataclass
class SkorToplayici:
    """Kare skorlarını toplayıp dakikalık ortalama üretir (VT2'ye yazılacak)."""

    aralik_sn: float = 60.0
    _baslangic: Optional[float] = None
    _toplam: float = 0.0
    _adet: int = 0

    def ekle(self, skor: int, zaman: float) -> Optional[int]:
        """Skoru ekler; aralık dolduysa ortalamayı döndürür ve sıfırlanır."""
        if self._baslangic is None:
            self._baslangic = zaman
        self._toplam += skor
        self._adet += 1
        if zaman - self._baslangic >= self.aralik_sn:
            ortalama = round(self._toplam / self._adet)
            self._baslangic, self._toplam, self._adet = zaman, 0.0, 0
            return ortalama
        return None
