"""Generación de badges brandeados (pill con nombre del speaker)."""
from __future__ import annotations

from pathlib import Path
from PIL import Image, ImageDraw, ImageFont


# Paleta EpM
BRAND_PURPLE = (61, 29, 93, 255)
BRAND_WHITE = (255, 255, 255, 255)

DEFAULT_FONTS = [
    "./assets/fonts/Montserrat-Bold.ttf",
    "./assets/fonts/Montserrat-SemiBold.ttf",
    "/System/Library/Fonts/Supplemental/Helvetica.ttc",
]


def _load_font(size: int) -> ImageFont.FreeTypeFont:
    for p in DEFAULT_FONTS:
        if Path(p).exists():
            try:
                return ImageFont.truetype(p, size=size)
            except Exception:
                continue
    return ImageFont.load_default()


def make_badge(
    text: str,
    out_path: Path,
    font_size: int = 32,
    pad_x: int = 32,
    pad_y: int = 14,
    radius: int = 999,  # pill total
    bg=BRAND_PURPLE,
    fg=BRAND_WHITE,
) -> Path:
    """Genera un badge pill con texto. Tamaño auto-calculado al texto."""
    font = _load_font(font_size)
    # Medir
    tmp = Image.new("RGBA", (1, 1))
    draw = ImageDraw.Draw(tmp)
    try:
        bbox = draw.textbbox((0, 0), text, font=font)
        tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
        tx_off, ty_off = -bbox[0], -bbox[1]
    except AttributeError:
        tw, th = draw.textsize(text, font=font)
        tx_off, ty_off = 0, 0

    w = tw + pad_x * 2
    h = th + pad_y * 2
    r = min(radius, h // 2)

    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((0, 0, w - 1, h - 1), radius=r, fill=bg)
    d.text((pad_x + tx_off, pad_y + ty_off), text, font=font, fill=fg)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path)
    return out_path
