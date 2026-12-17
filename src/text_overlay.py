"""
Görüntü üzerine Türkçe karakterli metin çizimi.

cv2.putText yalnızca ASCII destekler; ş, ğ, ı, Ö gibi harfleri "??" olarak çizer.
Bu yüzden metin, matplotlib ile gelen DejaVu Sans yazı tipi ve Pillow ile çizilir.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Tuple

import matplotlib
import numpy as np
from PIL import Image, ImageDraw, ImageFont


@lru_cache(maxsize=None)
def _load_font(size: int, bold: bool) -> ImageFont.FreeTypeFont:
    name = "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"
    return ImageFont.truetype(str(Path(matplotlib.get_data_path()) / "fonts" / "ttf" / name), size)


def draw_text(
    frame: np.ndarray,
    text: str,
    org: Tuple[int, int],
    size: int,
    color: Tuple[int, int, int],
    bold: bool = False,
) -> None:
    """Metni BGR kare üzerine yerinde çizer. org, cv2.putText gibi taban çizgisinin sol ucudur."""
    font = _load_font(size, bold)
    left, top, right, bottom = font.getbbox(text, anchor="ls")
    h, w = frame.shape[:2]
    x0, y0 = max(0, org[0] + int(left)), max(0, org[1] + int(top))
    x1, y1 = min(w, org[0] + int(right) + 1), min(h, org[1] + int(bottom) + 1)
    if x0 >= x1 or y0 >= y1:
        return

    # Hız için tüm kare yerine yalnızca metnin kapladığı bölge dönüştürülür.
    # Renk de BGR verildiğinden kanal sırasını değiştirmeye gerek yoktur.
    region = Image.fromarray(np.ascontiguousarray(frame[y0:y1, x0:x1]))
    ImageDraw.Draw(region).text((org[0] - x0, org[1] - y0), text, font=font, fill=color, anchor="ls")
    frame[y0:y1, x0:x1] = np.asarray(region)
