"""Imágenes para compartir Grabless (Facebook, WhatsApp, Reddit, X, GitHub).

Genera en docs/social/:
  grabless_{es,en}.png         1200x630  vista previa de enlaces (og:image)
  grabless_github.png          1280x640  "Social preview" del repo (inglés)
  grabless_{es,en}_cuadrado.png 1080x1080 publicación en grupos y feeds

Uso: python herramientas/tarjeta_social.py
"""
import os
from PIL import Image, ImageDraw, ImageFilter, ImageFont

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SALIDA = os.path.join(RAIZ, "docs", "social")
FUENTES = os.path.join(os.environ.get("WINDIR", "C:/Windows"), "Fonts")
S = 2  # se dibuja al doble y se reduce: bordes suaves

VERDE = (52, 199, 89)
AZUL = (88, 166, 255)
TEXTO = (236, 240, 245)
GRIS = (150, 158, 170)
FONDO = (11, 13, 18)

T = {
    "es": {
        "h1": "Habla.", "h2": "Tu PC lo hace.",
        "sub": "Asistente de voz para Windows. Abre, busca, escribe y hace clic por ti.",
        "chips": [("< 1 s", "órdenes simples"), ("0 tokens", "sin IA en lo simple"), ("100% local", "tu voz no sale")],
        "busca": "recetas de arroz con pollo",
        "res": ["Arroz con pollo tradicional", "Arroz con pollo fácil", "Arroz con pollo en olla"],
        "isla": "¿Esta, “Arroz con pollo fácil”?", "si": "Sí", "no": "No",
        "voz": "“Abre la receta fácil”",
        "pie": "Gratis · Código abierto · Español e inglés",
    },
    "en": {
        "h1": "Talk.", "h2": "Your PC does it.",
        "sub": "Voice assistant for Windows. It opens, searches, types and clicks for you.",
        "chips": [("< 1 s", "simple commands"), ("0 tokens", "no AI for basics"), ("100% local", "voice stays on PC")],
        "busca": "chicken and rice recipes",
        "res": ["Classic chicken and rice", "Easy chicken and rice", "One-pot chicken and rice"],
        "isla": "This one, “Easy chicken and rice”?", "si": "Yes", "no": "No",
        "voz": "“Open the easy recipe”",
        "pie": "Free · Open source · English & Spanish",
    },
}
URL = "github.com/Amoenus11/grabless"


def F(nombre, tam):
    return ImageFont.truetype(os.path.join(FUENTES, nombre), int(tam * S))


def negra(t): return F("seguibl.ttf", t)
def fuerte(t): return F("segoeuib.ttf", t)
def semi(t): return F("seguisb.ttf", t)
def normal(t): return F("segoeui.ttf", t)


def q(*v):
    return [int(x * S) for x in v]


def fondo(w, h):
    im = Image.new("RGB", (w * S, h * S), FONDO)
    capa = Image.new("RGB", im.size, (0, 0, 0))
    d = ImageDraw.Draw(capa)
    for cx, cy, r, c in [(w * .92, h * .15, h * .9, (30, 60, 130)), (w * .05, h * 1.0, h * .8, (18, 90, 52)),
                         (w * .55, h * .55, h * .6, (55, 35, 95))]:
        d.ellipse(q(cx - r, cy - r, cx + r, cy + r), fill=c)
    capa = capa.filter(ImageFilter.GaussianBlur(h * .35 * S))
    im = Image.blend(im, capa, .55)
    # rejilla de puntos muy sutil
    d = ImageDraw.Draw(im)
    for y in range(0, h, 28):
        for x in range(0, w, 28):
            d.ellipse(q(x - .9, y - .9, x + .9, y + .9), fill=(26, 30, 38))
    return im


def sombra(im, caja, radio, blur=30, alfa=150, color=(0, 0, 0), dy=14):
    capa = Image.new("RGBA", im.size, (0, 0, 0, 0))
    x0, y0, x1, y1 = caja
    ImageDraw.Draw(capa).rounded_rectangle(q(x0, y0 + dy, x1, y1 + dy), q(radio)[0], fill=color + (alfa,))
    capa = capa.filter(ImageFilter.GaussianBlur(blur * S))
    im.alpha_composite(capa)


def logo(tam):
    lg = Image.open(os.path.join(RAIZ, "docs", "logo.png")).convert("RGBA")
    return lg.resize((int(tam * S),) * 2, Image.LANCZOS)


def cursor(im, x, y, tam=30):
    p = [(0, 0), (0, 22), (5.5, 17), (9.5, 26), (13, 24.5), (9, 16), (16, 16)]
    k = tam / 26
    pts = [q(x + a * k, y + b * k) for a, b in p]
    d = ImageDraw.Draw(im)
    d.polygon([tuple(v) for v in pts], fill=(255, 255, 255), outline=(10, 10, 10), width=int(1.6 * S))


def mock(im, x, y, w, l, esc=1.0):
    """Ventana de navegador con resultados, recuadro verde, isla y cursor."""
    k = esc
    def P(a, b): return q(ox + a * k, oy + b * k)
    h = 380
    ox, oy = x, y
    def C(a, b, c, e): return (ox + a * k, oy + b * k, ox + c * k, oy + e * k)
    sombra(im, C(0, 0, w, h), 18 * k, blur=34, alfa=170)
    # halo verde detrás
    halo = Image.new("RGBA", im.size, (0, 0, 0, 0))
    ImageDraw.Draw(halo).rounded_rectangle(q(*C(30, 120, w - 30, h - 40)), q(40)[0], fill=VERDE + (70,))
    im.alpha_composite(halo.filter(ImageFilter.GaussianBlur(60 * S)))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle(q(*C(0, 0, w, h)), q(18 * k)[0], fill=(30, 33, 41), outline=(58, 63, 75), width=S)
    d.rounded_rectangle(q(*C(0, 0, w, 44)), q(18 * k)[0], fill=(38, 42, 52))
    d.rectangle(q(*C(0, 30, w, 44)), fill=(38, 42, 52))
    for i, c in enumerate([(255, 95, 87), (254, 188, 46), (40, 200, 64)]):
        cx = 22 + i * 20
        d.ellipse(q(*C(cx - 6, 16, cx + 6, 28)), fill=c)
    d.rounded_rectangle(q(*C(90, 11, w - 24, 33)), q(11 * k)[0], fill=(24, 27, 34))
    # caja de búsqueda
    d.rounded_rectangle(q(*C(28, 64, w - 28, 104)), q(20 * k)[0], fill=(44, 48, 59), outline=(70, 76, 90), width=S)
    d.text(P(52, 84), l["busca"], font=semi(17 * k), fill=TEXTO, anchor="lm")
    # resultados
    y0 = 124
    for i, r in enumerate(l["res"]):
        yy = y0 + i * 80
        sel = i == 1
        if sel:
            d.rounded_rectangle(q(*C(24, yy - 4, w - 24, yy + 68)), q(14 * k)[0], outline=VERDE, width=int(3.2 * S * k))
        d.rounded_rectangle(q(*C(28, yy, w - 28, yy + 64)), q(12 * k)[0], fill=(40, 44, 54))
        d.text(P(48, yy + 22), r, font=semi(17 * k), fill=AZUL, anchor="lm")
        d.rounded_rectangle(q(*C(48, yy + 41, 48 + (w - 140) * (.8, .62, .7)[i], yy + 50)), q(5 * k)[0], fill=(66, 71, 84))
    cursor(im, ox + (w * .55) * k, oy + (y0 + 80 + 36) * k, 30 * k)
    # isla (arriba, sobresale de la ventana)
    iw, ih = 330, 92
    ix, iy = w / 2 - iw / 2 + 20, -58
    sombra(im, C(ix, iy, ix + iw, iy + ih), 18 * k, blur=22, alfa=190, dy=10)
    d = ImageDraw.Draw(im)
    d.rounded_rectangle(q(*C(ix, iy, ix + iw, iy + ih)), q(18 * k)[0], fill=(17, 19, 25), outline=(64, 70, 84), width=S)
    d.ellipse(q(*C(ix + 16, iy + 18, ix + 30, iy + 32)), fill=VERDE)
    d.text(P(ix + 40, iy + 25), l["isla"], font=semi(15 * k), fill=TEXTO, anchor="lm")
    bw = (iw - 44) / 2
    d.rounded_rectangle(q(*C(ix + 16, iy + 46, ix + 16 + bw, iy + 78)), q(9 * k)[0], fill=(28, 70, 40), outline=VERDE, width=S)
    d.text(P(ix + 16 + bw / 2, iy + 62), l["si"], font=fuerte(15 * k), fill=(140, 240, 160), anchor="mm")
    d.rounded_rectangle(q(*C(ix + 28 + bw, iy + 46, ix + 28 + 2 * bw, iy + 78)), q(9 * k)[0], fill=(38, 42, 52))
    d.text(P(ix + 28 + bw * 1.5, iy + 62), l["no"], font=fuerte(15 * k), fill=TEXTO, anchor="mm")
    # píldora de voz (abajo a la izquierda, sobresale)
    fv = semi(19 * k)
    tw = d.textlength(l["voz"], font=fv) / S / k
    pw, ph = 96 + tw, 58
    px, py = -34, h - 34
    sombra(im, C(px, py, px + pw, py + ph), 29 * k, blur=20, alfa=200, dy=8)
    d = ImageDraw.Draw(im)
    d.rounded_rectangle(q(*C(px, py, px + pw, py + ph)), q(29 * k)[0], fill=(245, 247, 250))
    d.ellipse(q(*C(px + 10, py + 9, px + 50, py + 49)), fill=VERDE)
    for j, bh in enumerate([8, 16, 22, 14, 7]):
        bx = px + 19 + j * 5.5
        d.rounded_rectangle(q(*C(bx, py + 29 - bh / 2, bx + 3, py + 29 + bh / 2)), q(1.5 * k)[0], fill=(255, 255, 255))
    d.text(P(px + 62, py + 29), l["voz"], font=fv, fill=(20, 22, 28), anchor="lm")


def chips(im, x, y, l, ancho, alto=78, sep=14):
    d = ImageDraw.Draw(im)
    n = len(l["chips"])
    cw = (ancho - sep * (n - 1)) / n
    for i, (a, b) in enumerate(l["chips"]):
        cx = x + i * (cw + sep)
        d.rounded_rectangle(q(cx, y, cx + cw, y + alto), q(16)[0], fill=(22, 26, 33), outline=(52, 58, 70), width=S)
        d.text(q(cx + cw / 2, y + alto * .4), a, font=negra(27), fill=VERDE if i != 1 else AZUL, anchor="mm")
        d.text(q(cx + cw / 2, y + alto * .76), b, font=normal(15), fill=GRIS, anchor="mm")


def marca(im, x, y, tam=56, letra=40):
    im.alpha_composite(logo(tam), tuple(q(x, y)))
    ImageDraw.Draw(im).text(q(x + tam + 14, y + tam / 2), "Grabless", font=negra(letra), fill=TEXTO, anchor="lm")


def url(im, x, y, centro=False):
    d = ImageDraw.Draw(im)
    f = semi(20)
    tw = d.textlength(URL, font=f) / S
    w = tw + 60
    if centro:
        x -= w / 2
    d.rounded_rectangle(q(x, y, x + w, y + 44), q(22)[0], fill=(18, 34, 58), outline=AZUL, width=int(1.5 * S))
    gh = Image.new("RGBA", im.size, (0, 0, 0, 0))
    ImageDraw.Draw(gh).ellipse(q(x + 16, y + 14, x + 32, y + 30), fill=AZUL)
    im.alpha_composite(gh)
    d.text(q(x + 42, y + 22), URL, font=f, fill=(220, 232, 255), anchor="lm")


def horizontal(lang, w, h):
    l = T[lang]
    im = fondo(w, h).convert("RGBA")
    m = 64 * w / 1200
    marca(im, m, 52)
    d = ImageDraw.Draw(im)
    d.text(q(m - 4, 130), l["h1"], font=negra(96), fill=VERDE, anchor="la")
    d.text(q(m - 4, 230), l["h2"], font=negra(64 if lang == "es" else 58), fill=TEXTO, anchor="la")
    # subtítulo en dos líneas
    f = normal(22)
    pal, lin, act = l["sub"].split(), [], ""
    for p in pal:
        if d.textlength((act + " " + p).strip(), font=f) / S > 520:
            lin.append(act); act = p
        else:
            act = (act + " " + p).strip()
    lin.append(act)
    for i, s in enumerate(lin):
        d.text(q(m, 330 + i * 32), s, font=f, fill=GRIS, anchor="la")
    chips(im, m, 420, l, 540)
    url(im, m, 530)
    d = ImageDraw.Draw(im)
    mock(im, w - 560 - (w - 1200) / 2, 150, 500, l, esc=1.0)
    d = ImageDraw.Draw(im)
    d.text(q(w - 40, h - 28), l["pie"], font=normal(17), fill=GRIS, anchor="rm")
    return im


def cuadrado(lang, n=1080):
    l = T[lang]
    im = fondo(n, n).convert("RGBA")
    marca(im, n / 2 - 150, 56, 60, 44)
    d = ImageDraw.Draw(im)
    d.text(q(n / 2, 150), l["h1"] + " ", font=negra(112), fill=VERDE, anchor="ma")
    d.text(q(n / 2, 272), l["h2"], font=negra(76), fill=TEXTO, anchor="ma")
    d.text(q(n / 2, 378), l["sub"].split(". ")[0] + ".", font=normal(28), fill=GRIS, anchor="ma")
    mock(im, n / 2 - 290 + 14, 478, 580, l, esc=1.0)
    chips(im, 90, n - 172, l, n - 180, alto=80)
    d = ImageDraw.Draw(im)
    d.text(q(n / 2, n - 46), URL + "   ·   " + l["pie"].split(" · ")[0] + " · " + l["pie"].split(" · ")[1],
           font=semi(22), fill=(200, 214, 240), anchor="mm")
    return im


def guardar(im, nombre, w, h):
    os.makedirs(SALIDA, exist_ok=True)
    ruta = os.path.join(SALIDA, nombre)
    im.convert("RGB").resize((w, h), Image.LANCZOS).save(ruta, optimize=True)
    print(ruta)


if __name__ == "__main__":
    for lang in ("es", "en"):
        guardar(horizontal(lang, 1200, 630), f"grabless_{lang}.png", 1200, 630)
        guardar(cuadrado(lang), f"grabless_{lang}_cuadrado.png", 1080, 1080)
    guardar(horizontal("en", 1280, 640), "grabless_github.png", 1280, 640)
