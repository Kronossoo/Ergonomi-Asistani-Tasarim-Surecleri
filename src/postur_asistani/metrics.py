"""İşlem 4.1–4.2: Ölçüm noktalarını seçme ve göstergeleri hesaplama.

Bu modül kameradan ve MediaPipe'tan bağımsızdır; yalnızca nokta koordinatlarıyla
çalışır. Böylece birim testleriyle doğrulanabilir.

Koordinatlar MediaPipe'ın normalize ettiği değerlerdir (x, y 0–1 arası). Açı ve
mesafeler doğru çıksın diye x ekseni görüntünün en-boy oranıyla düzeltilir.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Optional, Sequence

# MediaPipe Pose nokta indeksleri
BURUN = 0
SOL_OMUZ = 11
SAG_OMUZ = 12


@dataclass(frozen=True)
class Nokta:
    x: float
    y: float
    gorunurluk: float = 1.0


@dataclass(frozen=True)
class Gostergeler:
    """Ön kameradan ölçülen üç duruş göstergesi (analiz raporu Tablo 4)."""

    burun_omuz: float      # Burun–omuz dikey mesafesi / omuz genişliği
    omuz_genislik: float   # Omuz genişliği (görüntü genişliğine göre, en-boy düzeltilmiş)
    omuz_egim: float       # Omuz çizgisinin yatayla yaptığı açı (derece, işaretli)


def _mesafe(a: Nokta, b: Nokta, en_boy: float) -> float:
    return math.hypot((a.x - b.x) * en_boy, a.y - b.y)


def omuz_egim_acisi(sol: Nokta, sag: Nokta, en_boy: float = 16 / 9) -> float:
    """Omuz çizgisinin yatayla yaptığı açı. Omuzlar düzse 0'a yakındır.

    Kullanıcının sağ omzu görüntünün solunda görünür (ayna değil); bu yüzden açı
    sağ omuzdan sol omza doğru ölçülür. Pozitif değer kullanıcının sol omzunun
    daha aşağıda olduğunu gösterir.
    """
    dx = (sol.x - sag.x) * en_boy
    dy = sol.y - sag.y
    if abs(dx) < 1e-9:
        return 90.0 if dy > 0 else -90.0
    return math.degrees(math.atan2(dy, abs(dx)))


def gostergeleri_hesapla(
    noktalar: Sequence[Nokta],
    en_boy: float = 16 / 9,
    min_gorunurluk: float = 0.6,
) -> Optional[Gostergeler]:
    """Burun ve iki omuz noktasından üç göstergeyi hesaplar.

    Noktalardan biri yeterince görünür değilse ``None`` döner; bu kare
    değerlendirme dışı bırakılır (İG-03).
    """
    if len(noktalar) <= SAG_OMUZ:
        return None
    burun, sol, sag = noktalar[BURUN], noktalar[SOL_OMUZ], noktalar[SAG_OMUZ]
    if min(burun.gorunurluk, sol.gorunurluk, sag.gorunurluk) < min_gorunurluk:
        return None

    genislik = _mesafe(sol, sag, en_boy)
    if genislik < 1e-6:
        return None
    omuz_orta_y = (sol.y + sag.y) / 2
    dikey = omuz_orta_y - burun.y  # Görüntüde y aşağı doğru artar.
    return Gostergeler(
        burun_omuz=dikey / genislik,
        omuz_genislik=genislik,
        omuz_egim=omuz_egim_acisi(sol, sag, en_boy),
    )


def ortalama(gostergeler: Sequence[Gostergeler]) -> Gostergeler:
    """Kalibrasyonda toplanan göstergelerin ortalaması (referans duruş)."""
    if not gostergeler:
        raise ValueError("Ortalama için en az bir ölçüm gerekir.")
    n = len(gostergeler)
    return Gostergeler(
        burun_omuz=sum(g.burun_omuz for g in gostergeler) / n,
        omuz_genislik=sum(g.omuz_genislik for g in gostergeler) / n,
        omuz_egim=sum(g.omuz_egim for g in gostergeler) / n,
    )
