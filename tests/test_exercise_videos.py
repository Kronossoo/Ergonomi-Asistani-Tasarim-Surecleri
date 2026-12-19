"""Egzersiz anlatım videolarının testleri.

Varsayılan testler ağa çıkmaz; bağlantıların gerçekten yaşadığını sınayan test
yalnızca ERGONOMI_AG_TESTI=1 ile çalışır, böylece CI çevrimdışı ve belirleyici kalır.
"""

import os
import re
import urllib.parse

import pytest

from src.exercises import EXERCISE_CATALOG

YOUTUBE_WATCH = re.compile(r"^https://www\.youtube\.com/watch\?v=[A-Za-z0-9_-]{11}$")


@pytest.fixture
def qt_app(monkeypatch):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PyQt6.QtWidgets")
    from PyQt6.QtWidgets import QApplication

    return QApplication.instance() or QApplication([])


def test_every_exercise_has_a_video(): 
    missing = [e.code for e in EXERCISE_CATALOG if not e.video_url]
    assert missing == []


def test_video_urls_are_well_formed_youtube_links():
    bad = [(e.code, e.video_url) for e in EXERCISE_CATALOG if not YOUTUBE_WATCH.match(e.video_url)]
    assert bad == [], f"Biçimi bozuk bağlantı: {bad}"


def test_videos_are_https_only():
    """Düz http bağlantısı açılmamalı."""
    assert all(e.video_url.startswith("https://") for e in EXERCISE_CATALOG)


def test_each_exercise_points_to_a_distinct_video():
    urls = [e.video_url for e in EXERCISE_CATALOG]
    assert len(set(urls)) == len(urls), "Aynı video birden fazla egzersizde kullanılmış"


def test_clicking_the_button_opens_that_exercise_video(qt_app, monkeypatch):
    """Düğme, kartın kendi videosunu dış tarayıcıya göndermeli."""
    from src.ui import exercise_panel

    opened = []

    class SahteMasaustu:
        @staticmethod
        def openUrl(url):
            opened.append(url.toString())
            return True

    monkeypatch.setattr(exercise_panel, "QDesktopServices", SahteMasaustu)

    card = exercise_panel.ExerciseCard(EXERCISE_CATALOG[2])
    card.video_btn.click()
    qt_app.processEvents()

    assert opened == [EXERCISE_CATALOG[2].video_url]


def test_video_button_does_not_start_the_countdown(qt_app, monkeypatch):
    from src.ui import exercise_panel

    monkeypatch.setattr(
        exercise_panel, "QDesktopServices", type("S", (), {"openUrl": staticmethod(lambda u: True)})
    )
    card = exercise_panel.ExerciseCard(EXERCISE_CATALOG[0])
    card.video_btn.click()
    qt_app.processEvents()

    assert not card.is_running
    assert card.action_btn.text() == "Başlat"


def test_button_warns_that_it_leaves_the_application(qt_app):
    """Uygulama çevrimdışı olduğunu söylüyor; dışarı çıkıldığı belirtilmeli."""
    from src.ui.exercise_panel import ExerciseCard

    card = ExerciseCard(EXERCISE_CATALOG[0])  # Referans tutulmazsa Qt nesnesi silinir
    tip = card.video_btn.toolTip()
    assert "tarayıcı" in tip.lower()
    assert "youtube" in tip.lower()


def test_no_video_is_embedded_in_the_application(qt_app):
    """Gömülü oynatıcı eklenmemeli: paketi şişirir ve izleme betiği taşır."""
    from pathlib import Path

    kaynak = " ".join(
        p.read_text(encoding="utf-8") for p in Path("src").rglob("*.py")
    )
    assert "QWebEngineView" not in kaynak
    assert "youtube.com/embed" not in kaynak


@pytest.mark.skipif(
    os.environ.get("ERGONOMI_AG_TESTI") != "1",
    reason="Ağ gerektirir; ERGONOMI_AG_TESTI=1 ile çalıştırın",
)
def test_video_links_are_still_alive():
    """Videolar kaldırılmış ya da gizlenmiş mi diye oEmbed ucundan sorar."""
    import urllib.request

    olu = []
    for exercise in EXERCISE_CATALOG:
        hedef = "https://www.youtube.com/oembed?url=%s&format=json" % urllib.parse.quote(
            exercise.video_url, safe=""
        )
        istek = urllib.request.Request(hedef, headers={"User-Agent": "ergonomi-asistani-link-check"})
        try:
            with urllib.request.urlopen(istek, timeout=20) as yanit:
                if yanit.status != 200:
                    olu.append((exercise.code, yanit.status))
        except Exception as hata:  # 404 = kaldırılmış, 401 = gömülemez
            olu.append((exercise.code, repr(hata)))
    assert olu == [], f"Erişilemeyen video: {olu}"
