"""Genera docs/demo.mp4: animación ilustrativa de Grabless (no es una grabación real de pantalla).

Uso:  python herramientas/video_demo.py [--en]      (necesita ffmpeg en el PATH y Pillow)
"""
from __future__ import annotations

import math
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import subprocess

from PIL import Image, ImageDraw, ImageFilter, ImageFont

EN = "--en" in sys.argv
W, H, FPS = 1280, 720, 30
RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SALIDA = os.path.join(RAIZ, "docs", "demo_en.mp4" if EN else "demo.mp4")
FUENTES = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")


def fuente(n, tam):
    try:
        return ImageFont.truetype(os.path.join(FUENTES, n), tam)
    except OSError:
        return ImageFont.load_default()


F = {k: fuente(n, s) for k, (n, s) in {
    "isla": ("seguisb.ttf", 19), "isla_s": ("segoeui.ttf", 15), "isla_i": ("segoeuii.ttf", 15),
    "btn": ("seguisb.ttf", 14), "titulo": ("seguisb.ttf", 64), "sub": ("segoeui.ttf", 26),
    "chico": ("segoeui.ttf", 16), "ui": ("segoeui.ttf", 15), "ui_b": ("seguisb.ttf", 17),
    "grande": ("seguisb.ttf", 30)}.items()}

C = dict(fondo="#0d0f13", isla="#14171d", borde="#2a2f38", texto="#e6edf3", gris="#8b949e",
         verde="#3fb950", azul="#58a6ff", morado="#a371f7", rojo="#f85149", boton="#21262d")

T = {  # textos en los dos idiomas
    "escuchando": ("Escuchando", "Listening"),
    "o1": ("Abre el navegador", "Open the browser"),
    "a1": ("Abriendo navegador…", "Opening browser…"), "r1": ("Abrí el navegador", "Opened the browser"),
    "o2": ("Busca recetas de arroz con pollo", "Search chicken and rice recipes"),
    "a2": ("Escribiendo “recetas de arroz…”", "Typing “chicken and rice…”"), "r2": ("Hecho", "Done"),
    "o3": ("Abre la receta… ammm… la fácil", "Open the recipe… umm… the easy one"),
    "p3": ("¿Esta, “Arroz con pollo fácil”?", "This one, “Easy chicken and rice”?"),
    "o4": ("Sí", "Yes"), "r4": ("Abrí la receta", "Opened the recipe"),
    "busqueda": ("recetas de arroz con pollo", "chicken and rice recipes"),
    "res": (["Arroz con pollo tradicional", "Arroz con pollo fácil", "Arroz con pollo fácil en olla"],
            ["Classic chicken and rice", "Easy chicken and rice", "Easy one-pot chicken and rice"]),
    "lema": ("Habla. Tu PC lo hace.", "Talk. Your PC does it."),
    "pie": ("Código abierto · Apache 2.0 · Español / English", "Open source · Apache 2.0 · English / Español"),
    "nota": ("Animación ilustrativa", "Illustrative animation"),
    "silenciar": ("Silenciar", "Mute"), "detener": ("Detener", "Stop"), "si": ("Sí", "Yes"), "no": ("No", "No"),
    "subt": ("Controla Windows con la voz", "Control Windows with your voice"),
}


def t(k):
    return T[k][1 if EN else 0]


def lerp(a, b, x):
    return a + (b - a) * x


def suave(x):
    x = max(0.0, min(1.0, x))
    return x * x * (3 - 2 * x)


def tramo(s, a, b):
    return suave((s - a) / (b - a)) if b > a else float(s >= a)


def hex2(c, alfa=255):
    return tuple(int(c[i:i + 2], 16) for i in (1, 3, 5)) + (alfa,)


# ------------------------------------------------------------------------------------------- piezas
def logo(tam):
    import logo as _logo   # herramientas/logo.py: el mismo logo que el icono y la web
    return _logo.dibujar(tam)


LOGO_G, LOGO_C = logo(220), logo(120)


def escritorio():
    img = Image.new("RGB", (W, H))
    d = ImageDraw.Draw(img)
    for y in range(H):
        v = y / H
        d.line((0, y, W, y), fill=(int(lerp(22, 12, v)), int(lerp(36, 18, v)), int(lerp(64, 30, v))))
    for cx, cy, r, col in [(980, 200, 420, (60, 90, 170)), (220, 620, 360, (40, 120, 110))]:
        capa = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        ImageDraw.Draw(capa).ellipse((cx - r, cy - r, cx + r, cy + r), fill=col + (60,))
        img.paste(capa.filter(ImageFilter.GaussianBlur(120)), (0, 0), capa.filter(ImageFilter.GaussianBlur(120)))
    d = ImageDraw.Draw(img)
    d.rectangle((0, H - 48, W, H), fill=(20, 22, 28))
    for i in range(5):
        x = W // 2 - 110 + i * 48
        d.rounded_rectangle((x, H - 40, x + 34, H - 8), radius=7, fill=(44, 48, 58) if i != 2 else (58, 98, 170))
    return img


FONDO = escritorio()
NAV_ICONO = (W // 2 - 110 + 2 * 48 + 17, H - 24)
VENT = (150, 90, 1130, 640)
BUSCADOR = (VENT[0] + 210, VENT[1] + 150)
RESULT_Y = [VENT[1] + 230 + i * 92 for i in range(3)]


def ventana(img, alfa, escrito, n_res, receta):
    if alfa <= 0:
        return
    capa = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(capa)
    x1, y1, x2, y2 = VENT
    a = int(255 * alfa)
    d.rounded_rectangle((x1, y1, x2, y2), radius=12, fill=(32, 34, 40, a), outline=(60, 64, 74, a))
    d.rounded_rectangle((x1, y1, x2, y1 + 44), radius=12, fill=(24, 26, 31, a))
    d.rectangle((x1, y1 + 30, x2, y1 + 44), fill=(24, 26, 31, a))
    for i, col in enumerate(("#f85149", "#d29922", "#3fb950")):
        d.ellipse((x1 + 16 + i * 20, y1 + 16, x1 + 28 + i * 20, y1 + 28), fill=hex2(col, a))
    d.rounded_rectangle((x1 + 110, y1 + 10, x2 - 110, y1 + 34), radius=12, fill=(44, 47, 55, a))
    if receta:
        d.text((x1 + 60, y1 + 90), T["res"][1 if EN else 0][1], font=F["grande"], fill=hex2(C["texto"], a))
        for i in range(5):
            d.rounded_rectangle((x1 + 60, y1 + 150 + i * 46, x1 + 60 + [620, 540, 600, 480, 560][i], y1 + 170 + i * 46),
                                radius=8, fill=(58, 62, 72, a))
        d.rounded_rectangle((x2 - 330, y1 + 90, x2 - 60, y1 + 380), radius=14, fill=(200, 140, 60, int(a * .55)))
    else:
        d.rounded_rectangle((x1 + 190, y1 + 130, x2 - 190, y1 + 172), radius=21, fill=(48, 52, 62, a),
                            outline=(80, 86, 98, a))
        d.text((x1 + 214, y1 + 140), escrito or ("Buscar…" if not EN else "Search…"), font=F["ui_b"],
               fill=hex2(C["texto"] if escrito else C["gris"], a))
        for i in range(n_res):
            y = RESULT_Y[i]
            d.rounded_rectangle((x1 + 190, y, x2 - 190, y + 76), radius=12, fill=(40, 43, 51, a))
            d.text((x1 + 214, y + 12), T["res"][1 if EN else 0][i], font=F["ui_b"], fill=hex2(C["azul"], a))
            d.rounded_rectangle((x1 + 214, y + 46, x1 + 214 + 380 - i * 40, y + 58), radius=6, fill=(70, 75, 86, a))
    img.paste(capa, (0, 0), capa)


def cursor(img, x, y, clic=0.0):
    d = ImageDraw.Draw(img, "RGBA")
    if clic > 0:
        r = 10 + 26 * clic
        d.ellipse((x - r, y - r, x + r, y + r), outline=hex2(C["azul"], int(220 * (1 - clic))), width=3)
    p = [(0, 0), (0, 24), (6, 18), (10, 28), (15, 26), (11, 16), (19, 16)]
    d.polygon([(x + a, y + b) for a, b in p], fill=(255, 255, 255), outline=(0, 0, 0))


def recuadro(img, caja, s):
    d = ImageDraw.Draw(img, "RGBA")
    x1, y1, x2, y2 = caja
    pulso = 0.6 + 0.4 * math.sin(s * 6)
    d.rounded_rectangle((x1 - 6, y1 - 6, x2 + 6, y2 + 6), radius=14, outline=hex2(C["verde"], int(255 * pulso)), width=4)


def isla(img, s, modo, texto, oido="", vivo=False, halo=None, pregunta=False, botones=False):
    """modo: 'pildora' o 'abierta'."""
    ancho = 230 if modo == "pildora" else 470
    if modo == "pildora":
        tw = F["isla"].getlength(texto)
        ancho = int(max(200, tw + 78))
    lineas = []
    if oido:
        lineas.append(oido)
    alto = 52
    if modo == "abierta":
        alto = 58 + (34 if oido else 0) + (52 if (pregunta or botones) else 0) + (28 if vivo else 0)
    x1 = (W - ancho) // 2
    y1 = 14
    capa = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(capa)
    if halo:
        v = 0.5 + 0.5 * math.sin(s * math.pi)
        for i, f in enumerate((0.9, 0.5, 0.25)):
            d.rounded_rectangle((x1 - 3 - i * 3, y1 - 3 - i * 3, x1 + ancho + 3 + i * 3, y1 + alto + 3 + i * 3),
                                radius=26 + i * 3, outline=hex2(halo, int(255 * f * (0.45 + 0.55 * v))), width=3)
    d.rounded_rectangle((x1, y1, x1 + ancho, y1 + alto), radius=26 if modo == "pildora" else 22, fill=hex2(C["isla"]))
    cy = y1 + 26
    tipo_col = halo or C["verde"]
    if vivo:
        for i in range(3):
            h = 4 + 5 * abs(math.sin(s * 7 + i * 1.1))
            x = x1 + 24 + i * 6
            d.line((x, cy - h, x, cy + h), fill=hex2(C["verde"]), width=3)
    elif halo:
        a0 = (s * 360) % 360
        d.arc((x1 + 18, cy - 8, x1 + 34, cy + 8), a0, a0 + 110, fill=hex2(halo), width=3)
    else:
        v = 0.5 + 0.5 * math.sin(s * 2 * math.pi / 4)
        r = 8 + 4 * v
        d.ellipse((x1 + 27 - r, cy - r, x1 + 27 + r, cy + r), fill=hex2(tipo_col, 45))
        d.ellipse((x1 + 22, cy - 5, x1 + 32, cy + 5), fill=hex2(tipo_col))
    d.text((x1 + 48, cy), texto, font=F["isla"], fill=hex2(C["texto"]), anchor="lm")
    # micrófono
    mx = x1 + ancho - 26
    d.line((mx, cy - 7, mx, cy + 1), fill=hex2(C["gris"]), width=5)
    d.arc((mx - 6, cy - 6, mx + 6, cy + 6), 0, 180, fill=hex2(C["gris"]), width=2)
    y = y1 + 58
    if modo == "abierta":
        if vivo:
            for i in range(30):
                h = 3 + 7 * abs(math.sin((i + s * 14) * 0.45)) * (0.6 + 0.4 * math.sin(i * 1.3))
                x = x1 + 22 + i * 14.5
                d.line((x, y + 10 - h, x, y + 10 + h), fill=hex2(C["azul"]), width=4)
            y += 28
        if oido:
            d.text((x1 + 22, y + 4), f"“{oido}”", font=F["isla_i"] if vivo else F["isla_s"], fill=hex2(C["gris"]))
            y += 34
        if pregunta:
            bw = (ancho - 44 - 10) // 2
            d.rounded_rectangle((x1 + 22, y, x1 + 22 + bw, y + 40), radius=12, fill=hex2("#1b3323"), outline=hex2("#2d5a3a"))
            d.text((x1 + 22 + bw / 2, y + 20), t("si"), font=F["btn"], fill=hex2(C["verde"]), anchor="mm")
            d.rounded_rectangle((x1 + 32 + bw, y, x1 + 32 + 2 * bw, y + 40), radius=12, fill=hex2(C["boton"]), outline=hex2(C["borde"]))
            d.text((x1 + 32 + 1.5 * bw, y + 20), t("no"), font=F["btn"], fill=hex2(C["texto"]), anchor="mm")
        elif botones:
            bw = (ancho - 44 - 52) // 2
            d.rounded_rectangle((x1 + 22, y, x1 + 22 + bw, y + 40), radius=12, fill=hex2(C["boton"]), outline=hex2(C["borde"]))
            d.text((x1 + 22 + bw / 2, y + 20), t("silenciar"), font=F["btn"], fill=hex2(C["texto"]), anchor="mm")
            d.rounded_rectangle((x1 + 28 + bw, y, x1 + 28 + 2 * bw, y + 40), radius=12, fill=hex2("#3a1f1e"), outline=hex2("#5c2b29"))
            d.text((x1 + 28 + 1.5 * bw, y + 20), t("detener"), font=F["btn"], fill=hex2(C["rojo"]), anchor="mm")
            d.rounded_rectangle((x1 + ancho - 62, y, x1 + ancho - 22, y + 40), radius=12, fill=hex2(C["boton"]), outline=hex2(C["borde"]))
            d.text((x1 + ancho - 42, y + 20), "✕", font=F["btn"], fill=hex2(C["gris"]), anchor="mm")
    img.paste(capa, (0, 0), capa)


def subtitulo(img, texto, alfa=1.0):
    """Lo que dice la persona, abajo, como un subtítulo."""
    if not texto or alfa <= 0:
        return
    capa = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(capa)
    tw = F["sub"].getlength(texto)
    x, y = (W - tw) / 2, H - 112
    d.rounded_rectangle((x - 22, y - 12, x + tw + 22, y + 44), radius=14, fill=(0, 0, 0, int(160 * alfa)))
    d.text((x, y), texto, font=F["sub"], fill=(255, 255, 255, int(255 * alfa)))
    img.paste(capa, (0, 0), capa)


def tarjeta(s, final=False):
    img = Image.new("RGB", (W, H), hex2(C["fondo"])[:3])
    a = tramo(s, 0, 0.6)
    lg = LOGO_G.copy()
    lg.putalpha(lg.getchannel("A").point(lambda p: int(p * a)))
    img.paste(lg, ((W - 220) // 2, 140), lg)
    d = ImageDraw.Draw(img)
    col = lambda c, k=1.0: tuple(int(lerp(13, v, a * k)) for v in hex2(c)[:3])
    d.text((W / 2, 410), "Grabless", font=F["titulo"], fill=col(C["texto"]), anchor="mm")
    d.text((W / 2, 470), t("lema") if final else t("subt"), font=F["sub"], fill=col(C["gris"]), anchor="mm")
    if final:
        d.text((W / 2, 530), t("pie"), font=F["chico"], fill=col(C["gris"], .8), anchor="mm")
    d.text((W - 20, H - 20), t("nota"), font=F["chico"], fill=col("#484f58"), anchor="rd")
    return img


# ------------------------------------------------------------------------------------------- guion
DUR = 23.0


def palabras_hasta(frase, x):
    p = frase.split()
    n = max(1, math.ceil(len(p) * min(1.0, x)))
    return " ".join(p[:n])


def cuadro(s):
    if s < 2.6:
        return tarjeta(s)
    if s >= 20.0:
        return tarjeta(s - 20.0, final=True)
    img = FONDO.copy()
    # ventana
    alfa_v = tramo(s, 7.4, 7.9)
    escrito = ""
    if s >= 11.4:
        b = t("busqueda")
        escrito = b[:int(len(b) * tramo(s, 11.4, 12.6))]
    n_res = 0 if s < 12.9 else min(3, 1 + int((s - 12.9) / 0.15))
    receta = s >= 17.6
    ventana(img, alfa_v, escrito, n_res, receta)
    caja2 = (VENT[0] + 190, RESULT_Y[1], VENT[2] - 190, RESULT_Y[1] + 76)
    if 15.4 <= s < 17.4:
        recuadro(img, caja2, s)

    # cursor: puntos clave (momento, x, y)
    claves = [(0, 760, 420), (6.2, 760, 420), (7.0, *NAV_ICONO), (10.6, *NAV_ICONO),
              (11.3, *BUSCADOR), (14.8, *BUSCADOR), (15.4, (caja2[0] + caja2[2]) // 2, caja2[1] + 38),
              (23, (caja2[0] + caja2[2]) // 2, caja2[1] + 38)]
    for (ta, xa, ya), (tb, xb, yb) in zip(claves, claves[1:]):
        if ta <= s <= tb:
            k = tramo(s, ta, tb)
            cx, cy = lerp(xa, xb, k), lerp(ya, yb, k)
            break
    clic = 0.0
    for tc in (7.1, 11.35, 17.2):
        if tc <= s < tc + 0.4:
            clic = (s - tc) / 0.4

    # isla y subtítulos
    sub, sub_a = "", 0.0
    def oyendo(frase, a, b):
        return palabras_hasta(frase, tramo(s, a, b - 0.3))
    if s < 4.0:
        isla(img, s, "pildora", t("escuchando"))
    elif s < 6.0:
        o = oyendo(t("o1"), 4.0, 6.0)
        isla(img, s, "abierta", t("escuchando") + "…", o, vivo=True)
        sub, sub_a = o, 1
    elif s < 7.6:
        isla(img, s, "abierta", t("a1"), "", halo=C["azul"], botones=True)
    elif s < 8.8:
        isla(img, s, "pildora", t("r1"))
    elif s < 10.8:
        o = oyendo(t("o2"), 8.8, 10.8)
        isla(img, s, "abierta", t("escuchando") + "…", o, vivo=True)
        sub, sub_a = o, 1
    elif s < 12.9:
        isla(img, s, "abierta", t("a2"), "", halo=C["azul"], botones=True)
    elif s < 13.6:
        isla(img, s, "pildora", t("r2"))
    elif s < 15.4:
        o = oyendo(t("o3"), 13.6, 15.6)
        isla(img, s, "abierta", t("escuchando") + "…", o, vivo=True)
        sub, sub_a = o, 1
    elif s < 16.6:
        isla(img, s, "abierta", t("p3"), "", pregunta=True)
    elif s < 17.4:
        isla(img, s, "abierta", t("p3"), t("o4"), pregunta=True)
        sub, sub_a = t("o4"), 1
    else:
        isla(img, s, "pildora", t("r4"))
    subtitulo(img, sub, sub_a)
    if s < 19.6:
        cursor(img, int(cx), int(cy), clic)
    # fundido a la tarjeta final
    if s > 19.4:
        negro = Image.new("RGB", (W, H), hex2(C["fondo"])[:3])
        img = Image.blend(img, negro, tramo(s, 19.4, 20.0))
    return img


def main():
    os.makedirs(os.path.dirname(SALIDA), exist_ok=True)
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
           "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "medium", "-crf", "22",
           "-pix_fmt", "yuv420p", "-movflags", "+faststart", SALIDA]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    n = int(DUR * FPS)
    for i in range(n):
        p.stdin.write(cuadro(i / FPS).tobytes())
    p.stdin.close()
    p.wait()
    print(SALIDA, f"{os.path.getsize(SALIDA) / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
