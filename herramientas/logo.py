"""Logo de Grabless: una isla negra que escucha (G, barras de voz, punto verde) sobre fondo blanco.

    python herramientas/logo.py      -> docs/logo.svg, docs/logo.png, docs/grabless.ico, docs/favicon.png

Necesita Pillow (ya viene con las dependencias del video demo).
"""
import math
import os

FONDO, BORDE, ISLA, AZUL, VERDE = "#ffffff", "#e3e6eb", "#111111", "#58a6ff", "#3fb950"
RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

SVG = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100" role="img" aria-label="Grabless">
  <title>Grabless</title>
  <rect x="0.5" y="0.5" width="99" height="99" rx="24" fill="{FONDO}" stroke="{BORDE}"/>
  <rect x="10" y="32" width="80" height="36" rx="18" fill="{ISLA}"/>
  <path d="M37.5 44.5A8.5 8.5 0 1 0 39.4 51.5H32" stroke="{FONDO}" stroke-width="4.5" fill="none" stroke-linecap="round" stroke-linejoin="round"/>
  <g fill="{AZUL}"><rect x="47" y="45" width="4.5" height="10" rx="2.25"/><rect x="55" y="41" width="4.5" height="18" rx="2.25"/><rect x="63" y="44" width="4.5" height="12" rx="2.25"/></g>
  <circle cx="78" cy="50" r="5.5" fill="{VERDE}"/>
</svg>
"""


def dibujar(tam, borde=True):
    """El logo como imagen RGBA de tam x tam (se dibuja 4 veces más grande y se reduce)."""
    from PIL import Image, ImageDraw
    s = tam * 4 / 100
    img = Image.new("RGBA", (tam * 4, tam * 4), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    w = max(1, round(s * 1.0)) if borde else 0
    d.rounded_rectangle((0, 0, tam * 4 - 1, tam * 4 - 1), radius=24 * s, fill=FONDO,
                        outline=BORDE if borde else None, width=w)
    d.rounded_rectangle((10 * s, 32 * s, 90 * s, 68 * s), radius=18 * s, fill=ISLA)
    # G: arco de radio 8.5 con centro (31, 50), de 10° a 320°, y el travesaño hasta x=32.
    cx, cy, r, g = 31 * s, 50 * s, 8.5 * s, 4.5 * s
    d.arc((cx - r - g / 2, cy - r - g / 2, cx + r + g / 2, cy + r + g / 2), 10.1, 319.8, fill=FONDO, width=round(g))
    d.line((39.4 * s, 51.5 * s, 32 * s, 51.5 * s), fill=FONDO, width=round(g))
    for ang in (10.1, 319.8):
        x, y = cx + (r) * math.cos(math.radians(ang)), cy + (r) * math.sin(math.radians(ang))
        d.ellipse((x - g / 2, y - g / 2, x + g / 2, y + g / 2), fill=FONDO)
    d.ellipse((32 * s - g / 2, 51.5 * s - g / 2, 32 * s + g / 2, 51.5 * s + g / 2), fill=FONDO)
    for x, y, h in ((47, 45, 10), (55, 41, 18), (63, 44, 12)):
        d.rounded_rectangle((x * s, y * s, (x + 4.5) * s, (y + h) * s), radius=2.25 * s, fill=AZUL)
    d.ellipse(((78 - 5.5) * s, (50 - 5.5) * s, (78 + 5.5) * s, (50 + 5.5) * s), fill=VERDE)
    return img.resize((tam, tam), Image.LANCZOS)


if __name__ == "__main__":
    docs = os.path.join(RAIZ, "docs")
    with open(os.path.join(docs, "logo.svg"), "w", encoding="utf-8") as f:
        f.write(SVG)
    dibujar(512).save(os.path.join(docs, "logo.png"))
    dibujar(64).save(os.path.join(docs, "favicon.png"))
    grande = dibujar(256)
    grande.save(os.path.join(docs, "grabless.ico"),
                sizes=[(16, 16), (20, 20), (24, 24), (32, 32), (40, 40), (48, 48), (64, 64), (128, 128), (256, 256)])
    print("docs/logo.svg, logo.png, favicon.png, grabless.ico")
