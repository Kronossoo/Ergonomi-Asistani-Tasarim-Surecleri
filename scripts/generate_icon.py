#!/usr/bin/env python3
"""assets/esogu_logo.png dosyasından çoklu çözünürlüklü Windows .ico uygulama ikonu üretir."""

from __future__ import annotations

from pathlib import Path
from PIL import Image


def generate_ico(src_png: Path, dst_ico: Path) -> Path:
    if not src_png.exists():
        raise FileNotFoundError(f"Kaynak PNG bulunamadı: {src_png}")

    with Image.open(src_png) as img:
        rgba = img.convert("RGBA")
        # Kare tuvale ortala
        side = max(rgba.width, rgba.height)
        square = Image.new("RGBA", (side, side), (0, 0, 0, 0))
        offset = ((side - rgba.width) // 2, (side - rgba.height) // 2)
        square.paste(rgba, offset, rgba)

        dst_ico.parent.mkdir(parents=True, exist_ok=True)
        icon_sizes = [(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]
        square.save(dst_ico, format="ICO", sizes=icon_sizes)
    return dst_ico


def main() -> None:
    root = Path(__file__).resolve().parent.parent
    src_png = root / "assets" / "esogu_logo.png"
    dst_ico = root / "assets" / "esogu_logo.ico"
    out = generate_ico(src_png, dst_ico)
    print(f"Windows uygulama ikonu üretildi: {out} ({out.stat().st_size} bayt)")


if __name__ == "__main__":
    main()
