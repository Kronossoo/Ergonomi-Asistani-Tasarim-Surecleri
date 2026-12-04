"""İşlem 6: Egzersiz önerme.

Egzersiz rehberi VT3'te tutulur. İlk çalıştırmada aşağıdaki kısa esneme hareketleri
yüklenir. Bu hareketler genel bilgilendirme amaçlıdır; tıbbi öneri değildir. Ağrısı
olan kullanıcılar bir sağlık uzmanına danışmalıdır.
"""

from __future__ import annotations

import random
from typing import TYPE_CHECKING, Optional

from .decision import IhlalTuru

if TYPE_CHECKING:
    import sqlite3
    from .database import Veritabani

VARSAYILAN_EGZERSIZLER = [
    ("Çene geri çekme", "Boyun", IhlalTuru.ONE_EGILME,
     "Dik oturun, bakışınızı karşıya sabitleyin. Çenenizi başınızı eğmeden yavaşça geriye "
     "çekin, 5 saniye tutun ve bırakın. 5 kez tekrarlayın.", 40),
    ("Göğüs açma", "Göğüs ve omuzlar", IhlalTuru.ONE_EGILME,
     "Ellerinizi başınızın arkasında birleştirin. Dirseklerinizi geriye açıp göğsünüzü "
     "öne doğru açın, 10 saniye tutun. 3 kez tekrarlayın.", 40),
    ("Sandalyeye yaslanıp uzaklaşma", "Sırt", IhlalTuru.EKRANA_YAKLASMA,
     "Sırtınızı sandalyenin arkasına yaslayın ve ekranla aranızda yaklaşık bir kol boyu "
     "mesafe bırakın. Omuzlarınızı gevşetip 5 derin nefes alın.", 30),
    ("Kürek kemiklerini sıkıştırma", "Üst sırt", IhlalTuru.EKRANA_YAKLASMA,
     "Omuzlarınızı geriye ve aşağı çekerek kürek kemiklerinizi birbirine yaklaştırın, "
     "5 saniye tutun ve bırakın. 8 kez tekrarlayın.", 45),
    ("Yan boyun esnetme", "Boyun yanları", IhlalTuru.YANA_EGILME,
     "Dik oturun. Kulağınızı yavaşça omzunuza doğru eğin, 10 saniye tutun. Diğer tarafa "
     "tekrarlayın. Her yöne 2 kez yapın.", 50),
    ("Omuz yuvarlama", "Omuzlar", IhlalTuru.YANA_EGILME,
     "Omuzlarınızı yukarı kaldırın, geriye doğru yuvarlayarak aşağı indirin. 10 kez "
     "tekrarlayın ve iki omzunuzun aynı hizada olduğunu kontrol edin.", 30),
]


def varsayilan_egzersizleri_yukle(db: "Veritabani") -> None:
    with db.baglanti:
        db.baglanti.executemany(
            "INSERT OR IGNORE INTO egzersiz (ad, hedef_bolge, ihlal_turu, aciklama, sure_sn) "
            "VALUES (?, ?, ?, ?, ?)",
            [(ad, bolge, tur.value, aciklama, sure) for ad, bolge, tur, aciklama, sure in VARSAYILAN_EGZERSIZLER],
        )


def egzersiz_sec(db: "Veritabani", tur: IhlalTuru,
                 rastgele: Optional[random.Random] = None) -> Optional["sqlite3.Row"]:
    """İhlal türüne uygun egzersizlerden birini seçer."""
    adaylar = db.egzersizler(tur.value)
    if not adaylar:
        return None
    return (rastgele or random).choice(adaylar)
