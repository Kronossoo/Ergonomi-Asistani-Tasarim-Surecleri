from postur_asistani.decision import IhlalTakipci, IhlalTuru, SkorToplayici, degerlendir
from postur_asistani.metrics import Gostergeler

REF = Gostergeler(burun_omuz=0.50, omuz_genislik=0.40, omuz_egim=0.0)


def test_referans_duruş_tam_skor():
    d = degerlendir(REF, REF)
    assert d.skor == 100 and d.ihlaller == []


def test_one_egilme_algilanir():
    d = degerlendir(Gostergeler(0.40, 0.40, 0.0), REF)  # %20 düşüş > %15 eşik
    assert IhlalTuru.ONE_EGILME in d.ihlaller
    assert d.skor < 50


def test_ekrana_yaklasma_algilanir():
    d = degerlendir(Gostergeler(0.50, 0.48, 0.0), REF)  # %20 artış > %15 eşik
    assert d.ihlaller == [IhlalTuru.EKRANA_YAKLASMA]


def test_yana_egilme_algilanir():
    d = degerlendir(Gostergeler(0.50, 0.40, -10.0), REF)
    assert d.ihlaller == [IhlalTuru.YANA_EGILME]


def test_esik_altindaki_sapma_ihlal_degil():
    d = degerlendir(Gostergeler(0.46, 0.43, 4.0), REF)
    assert d.ihlaller == []
    assert 50 < d.skor < 100


def test_uyari_gecikmeden_once_verilmez():
    t = IhlalTakipci(uyari_gecikmesi_sn=30, tekrar_araligi_sn=300)
    for s in range(0, 30):
        assert t.guncelle([IhlalTuru.ONE_EGILME], float(s)) == []
    uyarilar = t.guncelle([IhlalTuru.ONE_EGILME], 30.0)
    assert [u.tur for u in uyarilar] == [IhlalTuru.ONE_EGILME]
    assert uyarilar[0].sure_sn == 30.0


def test_kisa_hareket_sayaci_sifirlar():
    t = IhlalTakipci(uyari_gecikmesi_sn=30)
    t.guncelle([IhlalTuru.ONE_EGILME], 0.0)
    t.guncelle([], 20.0)                       # Kullanıcı düzeldi
    assert t.guncelle([IhlalTuru.ONE_EGILME], 25.0) == []
    assert t.guncelle([IhlalTuru.ONE_EGILME], 50.0) == []  # 25 sn sürdü
    assert len(t.guncelle([IhlalTuru.ONE_EGILME], 55.0)) == 1


def test_tekrar_araligi():
    t = IhlalTakipci(uyari_gecikmesi_sn=30, tekrar_araligi_sn=300)
    t.guncelle([IhlalTuru.YANA_EGILME], 0.0)
    assert len(t.guncelle([IhlalTuru.YANA_EGILME], 30.0)) == 1
    assert t.guncelle([IhlalTuru.YANA_EGILME], 200.0) == []
    assert len(t.guncelle([IhlalTuru.YANA_EGILME], 330.0)) == 1


def test_duraklatma_sayaci_sifirlar():
    t = IhlalTakipci(uyari_gecikmesi_sn=30)
    t.guncelle([IhlalTuru.ONE_EGILME], 0.0)
    t.sifirla()
    assert t.guncelle([IhlalTuru.ONE_EGILME], 40.0) == []


def test_dakikalik_skor_ortalamasi():
    s = SkorToplayici(aralik_sn=60)
    sonuc = [s.ekle(skor, float(z)) for z, skor in enumerate([100] * 30 + [50] * 31)]
    assert sonuc[:-1] == [None] * 60
    assert sonuc[-1] == round((100 * 30 + 50 * 31) / 61)
