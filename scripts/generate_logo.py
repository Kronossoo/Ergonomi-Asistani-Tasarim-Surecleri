#!/usr/bin/env python3
"""
Uygulamanın kendi logosunu üretir: assets/logo.png ve assets/logo.ico.

Tasarım fikri — omurga, aynı anda bir sütun grafiği:

* Beş yuvarlatılmış omur üst üste dizilir ve yatayda kayarak omurganın doğal
  **S eğrisini** çizer (boyunda öne, sırtta arkaya, belde tekrar öne). Ergonomik
  olarak doğru mesaj budur: hedef "dümdüz sırt" değil, nötr S eğrisidir.
* Aynı biçim, rapor sekmesindeki haftalık sütun grafiğinin motifidir. Tek işaret
  iki anlam taşır: duruş ve ölçüm.
* En üstteki nokta başı temsil eder ve işaretin "insan" olarak okunmasını sağlar.

Koyu mürekkep zemin üzerine turkuaz degrade kullanılır; böylece logo hem
uygulamanın koyu temasıyla aynı dili konuşur hem de sıradan bir turkuaz kare
olmaktan kurtulur. Renkler `src/ui/theme.py` paletinden alınmıştır.

Üniversite amblemi (assets/esogu_logo.png) ayrı durur ve bu logo onun yerine
geçmez; kurum amblemi rapor ve sunum içindir.

Kullanım:
    python scripts/generate_logo.py
"""

from __future__ import annotations

from pathlib import Path
from typing import List, Tuple

from PIL import Image, ImageDraw, ImageFilter

# Zemin: koyu temanın mürekkep tonları (#132033 -> #0B1220)
TILE_TOP = (19, 32, 51)
TILE_BOTTOM = (11, 18, 32)

# İşaret: turkuaz degrade, üstte açık (#5EEAD4) altta koyu (#0D9488)
MARK_TOP = (94, 234, 212)
MARK_BOTTOM = (13, 148, 136)

SIZE = 1024
SUPERSAMPLE = 3
ICO_SIZES = [(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]

# Omurlar: (merkez y, yatay kayma, genişlik) — 1024'lük tasarım ölçüsünde.
# Kaymalar omurganın S eğrisini izler, genişlik aşağı indikçe artar.
# Kaymalar bilerek abartılıdır: küçük boyutlarda eğri ancak böyle okunur.
# En alttaki omur bilerek daha dardır (sakrumun daralması): genişlik aşağı doğru
# sürekli artsaydı işaret omurgadan çok çam ağacına benzerdi.
VERTEBRAE: List[Tuple[float, float, float]] = [
    (374, 72, 214),
    (496, 16, 254),
    (618, -54, 292),
    (740, -20, 318),
    (858, 54, 262),
]
VERTEBRA_HEIGHT = 92.0
HEAD_CENTER = (104.0, 218.0)   # (yatay kayma, y)
HEAD_RADIUS = 97.0


def _vertical_gradient(size: int, top: Tuple[int, int, int], bottom: Tuple[int, int, int]) -> Image.Image:
    """Yukarıdan aşağıya düz bir degrade üretir."""
    strip = Image.new("RGB", (1, size))
    for y in range(size):
        ratio = y / max(1, size - 1)
        strip.putpixel(
            (0, y),
            tuple(int(round(top[i] + (bottom[i] - top[i]) * ratio)) for i in range(3)),
        )
    resample_bilinear = getattr(Image, "Resampling", Image).BILINEAR
    return strip.resize((size, size), resample_bilinear)


def _rounded_mask(size: int, radius_ratio: float = 0.2237) -> Image.Image:
    """iOS oranlarına yakın yuvarlatılmış kare maske."""
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).rounded_rectangle(
        (0, 0, size - 1, size - 1), radius=int(size * radius_ratio), fill=255
    )
    return mask


def _mark_mask(work: int, u: float) -> Image.Image:
    """İşaretin (baş + omurlar) tek kanallı maskesini çizer."""
    mask = Image.new("L", (work, work), 0)
    draw = ImageDraw.Draw(mask)
    center = work / 2

    head_dx, head_y = HEAD_CENTER
    hx, hy, hr = center + head_dx * u, head_y * u, HEAD_RADIUS * u
    draw.ellipse((hx - hr, hy - hr, hx + hr, hy + hr), fill=255)

    half_h = VERTEBRA_HEIGHT * u / 2
    for y, dx, width in VERTEBRAE:
        cx, cy, half_w = center + dx * u, y * u, width * u / 2
        draw.rounded_rectangle(
            (cx - half_w, cy - half_h, cx + half_w, cy + half_h),
            radius=half_h,
            fill=255,
        )
    return mask


def build_logo(size: int = SIZE) -> Image.Image:
    """Logoyu RGBA görüntü olarak çizer."""
    work = size * SUPERSAMPLE
    u = work / 1024.0

    tile = _vertical_gradient(work, TILE_TOP, TILE_BOTTOM).convert("RGBA")
    tile.putalpha(_rounded_mask(work))

    mark_mask = _mark_mask(work, u)

    # İşaretin altına hafif bir turkuaz parıltı: koyu zeminde derinlik verir
    glow = Image.new("RGBA", (work, work), (45, 212, 191, 0))
    glow.putalpha(mark_mask.filter(ImageFilter.GaussianBlur(radius=22 * u)).point(lambda v: int(v * 0.55)))
    tile = Image.alpha_composite(tile, glow)

    # İşaretin kendisi: turkuaz degrade, maskeyle kesilir
    mark = _vertical_gradient(work, MARK_TOP, MARK_BOTTOM).convert("RGBA")
    mark.putalpha(mark_mask)
    tile = Image.alpha_composite(tile, mark)

    resample_lanczos = getattr(Image, "Resampling", Image).LANCZOS
    return tile.resize((size, size), resample_lanczos)


def main() -> None:
    root = Path(__file__).resolve().parent.parent
    assets = root / "assets"
    assets.mkdir(parents=True, exist_ok=True)

    logo = build_logo()
    png_path = assets / "logo.png"
    logo.save(png_path, format="PNG")

    ico_path = assets / "logo.ico"
    logo.save(ico_path, format="ICO", sizes=ICO_SIZES)

    print(f"Logo üretildi: {png_path} ({png_path.stat().st_size} bayt)")
    print(f"Windows ikonu üretildi: {ico_path} ({ico_path.stat().st_size} bayt)")


if __name__ == "__main__":
    main()
