"""
Genera el título del launcher igual que la marca de la web (Header.astro):
el logo de MU con un brillo violeta y "Mu Campana" en Cinzel Bold con un
degradado de #e6d4ff a #f0b03c.

Tkinter no puede pintar texto con degradado y los jugadores no tienen Cinzel:
por eso el título es una imagen, guardada en assets/title_data.py (TITLE, PNG en
base64, como HERO). Volver a correrlo si cambia el nombre o el estilo:

    .venv\\Scripts\\python tools\\render_title.py
"""
import base64
import io
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parent.parent
FONT = ROOT / "assets" / "fonts" / "Cinzel.ttf"
LOGO = ROOT / "assets" / "logo-campana.png"
OUT = ROOT / "assets" / "title_data.py"

TEXT = "Mu Campana"
TEXT_SIZE = 27
LOGO_SIZE = 46
GAP = 10
PAD = 10  # margen para el brillo
GRADIENT = ((0xE6, 0xD4, 0xFF), (0xF0, 0xB0, 0x3C))  # como .brand-name de la web
LOGO_GLOW = (140, 90, 255, 140)  # drop-shadow(0 0 8px rgba(140, 90, 255, .55))
TEXT_SHADOW = (0, 0, 0, 200)


def _gradient(size):
    w, h = size
    grad = Image.new("RGBA", size)
    (r1, g1, b1), (r2, g2, b2) = GRADIENT
    draw = ImageDraw.Draw(grad)
    for x in range(w):
        t = x / max(1, w - 1)
        draw.line([(x, 0), (x, h)], fill=(round(r1 + (r2 - r1) * t), round(g1 + (g2 - g1) * t),
                                          round(b1 + (b2 - b1) * t), 255))
    return grad


def _glow(alpha, color, radius):
    """Brillo del color dado alrededor de la forma (alpha = máscara de la forma)."""
    glow = Image.new("RGBA", alpha.size, color)
    mask = alpha.filter(ImageFilter.GaussianBlur(radius))
    glow.putalpha(ImageChops.multiply(mask, Image.new("L", alpha.size, color[3])))
    return glow


def render():
    font = ImageFont.truetype(str(FONT), TEXT_SIZE)
    font.set_variation_by_name("Bold")
    left, top, right, bottom = font.getbbox(TEXT)
    text_w, text_h = right - left, bottom - top

    logo = Image.open(LOGO).convert("RGBA")
    logo.thumbnail((LOGO_SIZE, LOGO_SIZE), Image.LANCZOS)

    width = PAD + logo.width + GAP + text_w + PAD
    height = PAD + max(logo.height, text_h) + PAD
    img = Image.new("RGBA", (width, height), (0, 0, 0, 0))

    # Logo con brillo violeta
    logo_x, logo_y = PAD, (height - logo.height) // 2
    logo_alpha = Image.new("L", img.size, 0)
    logo_alpha.paste(logo.getchannel("A"), (logo_x, logo_y))
    img = Image.alpha_composite(img, _glow(logo_alpha, LOGO_GLOW, 5))
    img.alpha_composite(logo, (logo_x, logo_y))

    # Texto con degradado y una sombra corta para que se despegue del fondo
    text_x = logo_x + logo.width + GAP
    text_y = (height - text_h) // 2
    mask = Image.new("L", img.size, 0)
    ImageDraw.Draw(mask).text((text_x - left, text_y - top), TEXT, font=font, fill=255)
    shadow = Image.new("RGBA", img.size, TEXT_SHADOW)
    shadow.putalpha(ImageChops.multiply(ImageChops.offset(mask, 0, 1).filter(ImageFilter.GaussianBlur(1)),
                                        Image.new("L", img.size, TEXT_SHADOW[3])))
    img = Image.alpha_composite(img, shadow)
    colored = Image.new("RGBA", img.size, (0, 0, 0, 0))
    grad = _gradient((text_w, text_h))
    colored.paste(grad, (text_x, text_y))
    colored.putalpha(mask)
    img = Image.alpha_composite(img, colored)
    return img


def main():
    img = render()
    buf = io.BytesIO()
    img.save(buf, "PNG", optimize=True)
    encoded = base64.b64encode(buf.getvalue()).decode("ascii")
    OUT.write_text('"""Título del launcher (generado por tools/render_title.py: no editar a mano)."""\n'
                   f'TITLE = "{encoded}"\n', encoding="utf-8")
    print(f"{OUT.name}: {img.width}x{img.height}")


if __name__ == "__main__":
    main()
