"""Görüntü üzerine Türkçe metin çizimi birim testleri."""

import numpy as np
import pytest

from src.text_overlay import draw_text


def _render(text: str) -> np.ndarray:
    frame = np.zeros((60, 200, 3), dtype=np.uint8)
    draw_text(frame, text, (10, 40), 24, (255, 255, 255))
    return frame


@pytest.mark.parametrize("char", list("çğıöşüÇĞİÖŞÜ°"))
def test_turkish_characters_have_their_own_glyph(char: str):
    rendered = _render(char)
    assert rendered.any()
    # Desteklenmeyen karakter "?" ya da boş kutu (U+FFFF) olarak çizilirdi
    assert not np.array_equal(rendered, _render("?"))
    assert not np.array_equal(rendered, _render("\uffff"))


def test_color_is_bgr_and_text_outside_frame_is_clipped():
    frame = np.zeros((40, 40, 3), dtype=np.uint8)
    draw_text(frame, "Uzun bir metin", (5, 30), 24, (255, 0, 0))
    assert frame[..., 0].any()
    assert not frame[..., 1:].any()

    before = frame.copy()
    draw_text(frame, "Dışarıda", (500, 500), 24, (255, 255, 255))
    assert np.array_equal(frame, before)
