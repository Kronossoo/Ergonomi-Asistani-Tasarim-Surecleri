"""
Görüntü üzerine Türkçe karakterli metin çizimi ve önbellekli HUD şeridi.

cv2.putText yalnızca ASCII destekler; ş, ğ, ı, Ö gibi harfleri "??" olarak çizer.
Bu yüzden metin, matplotlib ile gelen DejaVu Sans yazı tipi ve Pillow ile bir kez
alfa maskesi olarak rasterize edilip LRU önbellekte tutulur; tekrar eden karelerde
Pillow hiç çağrılmadan doğrudan NumPy harmanlaması / kopyalaması yapılır.
"""

from __future__ import annotations

from functools import lru_cache
import os
from pathlib import Path
import tempfile
from typing import Tuple

os.environ.setdefault("MPLCONFIGDIR", str(Path(tempfile.gettempdir()) / "ergonomi_mplconfig"))

import cv2
import matplotlib
import numpy as np
from PIL import Image, ImageDraw, ImageFont


@lru_cache(maxsize=32)
def _load_font(size: int, bold: bool) -> ImageFont.FreeTypeFont:
    name = "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"
    return ImageFont.truetype(str(Path(matplotlib.get_data_path()) / "fonts" / "ttf" / name), size)


@lru_cache(maxsize=256)
def _rasterize_text_mask(text: str, size: int, bold: bool) -> Tuple[int, int, np.ndarray]:
    """
    Metni tek kanallı (uint8 alfa) maske olarak bir kez rasterize edip önbelleğe alır.
    Dönüş: (dx, dy, mask) — org noktasından sol-üst ofset ve [H, W] alfa dizisi.
    """
    if not text:
        return 0, 0, np.empty((0, 0), dtype=np.uint8)
    font = _load_font(size, bold)
    left, top, right, bottom = font.getbbox(text, anchor="ls")
    dx, dy = int(left), int(top)
    mw = max(0, int(right) - dx + 1)
    mh = max(0, int(bottom) - dy + 1)
    if mw == 0 or mh == 0:
        return dx, dy, np.empty((0, 0), dtype=np.uint8)

    mask_img = Image.new("L", (mw, mh), 0)
    ImageDraw.Draw(mask_img).text((-dx, -dy), text, font=font, fill=255, anchor="ls")
    arr = np.asarray(mask_img, dtype=np.uint8)
    arr.setflags(write=False)
    return dx, dy, arr


def draw_text(
    frame: np.ndarray,
    text: str,
    org: Tuple[int, int],
    size: int,
    color: Tuple[int, int, int],
    bold: bool = False,
) -> None:
    """Metni BGR kare üzerine yerinde çizer. org, cv2.putText gibi taban çizgisinin sol ucudur."""
    dx, dy, mask = _rasterize_text_mask(text, size, bold)
    mh, mw = mask.shape[:2]
    if mw == 0 or mh == 0:
        return

    h, w = frame.shape[:2]
    fx0 = org[0] + dx
    fy0 = org[1] + dy
    fx1 = fx0 + mw
    fy1 = fy0 + mh

    x0 = max(0, fx0)
    y0 = max(0, fy0)
    x1 = min(w, fx1)
    y1 = min(h, fy1)
    if x0 >= x1 or y0 >= y1:
        return

    mx0 = x0 - fx0
    my0 = y0 - fy0
    sub_mask = mask[my0 : my0 + (y1 - y0), mx0 : mx0 + (x1 - x0)]

    region = frame[y0:y1, x0:x1]
    alpha = sub_mask[..., None].astype(np.uint16)
    color_arr = np.array(color, dtype=np.uint16)
    blended = (region.astype(np.uint16) * (255 - alpha) + color_arr * alpha + 127) // 255
    region[:] = blended.astype(np.uint8)


@lru_cache(maxsize=64)
def render_hud_strip(
    strip_width: int,
    line1: str,
    line2: str,
    border_color: Tuple[int, int, int],
    strip_height: int = 75,
) -> np.ndarray:
    """
    Alt bilgi şeridini (HUD) içerik veya genişlik değişmediği sürece önbellekten döndürür.
    Böylece duruş sabitken kare başına sıfır metin çizimi yapılır.
    """
    strip = np.full((strip_height, strip_width, 3), (24, 33, 20), dtype=np.uint8)
    cv2.rectangle(strip, (0, 0), (strip_width - 1, strip_height - 1), border_color, 2)
    draw_text(strip, line1, (14, strip_height - 43), 20, (248, 247, 245), bold=True)
    draw_text(strip, line2, (14, strip_height - 13), 15, (218, 204, 191), bold=False)
    strip.setflags(write=False)
    return strip


def text_cache_info():
    """Birim testleri ve performans ölçümü için metin maskesi önbellek istatistikleri."""
    return _rasterize_text_mask.cache_info()


def hud_cache_info():
    """Alt bilgi şeridi (HUD) önbellek istatistikleri."""
    return render_hud_strip.cache_info()


def clear_overlay_caches() -> None:
    """Metin ve HUD önbelleklerini temizler."""
    _rasterize_text_mask.cache_clear()
    render_hud_strip.cache_clear()
