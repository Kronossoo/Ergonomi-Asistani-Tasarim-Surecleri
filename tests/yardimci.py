"""Testler için yapay MediaPipe noktaları üretir."""

from postur_asistani.metrics import Nokta


def noktalar(burun_y=0.40, omuz_y=0.60, sol_x=0.62, sag_x=0.38, egim_dy=0.0, gorunurluk=0.99):
    """33 noktalık liste; yalnızca burun (0) ve omuzlar (11, 12) anlamlıdır."""
    liste = [Nokta(0.5, 0.5, 0.0) for _ in range(33)]
    liste[0] = Nokta(0.5, burun_y, gorunurluk)
    liste[11] = Nokta(sol_x, omuz_y + egim_dy / 2, gorunurluk)
    liste[12] = Nokta(sag_x, omuz_y - egim_dy / 2, gorunurluk)
    return liste
