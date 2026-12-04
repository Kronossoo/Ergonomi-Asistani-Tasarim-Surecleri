"""İşlem 4–5 arasındaki akışı tek yerde toplayan izleme motoru.

Kamera ve arayüzden bağımsızdır; her kare için ``isle`` çağrılır. Böylece karar
mantığı kamera olmadan test edilebilir.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional, Sequence

from .config import ESIKLER, VARSAYILAN, Esikler
from .database import Veritabani
from .decision import Degerlendirme, IhlalTakipci, SkorToplayici, Uyari, degerlendir
from .metrics import Gostergeler, Nokta, gostergeleri_hesapla


@dataclass
class KareDurumu:
    gecerli: bool                         # Kişi net görüldü mü?
    degerlendirme: Optional[Degerlendirme]
    uyarilar: List[Uyari] = field(default_factory=list)
    dakikalik_skor: Optional[int] = None  # Bu karede VT2'ye yazılan skor


class IzlemeMotoru:
    def __init__(self, db: Veritabani, referans: Gostergeler, esik: Esikler = ESIKLER,
                 uyari_gecikmesi_sn: float = VARSAYILAN.uyari_gecikmesi_sn,
                 tekrar_araligi_sn: float = VARSAYILAN.tekrar_araligi_sn,
                 skor_araligi_sn: float = VARSAYILAN.skor_kayit_araligi_sn):
        self.db = db
        self.referans = referans
        self.esik = esik
        self.takipci = IhlalTakipci(uyari_gecikmesi_sn, tekrar_araligi_sn)
        self.toplayici = SkorToplayici(skor_araligi_sn)

    def isle(self, noktalar: Optional[Sequence[Nokta]], en_boy: float, zaman: float) -> KareDurumu:
        g = gostergeleri_hesapla(noktalar, en_boy, self.esik.min_gorunurluk) if noktalar else None
        if g is None:
            # İG-04: düşük görünürlüklü kareler atlanır, sayaçlar ilerlemez.
            return KareDurumu(gecerli=False, degerlendirme=None)

        d = degerlendir(g, self.referans, self.esik)
        uyarilar = self.takipci.guncelle(d.ihlaller, zaman)
        for u in uyarilar:
            self.db.ihlal_kaydet(u.tur.value, u.sure_sn)
        dakikalik = self.toplayici.ekle(d.skor, zaman)
        if dakikalik is not None:
            self.db.skor_kaydet(dakikalik)
        return KareDurumu(True, d, uyarilar, dakikalik)

    def duraklat(self) -> None:
        self.takipci.sifirla()
