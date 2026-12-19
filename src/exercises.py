"""
Bölgesel ağrı ve ihlal türlerine yönelik kısa masa başı esneme egzersizleri kataloğu.

Her egzersizin `video_url` alanı, hareketin nasıl yapıldığını gösteren herkese açık
bir YouTube videosunu işaret eder. Video uygulamanın içinde oynatılmaz; kullanıcı
isterse kendi tarayıcısında açar. Böylece uygulama çevrimdışı kalmayı sürdürür ve
hiçbir izleme betiği uygulamanın içine girmez.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import List


@dataclass(frozen=True)
class Exercise:
    code: str
    title: str
    region: str        # "boyun", "omuz", "bel", "genel"
    duration_sec: int
    description: str
    video_url: str     # Tarayıcıda açılan anlatım videosu (uygulama içinde oynatılmaz)


EXERCISE_CATALOG: List[Exercise] = [
    Exercise(
        code="EX-BOYUN-01",
        title="Çene Geri Çekme (Chin Tuck)",
        region="boyun",
        duration_sec=30,
        description="Başınızı dik tutarak çenenizi hafifçe geriye çekin, 5 saniye bekleyip gevşeyin (5 tekrar).",
        video_url="https://www.youtube.com/watch?v=qb9q0ewTa4U",
    ),
    Exercise(
        code="EX-BOYUN-02",
        title="Yan Boyun Esnetme",
        region="boyun",
        duration_sec=40,
        description="Kulağınızı yavaşça omzunuza doğru yaklaştırın, her iki taraf için 15–20 saniye tutun.",
        video_url="https://www.youtube.com/watch?v=1Uw8ObykGxs",
    ),
    Exercise(
        code="EX-OMUZ-01",
        title="Omuz Geriye Yuvarlama",
        region="omuz",
        duration_sec=30,
        description="Omuzlarınızı kulaklarınıza doğru kaldırıp geriye ve aşağıya doğru geniş daireler çizin (10 tekrar).",
        video_url="https://www.youtube.com/watch?v=Oa8Hn6Mh8D0",
    ),
    Exercise(
        code="EX-OMUZ-02",
        title="Kürek Kemiği Sıkıştırma",
        region="omuz",
        duration_sec=35,
        description="Dirseklerinizi geriye alarak kürek kemiklerinizi birbirine yaklaştırın, 5 saniye tutun (6 tekrar).",
        video_url="https://www.youtube.com/watch?v=QN1oZVMMRjE",
    ),
    Exercise(
        code="EX-BEL-01",
        title="Oturarak Gövde Rotasyonu",
        region="bel",
        duration_sec=40,
        description="Sandalyede dik oturup gövdenizi yavaşça sağa ve sola çevirin; her yönde 15 saniye bekleyin.",
        video_url="https://www.youtube.com/watch?v=wVyU_SXqz4w",
    ),
    Exercise(
        code="EX-BEL-02",
        title="Ayakta Bel & Sırt Açma",
        region="bel",
        duration_sec=45,
        description="Ayağa kalkın, ellerinizi belinize koyup göğsünüzü açarak hafifçe geriye esneyin ve birkaç adım yürüyün.",
        video_url="https://www.youtube.com/watch?v=YQcMoRjCX2c",
    ),
    Exercise(
        code="EX-GENEL-01",
        title="20-20-20 Göz ve Duruş Molası",
        region="genel",
        duration_sec=20,
        description="20 saniye boyunca 6 metre uzağa bakın, derin nefes alın ve omurganızı dikleştirin.",
        video_url="https://www.youtube.com/watch?v=d03Sxkt5CuU",
    ),
]


def get_exercises_for_region(region: str) -> List[Exercise]:
    matched = [ex for ex in EXERCISE_CATALOG if ex.region == region]
    return matched if matched else [ex for ex in EXERCISE_CATALOG if ex.region == "genel"]
