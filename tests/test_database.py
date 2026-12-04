from datetime import date

import pytest

from postur_asistani.calibration import KalibrasyonHatasi, Kalibrator
from postur_asistani.database import Veritabani
from postur_asistani.decision import IhlalTuru
from postur_asistani.engine import IzlemeMotoru
from postur_asistani.exercises import egzersiz_sec
from postur_asistani.metrics import Gostergeler, gostergeleri_hesapla
from postur_asistani.report import csv_olarak_kaydet, gunluk_rapor
from yardimci import noktalar


@pytest.fixture
def db(tmp_path):
    v = Veritabani(tmp_path / "ergonomi.db")
    yield v
    v.kapat()


def test_ilk_acilis_bos_profil(db):
    p = db.profil()
    assert not p.riza_var and not p.kalibre
    assert p.uyari_gecikmesi_sn == 30 and p.tekrar_araligi_sn == 300 and p.ses_acik


def test_riza_ve_referans(db):
    db.riza_kaydet("Arda")
    db.referans_kaydet(Gostergeler(0.5, 0.42, 1.23))
    p = db.profil()
    assert p.riza_var and p.kullanici_adi == "Arda"
    assert p.referans == Gostergeler(0.5, 0.42, 1.2)


def test_ayarlar(db):
    db.ayarlari_kaydet(45, 600, False)
    p = db.profil()
    assert (p.uyari_gecikmesi_sn, p.tekrar_araligi_sn, p.ses_acik) == (45, 600, False)


def test_egzersiz_rehberi_ve_gecmis(db):
    for tur in IhlalTuru:
        e = egzersiz_sec(db, tur)
        assert e is not None and e["ihlal_turu"] == tur.value
    gid = db.egzersiz_onerildi(egzersiz_sec(db, IhlalTuru.ONE_EGILME)["id"])
    db.egzersiz_tamamlandi(gid)
    assert db.sayac()["egzersiz_gecmisi"] == 1


def test_veri_silme(db):
    db.riza_kaydet("Arda")
    db.referans_kaydet(Gostergeler(0.5, 0.4, 0.0))
    db.skor_kaydet(80)
    db.ihlal_kaydet("one_egilme", 31)
    db.egzersiz_onerildi(1)
    db.tum_kisisel_verileri_sil()
    p = db.profil()
    assert not p.riza_var and not p.kalibre
    sayac = db.sayac()
    assert sayac["durus_loglari"] == 0 and sayac["egzersiz_gecmisi"] == 0
    assert sayac["egzersiz"] > 0  # Rehber kişisel veri değildir, kalır.


def test_gunluk_rapor(db, tmp_path):
    bugun = date.today().isoformat()
    for dk, skor in enumerate([90, 85, 40, 80, 75, 72]):
        db.skor_kaydet(skor, f"{bugun}T10:{dk:02d}:00")
    db.ihlal_kaydet("one_egilme", 35, f"{bugun}T10:02:30")
    r = gunluk_rapor(db)
    assert r.olcum_dakikasi == 6
    assert r.duzgun_dakika == 5
    assert r.en_uzun_duzgun_seri_dk == 3
    assert r.ihlal_sayilari == {"one_egilme": 1}
    assert list(r.saatlik_ortalama) == [10]
    csv = csv_olarak_kaydet(db, tmp_path / "r.csv")
    assert len(csv.read_text(encoding="utf-8").splitlines()) == 8


def test_bos_gun_raporu(db):
    assert gunluk_rapor(db).ozet_satirlari() == ["Bugün için henüz ölçüm yok."]


def test_kalibrasyon():
    k = Kalibrator(sure_sn=10)
    for i in range(150):
        k.ekle(gostergeleri_hesapla(noktalar()), i / 15)
    assert k.bitti_mi(150 / 15)
    assert k.sonuc().omuz_egim == pytest.approx(0.0, abs=1e-9)


def test_kalibrasyon_yetersiz_kare():
    k = Kalibrator(sure_sn=10)
    for i in range(150):
        k.ekle(None if i % 2 else gostergeleri_hesapla(noktalar()), i / 15)
    with pytest.raises(KalibrasyonHatasi):
        k.sonuc()


def test_izleme_motoru_uctan_uca(db):
    ref = gostergeleri_hesapla(noktalar())
    motor = IzlemeMotoru(db, ref, uyari_gecikmesi_sn=30, tekrar_araligi_sn=300, skor_araligi_sn=60)
    egik = noktalar(burun_y=0.50)
    uyari_sayisi = 0
    for kare in range(15 * 61):                 # 15 FPS, 61 saniye
        durum = motor.isle(egik, 16 / 9, kare / 15)
        uyari_sayisi += len(durum.uyarilar)
    assert uyari_sayisi == 1
    assert db.sayac()["durus_loglari"] == 2      # 1 ihlal + 1 dakikalık skor
    assert not motor.isle(noktalar(gorunurluk=0.1), 16 / 9, 100.0).gecerli
