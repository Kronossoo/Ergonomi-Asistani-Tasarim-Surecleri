import math

import pytest

from postur_asistani.metrics import Gostergeler, gostergeleri_hesapla, omuz_egim_acisi, ortalama, Nokta
from yardimci import noktalar


def test_dik_duruş_gostergeleri():
    g = gostergeleri_hesapla(noktalar(), en_boy=16 / 9)
    assert g is not None
    genislik = 0.24 * 16 / 9
    assert g.omuz_genislik == pytest.approx(genislik)
    assert g.burun_omuz == pytest.approx(0.20 / genislik)
    assert g.omuz_egim == pytest.approx(0.0, abs=1e-9)


def test_one_egilmede_burun_omuz_orani_duser():
    dik = gostergeleri_hesapla(noktalar(burun_y=0.40))
    egik = gostergeleri_hesapla(noktalar(burun_y=0.50))
    assert egik.burun_omuz < dik.burun_omuz


def test_yaklasinca_omuz_genisligi_artar():
    uzak = gostergeleri_hesapla(noktalar())
    yakin = gostergeleri_hesapla(noktalar(sol_x=0.70, sag_x=0.30))
    assert yakin.omuz_genislik > uzak.omuz_genislik


def test_omuz_egimi_isaretli_aci():
    sol, sag = Nokta(0.6, 0.55), Nokta(0.4, 0.50)
    beklenen = math.degrees(math.atan2(0.05, 0.2 * 16 / 9))
    assert omuz_egim_acisi(sol, sag) == pytest.approx(beklenen)
    assert omuz_egim_acisi(sag, sol) == pytest.approx(-beklenen)


def test_dusuk_gorunurluk_kare_atlanir():
    assert gostergeleri_hesapla(noktalar(gorunurluk=0.3)) is None


def test_eksik_nokta_listesi():
    assert gostergeleri_hesapla(noktalar()[:5]) is None


def test_ortalama():
    a, b = Gostergeler(1.0, 0.4, 2.0), Gostergeler(0.8, 0.6, -2.0)
    assert ortalama([a, b]) == Gostergeler(pytest.approx(0.9), pytest.approx(0.5), pytest.approx(0.0))
    with pytest.raises(ValueError):
        ortalama([])
