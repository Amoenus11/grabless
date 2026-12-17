"""Vídeo demo de Grabless con narración, música y animación (ilustrativo: no es una grabación de pantalla).

    python herramientas/narracion.py                      (una vez: crea las voces en herramientas/.voces)
    python herramientas/video_demo.py [--en] --musica pieza.ogg [--inicio S] [--credito "…"] [--salida f.mp4]

--musica   pieza de dominio público. Su último golpe fuerte cae justo en el logo final.
--inicio   opcional: la intro usa la pieza desde S segundos y cruza al final de la pieza en las cifras.
--muestras N   en vez del vídeo, guarda una hoja con N fotogramas (para revisar rápido).
Necesita ffmpeg en el PATH, Pillow y numpy.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import subprocess
import sys
import wave
from functools import lru_cache

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
RAIZ = os.path.dirname(AQUI)

ap = argparse.ArgumentParser()
ap.add_argument("--en", action="store_true")
ap.add_argument("--musica", required=True)
ap.add_argument("--inicio", type=float)
ap.add_argument("--credito", default="")
ap.add_argument("--salida")
ap.add_argument("--muestras", type=int)
ARG = ap.parse_args()
EN = ARG.en
IDI = "en" if EN else "es"
W, H, FPS, SR = 1280, 720, 30, 48000
FUENTES = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
NOMBRE = os.path.splitext(os.path.basename(ARG.musica))[0]
SALIDA = ARG.salida or os.path.join(RAIZ, "borradores", f"demo_{IDI}_{NOMBRE}.mp4")


def fuente(n, tam):
    try:
        return ImageFont.truetype(os.path.join(FUENTES, n), tam)
    except OSError:
        return ImageFont.load_default()


F = {k: fuente(n, s) for k, (n, s) in {
    "isla": ("seguisb.ttf", 19), "isla_s": ("segoeui.ttf", 15), "isla_i": ("segoeuii.ttf", 15),
    "btn": ("seguisb.ttf", 14), "titulo": ("seguibl.ttf", 70), "chico": ("segoeui.ttf", 16),
    "ui": ("segoeui.ttf", 15), "ui_b": ("seguisb.ttf", 17), "grande": ("seguisb.ttf", 30),
    "k_xl": ("seguibl.ttf", 112), "k_l": ("seguibl.ttf", 74), "k_m": ("seguisb.ttf", 44),
    "k_s": ("seguisb.ttf", 32), "sub": ("segoeui.ttf", 27), "sub_n": ("seguisb.ttf", 27),
    "url": ("seguisb.ttf", 24), "etq": ("segoeui.ttf", 22)}.items()}

C = dict(fondo="#0d0f13", isla="#14171d", borde="#2a2f38", texto="#e6edf3", gris="#8b949e",
         verde="#3fb950", azul="#58a6ff", morado="#a371f7", rojo="#f85149", boton="#21262d")

T = {  # textos en pantalla
    "escuchando": ("Escuchando", "Listening"),
    "a1": ("Abriendo navegador…", "Opening browser…"), "r1": ("Abrí el navegador", "Opened the browser"),
    "a2": ("Escribiendo “recetas de arroz…”", "Typing “chicken and rice…”"), "r2": ("Hecho", "Done"),
    "p3": ("¿Esta, “Arroz con pollo fácil”?", "This one, “Easy chicken and rice”?"),
    "r4": ("Abrí la receta", "Opened the recipe"),
    "busqueda": ("recetas de arroz con pollo", "chicken and rice recipes"),
    "res": (["Arroz con pollo tradicional", "Arroz con pollo fácil", "Arroz con pollo fácil en olla"],
            ["Classic chicken and rice", "Easy chicken and rice", "Easy one-pot chicken and rice"]),
    "lema": ("Habla. Tu PC lo hace.", "Talk. Your PC does it."),
    "pie": ("Código abierto · Apache 2.0 · Español / English", "Open source · Apache 2.0 · English / Español"),
    "nota": ("Animación ilustrativa", "Illustrative animation"),
    "silenciar": ("Silenciar", "Mute"), "detener": ("Detener", "Stop"), "si": ("Sí", "Yes"), "no": ("No", "No"),
    "c1": ("órdenes simples", "simple commands"), "c2": ("locales, sin IA", "local, no AI"),
    "chip": ("Reconocimiento de voz local · Whisper", "On-device speech recognition · Whisper"),
    "musica": ("Música: ", "Music: "), "buscar": ("Buscar…", "Search…"),
    "url": ("amoenus11.github.io/grabless", "amoenus11.github.io/grabless"),
}
ACENTOS = {"voz", "voice", "grabless", "vivo", "live", "segundo", "second", "tokens", "nunca", "never",
           "habla", "talk", "pregunta", "asks"}


def t(k):
    return T[k][1 if EN else 0]


# ------------------------------------------------------------------------------------------- curvas
def lerp(a, b, x):
    return a + (b - a) * x


def suave(x):
    x = max(0.0, min(1.0, x))
    return x * x * (3 - 2 * x)


def cubica(x):
    x = max(0.0, min(1.0, x))
    return 4 * x ** 3 if x < .5 else 1 - (-2 * x + 2) ** 3 / 2


def salto(x):  # sale con un pequeño rebote (back-out)
    x = max(0.0, min(1.0, x))
    c1 = 1.9
    return 1 + (c1 + 1) * (x - 1) ** 3 + c1 * (x - 1) ** 2


def tramo(s, a, b):
    return suave((s - a) / (b - a)) if b > a else float(s >= a)


def hex2(c, alfa=255):
    return tuple(int(c[i:i + 2], 16) for i in (1, 3, 5)) + (alfa,)


def limpio(tk):
    return tk.strip(".,¿?¡!…“”\"«»:;").lower()


# ------------------------------------------------------------------------------------------- voces y guion
VOCES = os.path.join(AQUI, ".voces", IDI)
L, EV = {}, {}


def tokens(texto, pal):
    toks = texto.split()
    if len(toks) == len(pal):
        return [(tk, p[1], p[2]) for tk, p in zip(toks, pal)]
    a, b, n = pal[0][1], pal[-1][2], len(toks)
    return [(tk, a + (b - a) * i / n, a + (b - a) * (i + 1) / n) for i, tk in enumerate(toks)]


def pon(clave, c):
    with open(os.path.join(VOCES, clave + ".json"), encoding="utf-8") as f:
        d = json.load(f)
    pal = [(p["w"], c + p["t"], c + p["t"] + p["d"]) for p in d["palabras"]]
    L[clave] = dict(c=c, ini=pal[0][1], fin=pal[-1][2], tok=tokens(d["texto"], pal), quien=d["quien"])
    return L[clave]


def cuando(clip, *palabras):
    for tk, a, _ in clip["tok"]:
        if limpio(tk) in palabras:
            return a
    return clip["ini"]


def frases(toks):
    out = [[]]
    for x in toks:
        out[-1].append(x)
        if x[0][-1] in ".?!":
            out.append([])
    return [f for f in out if f]


n1 = pon("n1", 0.45)
n2 = pon("n2", n1["fin"] + 0.4)
EV["slam1"] = n2["tok"][-1][1]
EV["escena"] = n2["fin"] + 0.55
u1 = pon("u1", EV["escena"] + 0.45)
EV["abre"] = u1["fin"] + 0.2
EV["clic1"] = EV["abre"] + 0.75
EV["ventana"] = EV["clic1"] + 0.12
EV["hecho1"] = EV["clic1"] + 0.6
u2 = pon("u2", EV["hecho1"] + 0.35)
EV["escribe"] = u2["fin"] + 0.3
EV["escrito"] = EV["escribe"] + 1.1
EV["resultados"] = EV["escrito"] + 0.25
EV["hecho2"] = EV["resultados"] + 0.55
n3 = pon("n3", u2["fin"] + 0.35)
u3 = pon("u3", max(n3["fin"], EV["hecho2"]) + 0.35)
EV["pregunta"] = u3["fin"] + 0.25
n4 = pon("n4", EV["pregunta"] + 0.45)
u4 = pon("u4", n4["fin"] + 0.3)
EV["clic3"] = u4["fin"] + 0.2
EV["receta"] = EV["clic3"] + 0.15
EV["cifras"] = EV["receta"] + 1.4
n5 = pon("n5", EV["cifras"] + 0.35)
EV["privado"] = n5["fin"] + 0.4
n6 = pon("n6", EV["privado"] + 0.3)
EV["final"] = n6["fin"] + 0.5
n7 = pon("n7", EV["final"] + 0.35)
EV["slam2"] = n7["tok"][0][1]
DUR = n7["fin"] + 2.8
N = int(DUR * FPS)


# ------------------------------------------------------------------------------------------- audio
def leer_audio(ruta):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", ruta, "-ac", "2", "-ar", str(SR), "-f", "f32le", "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.float32).reshape(-1, 2).copy()


def rms_marcos(x, hop):
    m = x.mean(axis=1) if x.ndim == 2 else x
    n = len(m) // hop
    return np.sqrt((m[:n * hop].reshape(n, hop) ** 2).mean(axis=1) + 1e-12)


def ataques(x, hop=512):
    """Golpes de la música: (segundo, fuerza 0..1)."""
    r = rms_marcos(x, hop)
    lg = np.log(r + 1e-4)
    d = np.maximum(0, np.diff(lg, prepend=lg[0])) * (r / r.max()) ** .5
    out = []
    umbral = d.mean() + 1.6 * d.std()
    for i in range(6, len(d) - 6):
        if d[i] > umbral and d[i] == d[i - 6:i + 7].max():
            out.append((i * hop / SR, d[i]))
    if not out:
        return []
    m = max(f for _, f in out)
    return [(a, f / m) for a, f in out]


def ultimo_golpe(x):
    """El acorde más fuerte de los últimos 3 s con la orquesta a pleno (no el silencio del final)."""
    cola = x[-int(30 * SR):]
    base = len(x) / SR - len(cola) / SR
    r = rms_marcos(cola, 512)
    r = r / r.max()
    d = np.maximum(0, np.diff(r, prepend=r[0]))
    golpes = [(i, d[i] * r[i:i + 20].mean()) for i in range(6, len(r) - 6)
              if d[i] == d[i - 6:i + 7].max() and r[i:i + 20].mean() > .45]
    if not golpes:
        return len(x) / SR - 3
    ultimo = golpes[-1][0]
    cerca = [g for g in golpes if g[0] >= ultimo - 3 * SR / 512]
    return base + max(cerca, key=lambda g: g[1])[0] * 512 / SR


def tramo_audio(x, desde, n):
    out = np.zeros((n, 2), np.float32)
    i0 = int(round(desde * SR))
    a, b = max(0, i0), min(len(x), i0 + n)
    if b > a:
        out[a - i0:b - i0] = x[a:b]
    return out


def lp(x, a):
    y = np.empty_like(x)
    acc = 0.0
    a = np.broadcast_to(np.asarray(a, np.float64), x.shape)
    for i in range(len(x)):
        acc += a[i] * (x[i] - acc)
        y[i] = acc
    return y


RNG = np.random.default_rng(7)


def sfx(tipo):
    if tipo == "whoosh":
        n = int(.75 * SR)
        u = np.linspace(0, 1, n)
        y = lp(RNG.standard_normal(n), 0.015 + 0.22 * np.sin(np.pi * u) ** 2) * np.sin(np.pi * u) ** 1.6
        y = y / np.abs(y).max() * .22
        return np.stack([y * (1 - .6 * u), y * (.4 + .6 * u)], 1)
    if tipo == "boom":
        tt = np.arange(int(1.6 * SR)) / SR
        f = 42 + 70 * np.exp(-tt * 11)
        y = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-tt * 2.8)
        y += lp(RNG.standard_normal(len(tt)), .06) * np.exp(-tt * 16) * 2.5
        y = y / np.abs(y).max() * .55
        return np.stack([y, y], 1)
    if tipo == "clic":
        tt = np.arange(int(.05 * SR)) / SR
        y = np.sin(2 * np.pi * 2300 * tt) * np.exp(-tt * 170) * .5 + RNG.standard_normal(len(tt)) * np.exp(-tt * 700) * .3
        y = y / np.abs(y).max() * .16
        return np.stack([y, y], 1)
    tt = np.arange(int(.1 * SR)) / SR  # pop
    y = np.sin(2 * np.pi * np.cumsum(650 + 9000 * tt) / SR) * np.exp(-tt * 42)
    y = y / np.abs(y).max() * .11
    return np.stack([y, y], 1)


def sumar(pista, clip, en, g=1.0):
    i = int(en * SR)
    j = min(len(pista), i + len(clip))
    if j > i:
        pista[i:j] += clip[:j - i] * g


def mezcla():
    n = int(DUR * SR)
    voz, narr = np.zeros((n, 2), np.float32), np.zeros((n, 2), np.float32)
    for clave, c in L.items():
        a = leer_audio(os.path.join(VOCES, clave + ".mp3"))
        a *= 0.1 / (rms_marcos(a, 1024).max() + 1e-9)
        if c["quien"] == "narrador":
            a *= 1.15
            sumar(narr, a, c["c"])
        sumar(voz, a, c["c"])
    # música
    m = leer_audio(ARG.musica)
    golpe = ultimo_golpe(m)
    desfase = golpe - EV["slam2"]
    musica = tramo_audio(m, desfase, n)
    if ARG.inicio is not None:
        xa, xb = EV["cifras"] - 1.1, EV["cifras"] + 0.15
        intro = tramo_audio(m, ARG.inicio, n)
        u = np.clip((np.arange(n) / SR - xa) / (xb - xa), 0, 1)[:, None]
        musica = intro * np.cos(u * np.pi / 2) + musica * np.sin(u * np.pi / 2)
    tt = np.arange(n) / SR
    musica *= (np.clip(tt / .3, 0, 1) * np.clip((DUR - tt) / 1.2, 0, 1))[:, None]
    r = rms_marcos(musica[int(1 * SR):int(EV["final"] * SR)], 1024)
    musica *= 0.07 / (np.percentile(r, 90) + 1e-9)
    golpes = ataques(musica)
    # la voz baja la música (ducking): envolvente con ataque rápido y salida lenta
    hop = 480
    e = rms_marcos(voz, hop)
    env, acc = np.empty_like(e), 0.0
    for i, v in enumerate(e):
        acc += (0.6 if v > acc else 0.04) * (v - acc)
        env[i] = acc
    db = -11.0 * np.clip(env / 0.03, 0, 1)
    g = np.repeat(10 ** (db / 20), hop)
    g = np.pad(g, (0, n - len(g)), constant_values=1.0)[:n]
    out = voz + musica * g[:, None]
    # efectos
    for en in (EV["escena"] - .3, EV["receta"] - .2, EV["cifras"] - .3, EV["privado"] - .3, EV["final"] - .3):
        sumar(out, sfx("whoosh"), en)
    for en in (EV["slam1"], EV["slam2"]):
        sumar(out, sfx("boom"), en - .02)
    for en in (EV["clic1"], EV["escribe"] - .05, EV["clic3"]):
        sumar(out, sfx("clic"), en)
    for en in (EV["ventana"], EV["resultados"], EV["resultados"] + .12, EV["resultados"] + .24, EV["pregunta"],
               cuando(n5, "segundo", "second"), cuando(n5, "tokens")):
        sumar(out, sfx("pop"), en)
    out *= 0.89 / max(1e-9, np.abs(out).max())
    os.makedirs(os.path.dirname(SALIDA), exist_ok=True)
    ruta = os.path.splitext(SALIDA)[0] + ".wav"
    with wave.open(ruta, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((out * 32767).astype("<i2").tobytes())
    # pulsos visuales: un fotograma por golpe, decae rápido
    pulso = np.zeros(N)
    for a, f in golpes:
        if f < .25:
            continue
        i0 = int(a * FPS)
        for k in range(0, 12):
            if i0 + k < N:
                pulso[i0 + k] = max(pulso[i0 + k], f * math.exp(-k / 3.2))
    # forma de onda del narrador (para la intro)
    envn = rms_marcos(narr, SR // 100)
    print(f"música: golpe final {golpe:.2f}s de la pieza -> {EV['slam2']:.2f}s del vídeo, {len(golpes)} golpes")
    return ruta, pulso, envn / max(1e-9, envn.max())


# ------------------------------------------------------------------------------------------- dibujo
@lru_cache(maxsize=None)
def sprite(texto, fk, color):
    f = F[fk]
    l, t_, r, b = f.getbbox(texto, anchor="mm")
    p = 8
    im = Image.new("RGBA", (int(r - l) + 2 * p, int(b - t_) + 2 * p), (0, 0, 0, 0))
    ImageDraw.Draw(im).text((p - l, p - t_), texto, font=f, fill=hex2(color), anchor="mm")
    return im, p - l, p - t_


def con_alfa(im, a):
    if a >= .999:
        return im
    im = im.copy()
    im.putalpha(im.getchannel("A").point(lambda v: int(v * max(0.0, a))))
    return im


def pegar(img, spr, cx, cy, esc=1.0, alfa=1.0):
    im, ax, ay = spr
    if alfa <= 0.01 or esc <= 0.01:
        return
    if abs(esc - 1) > .005:
        im = im.resize((max(1, int(im.width * esc)), max(1, int(im.height * esc))), Image.BICUBIC)
        ax, ay = ax * esc, ay * esc
    im = con_alfa(im, alfa)
    img.paste(im, (int(round(cx - ax)), int(round(cy - ay))), im)


def linea(img, toks, s, cy, fk, color=None, alfa=1.0, pop=.3, y_extra=22):
    """Palabras que entran una a una en su momento exacto (tipografía cinética)."""
    if not toks:
        return
    f = F[fk]
    esp = f.getlength(" ")
    anchos = [f.getlength(tk) for tk, *_ in toks]
    total = sum(anchos) + esp * (len(toks) - 1)
    eg = min(1.0, (W - 140) / total)
    x = W / 2 - total * eg / 2
    for (tk, a, _), an in zip(toks, anchos):
        k = (s - a + .05) / pop
        if k > 0:
            e = salto(k)
            col = C["verde"] if limpio(tk) in ACENTOS else (color or C["texto"])
            pegar(img, sprite(tk, fk, col), x + an * eg / 2, cy + (1 - min(1, k)) * y_extra,
                  eg * (.6 + .4 * e), alfa * min(1, k * 2.5))
        x += (an + esp) * eg


def logo(tam):
    import logo as _logo   # herramientas/logo.py: el mismo logo que el icono y la web
    return _logo.dibujar(tam)


LOGO_G = logo(220)


def fondo_estrellas():
    img = Image.new("RGB", (W + 400, H + 300), hex2(C["fondo"])[:3])
    capa = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(capa)
    for cx, cy, r, col in [(1100, 260, 380, (50, 90, 190)), (300, 700, 340, (30, 140, 100)),
                           (760, 520, 260, (120, 70, 190))]:
        d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=col + (90,))
    capa = capa.filter(ImageFilter.GaussianBlur(130))
    img.paste(capa, (0, 0), capa)
    return img


OSCURO = Image.new("RGB", (W, H), hex2(C["fondo"])[:3])
BRUMA = fondo_estrellas()


def fondo_oscuro(s, p):
    ox = 200 + 160 * math.sin(s * .21)
    oy = 150 + 110 * math.cos(s * .17)
    b = BRUMA.crop((int(ox), int(oy), int(ox) + W, int(oy) + H))
    return Image.blend(OSCURO, b, .62 + .38 * p)


def escritorio():
    img = Image.new("RGB", (W, H))
    d = ImageDraw.Draw(img)
    for y in range(H):
        v = y / H
        d.line((0, y, W, y), fill=(int(lerp(22, 12, v)), int(lerp(36, 18, v)), int(lerp(64, 30, v))))
    for cx, cy, r, col in [(980, 200, 420, (60, 90, 170)), (220, 620, 360, (40, 120, 110))]:
        capa = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        ImageDraw.Draw(capa).ellipse((cx - r, cy - r, cx + r, cy + r), fill=col + (60,))
        capa = capa.filter(ImageFilter.GaussianBlur(120))
        img.paste(capa, (0, 0), capa)
    d = ImageDraw.Draw(img)
    d.rectangle((0, H - 48, W, H), fill=(20, 22, 28))
    for i in range(5):
        x = W // 2 - 110 + i * 48
        d.rounded_rectangle((x, H - 40, x + 34, H - 8), radius=7, fill=(44, 48, 58) if i != 2 else (58, 98, 170))
    return img


FONDO = escritorio()
NAV_ICONO = (W // 2 - 110 + 2 * 48 + 17, H - 24)
VENT = (150, 90, 1130, 640)
BUSCADOR = (VENT[0] + 230, VENT[1] + 151)
RESULT_Y = [VENT[1] + 230 + i * 92 for i in range(3)]
CAJA2 = (VENT[0] + 190, RESULT_Y[1], VENT[2] - 190, RESULT_Y[1] + 76)
CAJA2_C = ((CAJA2[0] + CAJA2[2]) // 2, CAJA2[1] + 38)


def pegar_capa(img, capa, caja, esc, alfa=1.0):
    """Pega una capa a tamaño completo escalada respecto al centro de 'caja'."""
    if abs(esc - 1) < .004 and alfa >= .999:
        img.paste(capa, (0, 0), capa)
        return
    x1, y1, x2, y2 = caja
    trozo = capa.crop(caja)
    nw, nh = max(1, int((x2 - x1) * esc)), max(1, int((y2 - y1) * esc))
    trozo = con_alfa(trozo.resize((nw, nh), Image.BICUBIC), alfa)
    cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
    img.paste(trozo, (int(cx - nw / 2), int(cy - nh / 2)), trozo)


def ventana(img, s):
    k = (s - EV["ventana"]) / .45
    if k <= 0:
        return
    capa = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(capa)
    x1, y1, x2, y2 = VENT
    d.rounded_rectangle((x1, y1, x2, y2), radius=12, fill=(32, 34, 40, 255), outline=(60, 64, 74, 255))
    d.rounded_rectangle((x1, y1, x2, y1 + 44), radius=12, fill=(24, 26, 31, 255))
    d.rectangle((x1, y1 + 30, x2, y1 + 44), fill=(24, 26, 31, 255))
    for i, col in enumerate(("#f85149", "#d29922", "#3fb950")):
        d.ellipse((x1 + 16 + i * 20, y1 + 16, x1 + 28 + i * 20, y1 + 28), fill=hex2(col))
    d.rounded_rectangle((x1 + 110, y1 + 10, x2 - 110, y1 + 34), radius=12, fill=(44, 47, 55, 255))
    if s >= EV["receta"]:
        kr = (s - EV["receta"]) / .6
        d.text((x1 + 60, y1 + 90), T["res"][1 if EN else 0][1], font=F["grande"], fill=hex2(C["texto"]))
        for i in range(5):
            w = [620, 540, 600, 480, 560][i] * salto(kr * 2 - i * .25)
            if w > 4:
                d.rounded_rectangle((x1 + 60, y1 + 150 + i * 46, x1 + 60 + w, y1 + 170 + i * 46), radius=8,
                                    fill=(58, 62, 72, 255))
        a = int(255 * .55 * min(1, kr * 2))
        d.rounded_rectangle((x2 - 330, y1 + 90, x2 - 60, y1 + 380), radius=14, fill=(200, 140, 60, a))
    else:
        activo = EV["escribe"] - .1 <= s < EV["resultados"]
        d.rounded_rectangle((x1 + 190, y1 + 130, x2 - 190, y1 + 172), radius=21, fill=(48, 52, 62, 255),
                            outline=hex2(C["azul"]) if activo else (80, 86, 98, 255), width=2 if activo else 1)
        b = t("busqueda")
        escrito = b[:int(len(b) * tramo(s, EV["escribe"], EV["escrito"]))] if s >= EV["escribe"] else ""
        d.text((x1 + 214, y1 + 140), escrito or t("buscar"), font=F["ui_b"],
               fill=hex2(C["texto"] if escrito else C["gris"]))
        if activo and int(s * 2.4) % 2 == 0:
            cx = x1 + 216 + F["ui_b"].getlength(escrito)
            d.line((cx, y1 + 140, cx, y1 + 162), fill=hex2(C["texto"]), width=2)
        for i in range(3):
            kk = (s - EV["resultados"] - i * .12) / .35
            if kk <= 0:
                continue
            e = salto(kk)
            y = RESULT_Y[i] + (1 - e) * 26
            a = int(255 * min(1, kk * 2))
            d.rounded_rectangle((x1 + 190, y, x2 - 190, y + 76), radius=12, fill=(40, 43, 51, a))
            d.text((x1 + 214, y + 12), T["res"][1 if EN else 0][i], font=F["ui_b"], fill=hex2(C["azul"], a))
            d.rounded_rectangle((x1 + 214, y + 46, x1 + 214 + 380 - i * 40, y + 58), radius=6, fill=(70, 75, 86, a))
    pegar_capa(img, capa, (x1 - 10, y1 - 10, x2 + 10, y2 + 10), .82 + .18 * salto(k), min(1, k * 2.5))


def cursor(img, x, y, clic=0.0):
    d = ImageDraw.Draw(img, "RGBA")
    if clic > 0:
        for j, (r0, r1) in enumerate(((10, 40), (6, 26))):
            r = r0 + (r1 - r0) * clic
            d.ellipse((x - r, y - r, x + r, y + r), outline=hex2(C["azul"], int(230 * (1 - clic))), width=3 - j)
    p = [(0, 0), (0, 24), (6, 18), (10, 28), (15, 26), (11, 16), (19, 16)]
    d.polygon([(x + a, y + b) for a, b in p], fill=(255, 255, 255), outline=(0, 0, 0))


def recuadro(img, s):
    k = (s - EV["pregunta"]) / .4
    if k <= 0 or s >= EV["receta"]:
        return
    d = ImageDraw.Draw(img, "RGBA")
    x1, y1, x2, y2 = CAJA2
    m = 6 + 34 * (1 - salto(k))
    pulso = .6 + .4 * math.sin(s * 7)
    a = int(255 * pulso * min(1, k * 2))
    d.rounded_rectangle((x1 - m, y1 - m, x2 + m, y2 + m), radius=14, outline=hex2(C["verde"], a), width=4)
    if k < 2.2:  # onda verde al aparecer
        r = (k / 2.2)
        mm = m + 60 * r
        d.rounded_rectangle((x1 - mm, y1 - mm, x2 + mm, y2 + mm), radius=20,
                            outline=hex2(C["verde"], int(150 * (1 - r))), width=3)


def isla(img, s, modo, texto, oido="", vivo=False, halo=None, pregunta=False, botones=False, esc=1.0):
    ancho = 470
    if modo == "pildora":
        ancho = int(max(200, F["isla"].getlength(texto) + 78))
    alto = 52
    if modo == "abierta":
        alto = 58 + (34 if oido else 0) + (52 if (pregunta or botones) else 0) + (28 if vivo else 0)
    x1, y1 = (W - ancho) // 2, 14
    capa = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(capa)
    if halo:
        v = .5 + .5 * math.sin(s * math.pi)
        for i, f in enumerate((.9, .5, .25)):
            d.rounded_rectangle((x1 - 3 - i * 3, y1 - 3 - i * 3, x1 + ancho + 3 + i * 3, y1 + alto + 3 + i * 3),
                                radius=26 + i * 3, outline=hex2(halo, int(255 * f * (.45 + .55 * v))), width=3)
    d.rounded_rectangle((x1, y1, x1 + ancho, y1 + alto), radius=26 if modo == "pildora" else 22,
                        fill=hex2(C["isla"]), outline=hex2(C["borde"]))
    cy = y1 + 26
    if vivo:
        for i in range(3):
            h = 4 + 5 * abs(math.sin(s * 7 + i * 1.1))
            x = x1 + 24 + i * 6
            d.line((x, cy - h, x, cy + h), fill=hex2(C["verde"]), width=3)
    elif halo:
        a0 = (s * 360) % 360
        d.arc((x1 + 18, cy - 8, x1 + 34, cy + 8), a0, a0 + 110, fill=hex2(halo), width=3)
    else:
        v = .5 + .5 * math.sin(s * 2 * math.pi / 4)
        r = 8 + 4 * v
        d.ellipse((x1 + 27 - r, cy - r, x1 + 27 + r, cy + r), fill=hex2(C["verde"], 45))
        d.ellipse((x1 + 22, cy - 5, x1 + 32, cy + 5), fill=hex2(C["verde"]))
    d.text((x1 + 48, cy), texto, font=F["isla"], fill=hex2(C["texto"]), anchor="lm")
    mx = x1 + ancho - 26
    d.line((mx, cy - 7, mx, cy + 1), fill=hex2(C["gris"]), width=5)
    d.arc((mx - 6, cy - 6, mx + 6, cy + 6), 0, 180, fill=hex2(C["gris"]), width=2)
    y = y1 + 58
    if modo == "abierta":
        if vivo:
            for i in range(30):
                h = 3 + 7 * abs(math.sin((i + s * 14) * .45)) * (.6 + .4 * math.sin(i * 1.3))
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
    caja = (x1 - 14, 0, x1 + ancho + 14, y1 + alto + 14)
    pegar_capa(img, capa, caja, esc, min(1.0, .3 + esc))


def subtitulo(img, clip, s):
    """Subtítulo karaoke: lo ya dicho en blanco, lo que falta en gris. Verde = la persona; blanco = narrador."""
    a = min(tramo(s, clip["ini"] - .25, clip["ini"]), 1 - tramo(s, clip["fin"] + .45, clip["fin"] + .7))
    if a <= 0:
        return
    usuaria = clip["quien"] == "usuaria"
    fk = "sub" if usuaria else "sub_n"
    f = F[fk]
    esp = f.getlength(" ")
    toks = clip["tok"]
    total = sum(f.getlength(tk) for tk, *_ in toks) + esp * (len(toks) - 1) + (30 if usuaria else 0)
    x, y = (W - total) / 2, H - 92
    capa = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(capa)
    d.rounded_rectangle((x - 22, y - 26, x + total + 22, y + 26), radius=16, fill=(0, 0, 0, int(170 * a)))
    if usuaria:
        d.ellipse((x, y - 7, x + 14, y + 7), fill=hex2(C["verde"], int(255 * a)))
        x += 30
    for tk, t0, _ in toks:
        dicho = s >= t0
        col = (255, 255, 255) if dicho else (150, 156, 166)
        d.text((x, y), tk, font=f, fill=col + (int(255 * a),), anchor="lm")
        x += f.getlength(tk) + esp
    img.paste(capa, (0, 0), capa)


def onda_slam(img, s, t0, cx, cy, col=C["azul"]):
    k = (s - t0) / .9
    if not 0 < k < 1:
        return
    d = ImageDraw.Draw(img, "RGBA")
    for j, (r_fin, w) in enumerate(((760, 7), (520, 4))):
        r = 70 + r_fin * (1 - (1 - k) ** 3)
        d.ellipse((cx - r, cy - r, cx + r, cy + r), outline=hex2(col, int(220 * (1 - k) ** 1.4)), width=w)


def logo_slam(img, s, t0, cx, cy):
    k = (s - t0) / .42
    if k <= 0:
        return
    esc = 2.6 + (1 - 2.6) * salto(k)
    im = LOGO_G.resize((int(220 * esc), int(220 * esc)), Image.BICUBIC) if abs(esc - 1) > .005 else LOGO_G
    im = con_alfa(im, min(1, k * 3))
    img.paste(im, (int(cx - im.width / 2), int(cy - im.height / 2)), im)


def destello(img, s, t0, dur=.22, fuerza=.55):
    k = (s - t0) / dur
    if not 0 <= k < 1:
        return img
    return Image.blend(img, Image.new("RGB", (W, H), (255, 255, 255)), fuerza * (1 - k) ** 2)


def camara(img, z, fx, fy, dx=0.0, dy=0.0):
    if abs(z - 1) < 1e-3 and not dx and not dy:
        return img
    z = max(z, 1.0 + (0.03 if (dx or dy) else 0))
    w, h = W / z, H / z
    l = min(max(fx - w / 2 + dx, 0), W - w)
    t_ = min(max(fy - h / 2 + dy, 0), H - h)
    return img.resize((W, H), Image.BILINEAR, box=(l, t_, l + w, t_ + h))


def temblor(s):
    for t0 in (EV["slam1"], EV["slam2"]):
        u = s - t0 - .3
        if 0 <= u < .5:
            a = 9 * math.exp(-u * 9)
            return a * math.sin(u * 95), a * math.cos(u * 77)
    return 0.0, 0.0


def interp(K, s):
    if s <= K[0][0]:
        return K[0][1:]
    for a, b in zip(K, K[1:]):
        if s <= b[0]:
            k = cubica((s - a[0]) / (b[0] - a[0])) if b[0] > a[0] else 1
            return tuple(lerp(x, y, k) for x, y in zip(a[1:], b[1:]))
    return K[-1][1:]


E = EV
CAM = [(E["escena"], 1.5, 640, 330), (E["escena"] + 1.2, 1.0, 640, 360), (E["abre"], 1.0, 640, 360),
       (E["clic1"] - .05, 1.22, NAV_ICONO[0], 560), (E["ventana"] + .55, 1.0, 640, 360),
       (E["escribe"] - .35, 1.0, 640, 360), (E["escribe"] + .25, 1.38, 600, 250), (E["escrito"] + .1, 1.38, 640, 250),
       (E["resultados"] + .55, 1.12, 640, 390), (E["pregunta"], 1.12, 640, 390),
       (E["pregunta"] + .55, 1.6, *CAJA2_C), (E["clic3"], 1.6, *CAJA2_C), (E["receta"] + .7, 1.0, 640, 360),
       (E["cifras"], 1.06, 640, 360)]
CURSOR = [(E["escena"], 760, 420), (E["abre"], 760, 420), (E["clic1"], *NAV_ICONO), (E["escribe"] - .5, *NAV_ICONO),
          (E["escribe"] - .05, *BUSCADOR), (E["pregunta"], *BUSCADOR), (E["pregunta"] + .55, *CAJA2_C),
          (DUR, *CAJA2_C)]


def estado_isla(s):
    """(inicio, modo, texto, oído, vivo, halo, pregunta, botones)"""
    def oido(c):
        return " ".join(tk for tk, a, _ in c["tok"] if a <= s)
    pasos = [
        (E["escena"], "pildora", t("escuchando"), "", 0, None, 0, 0),
        (u1["ini"] - .1, "abierta", t("escuchando") + "…", oido(u1), 1, None, 0, 0),
        (u1["fin"] + .2, "abierta", t("a1"), "", 0, C["azul"], 0, 1),
        (E["hecho1"], "pildora", t("r1"), "", 0, None, 0, 0),
        (u2["ini"] - .1, "abierta", t("escuchando") + "…", oido(u2), 1, None, 0, 0),
        (u2["fin"] + .2, "abierta", t("a2"), "", 0, C["azul"], 0, 1),
        (E["hecho2"], "pildora", t("r2"), "", 0, None, 0, 0),
        (u3["ini"] - .1, "abierta", t("escuchando") + "…", oido(u3), 1, None, 0, 0),
        (E["pregunta"], "abierta", t("p3"), "", 0, None, 1, 0),
        (u4["ini"] - .05, "abierta", t("p3"), oido(u4), 0, None, 1, 0),
        (E["receta"], "pildora", t("r4"), "", 0, None, 0, 0),
    ]
    actual = pasos[0]
    for p in pasos:
        if s >= p[0]:
            actual = p
    return actual


def demo(s, pulso):
    img = FONDO.copy()
    ventana(img, s)
    recuadro(img, s)
    cx, cy = interp(CURSOR, s)
    clic = 0.0
    for tc in (E["clic1"], E["escribe"] - .05, E["clic3"]):
        if tc <= s < tc + .45:
            clic = (s - tc) / .45
    cursor(img, int(cx), int(cy), clic)
    z, fx, fy = interp(CAM, s)
    for tc in (E["clic1"], E["clic3"]):  # golpe de zoom en cada clic
        if 0 <= s - tc < .35:
            z *= 1 + .035 * math.sin(math.pi * (s - tc) / .35)
    img = camara(img, z * (1 + .012 * pulso), fx, fy)
    ini, *est = estado_isla(s)
    isla(img, s, *est, esc=.86 + .14 * salto((s - ini) / .32))
    for c in (u1, u2, n3, u3, n4, u4):
        subtitulo(img, c, s)
    img = destello(img, s, E["escena"], .3, .7)
    img = destello(img, s, E["receta"], .25, .35)
    return img


def intro(s, pulso, envn):
    img = fondo_oscuro(s, pulso)
    if s < n2["ini"] - .2:
        fr = frases(n1["tok"])
        act = -1
        for i, f in enumerate(fr):
            if s >= f[0][1] - .12:
                act = i
        if act >= 0:
            for j in range(act):  # las anteriores suben y se apagan
                k = tramo(s, fr[act][0][1] - .12, fr[act][0][1] + .2)
                y = 360 - 70 * (act - j - 1) - 70 * k - 40
                linea(img, fr[j], 1e9, y, "k_s", color=C["gris"], alfa=.85 - .3 * (act - j - 1))
            linea(img, fr[act], s, 360 + 18 * (1 - tramo(s, fr[act][0][1] - .1, fr[act][0][1] + .2)) * 0, "k_l")
            if act == len(fr) - 1:  # forma de onda de la voz bajo «Solo tu voz»
                d = ImageDraw.Draw(img, "RGBA")
                a = tramo(s, fr[act][0][1], fr[act][0][1] + .3)
                for i in range(48):
                    idx = int((s - i * .012) * 100)
                    v = envn[idx] if 0 <= idx < len(envn) else 0
                    h = 2 + 46 * v * (1 - abs(i - 23.5) / 30)
                    for x in (640 + 6 + i * 11, 640 - 6 - i * 11):
                        d.line((x, 450 - h, x, 450 + h), fill=hex2(C["verde"], int(200 * a * (1 - i / 52))), width=5)
    else:
        resto = n2["tok"][:-1]
        if s < EV["slam1"] + .25:
            linea(img, resto, s, 360, "k_l", alfa=1 - tramo(s, EV["slam1"] - .05, EV["slam1"] + .2))
        onda_slam(img, s, EV["slam1"], 640, 300)
        logo_slam(img, s, EV["slam1"], 640, 300)
        k = (s - EV["slam1"] - .18) / .35
        if k > 0:
            pegar(img, sprite("Grabless", "titulo", C["texto"]), 640, 480 + 20 * (1 - min(1, k)),
                  .7 + .3 * salto(k), min(1, k * 2))
    dx, dy = temblor(s)
    z = 1.0
    if s > EV["escena"] - .35:  # entra «a través» del logo hacia el escritorio
        z = 1 + 2.2 * cubica((s - EV["escena"] + .35) / .35) ** 2
    img = camara(img, z, 640, 300 if z > 1 else 360, dx, dy)
    img = destello(img, s, EV["slam1"], .2, .6)
    if s > EV["escena"] - .2:
        img = Image.blend(img, Image.new("RGB", (W, H), (255, 255, 255)), tramo(s, EV["escena"] - .2, EV["escena"]) * .8)
    return img


_cache = {}


def cifras(s, pulso, envn):
    if "nitida" not in _cache:
        _cache["nitida"] = demo(EV["cifras"] - .001, 0)
        b = _cache["nitida"].filter(ImageFilter.GaussianBlur(16))
        _cache["borrosa"] = Image.blend(b, OSCURO, .45)
    img = Image.blend(_cache["nitida"], _cache["borrosa"], tramo(s, EV["cifras"], EV["cifras"] + .4))
    img = Image.blend(img, fondo_oscuro(s, pulso), .25 * tramo(s, EV["cifras"], EV["cifras"] + .4))
    fr = frases(n5["tok"])
    linea(img, fr[0], s, 170, "k_m")
    tarjetas = [(cuando(n5, "segundo", "second"), 330, "< 1 s", t("c1")),
                (cuando(n5, "tokens"), 950, None, t("c2"))]
    for t0, cx, grande, etq in tarjetas:
        k = (s - t0 + .1) / .4
        if k <= 0:
            continue
        e = salto(k)
        capa = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(capa)
        x1, y1, x2, y2 = cx - 230, 270, cx + 230, 540
        d.rounded_rectangle((x1, y1, x2, y2), radius=28, fill=(20, 24, 31, 235), outline=hex2(C["verde"], 160), width=3)
        if grande is None:  # contador de tokens que cae a cero
            u = min(1.0, max(0.0, (s - t0) / .7))
            grande = f"{int(round(2400 * (1 - u) ** 2)):,}".replace(",", "." if not EN else ",") + (" tokens" if u < 1 else "")
            if u >= 1:
                grande = "0 tokens"
        d.text((cx, 380), grande, font=F["k_xl"] if len(grande) < 8 else F["k_l"], fill=hex2(C["texto"]), anchor="mm")
        d.text((cx, 485), etq, font=F["etq"], fill=hex2(C["gris"]), anchor="mm")
        pegar_capa(img, capa, (x1 - 10, y1 - 10, x2 + 10, y2 + 10), .7 + .3 * e, min(1, k * 2.5))
    if len(fr) > 1:
        linea(img, fr[1], s, 610, "k_s", color=C["gris"])
    img = destello(img, s, cuando(n5, "tokens") - .05, .2, .25)
    return img


def escudo(img, cx, cy, esc, alfa):
    capa = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(capa)
    p = [(0, -110), (90, -75), (85, 20), (0, 115), (-85, 20), (-90, -75)]
    d.polygon([(cx + x, cy + y) for x, y in p], fill=hex2("#12301d"), outline=hex2(C["verde"]))
    d.line([(cx + x, cy + y) for x, y in p + p[:1]], fill=hex2(C["verde"]), width=6, joint="curve")
    d.line([(cx - 38, cy + 2), (cx - 8, cy + 32), (cx + 44, cy - 30)], fill=hex2(C["verde"]), width=14, joint="curve")
    pegar_capa(img, capa, (cx - 130, cy - 130, cx + 130, cy + 130), esc, alfa)


def privado(s, pulso):
    img = fondo_oscuro(s, pulso)
    k = (s - EV["privado"]) / .45
    escudo(img, 640, 250, (.5 + .5 * salto(k)) * (1 + .03 * pulso), min(1, k * 2.5))
    onda_slam(img, s, EV["privado"] + .05, 640, 250, C["verde"])
    linea(img, n6["tok"], s, 455, "k_l")
    kc = (s - n6["fin"] + .3) / .35
    if kc > 0:
        txt = t("chip")
        w = F["etq"].getlength(txt) + 48
        capa = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(capa)
        d.rounded_rectangle((640 - w / 2, 540, 640 + w / 2, 590), radius=25, fill=(20, 40, 28, 255), outline=hex2(C["verde"], 140))
        d.text((640, 565), txt, font=F["etq"], fill=hex2(C["texto"]), anchor="mm")
        pegar_capa(img, capa, (int(640 - w / 2 - 6), 534, int(640 + w / 2 + 6), 596), .8 + .2 * salto(kc), min(1, kc * 2))
    return destello(img, s, EV["privado"], .25, .4)


def final(s, pulso):
    img = fondo_oscuro(s, pulso)
    onda_slam(img, s, EV["slam2"], 640, 215)
    onda_slam(img, s, EV["slam2"] + .12, 640, 215, C["verde"])
    logo_slam(img, s, EV["slam2"], 640, 215)
    k = (s - EV["slam2"] - .12) / .35
    if k > 0:
        pegar(img, sprite("Grabless", "titulo", C["texto"]), 640, 395, .7 + .3 * salto(k), min(1, k * 2))
    fr = frases(n7["tok"])
    linea(img, [x for f in fr[1:] for x in f], s, 478, "k_m", color=C["gris"])
    ku = (s - n7["fin"] - .1) / .4
    if ku > 0:
        txt = t("url")
        w = F["url"].getlength(txt) + 56
        capa = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(capa)
        d.rounded_rectangle((640 - w / 2, 540, 640 + w / 2, 592), radius=26, fill=hex2(C["azul"], 40), outline=hex2(C["azul"]), width=2)
        d.text((640, 566), txt, font=F["url"], fill=hex2(C["texto"]), anchor="mm")
        pegar_capa(img, capa, (int(640 - w / 2 - 6), 534, int(640 + w / 2 + 6), 598), .8 + .2 * salto(ku), min(1, ku * 2))
        d = ImageDraw.Draw(img)
        a = min(1, ku)
        col = tuple(int(lerp(13, v, a)) for v in hex2(C["gris"])[:3])
        d.text((640, 628), t("pie"), font=F["chico"], fill=col, anchor="mm")
        if ARG.credito:
            d.text((20, H - 20), t("musica") + ARG.credito, font=F["chico"], fill=col, anchor="ld")
    dx, dy = temblor(s)
    img = camara(img, 1.0, 640, 360, dx, dy)
    img = destello(img, s, EV["slam2"], .22, .6)
    return destello(img, s, EV["final"], .25, .3)


def cuadro(s, pulso, envn):
    p = pulso[min(len(pulso) - 1, int(s * FPS))]
    if s < EV["escena"]:
        img = intro(s, p, envn)
    elif s < EV["cifras"]:
        img = demo(s, p)
    elif s < EV["privado"]:
        img = cifras(s, p, envn)
    elif s < EV["final"]:
        img = privado(s, p)
    else:
        img = final(s, p)
    d = ImageDraw.Draw(img)
    d.rectangle((0, H - 4, int(W * s / DUR), H), fill=hex2(C["verde"])[:3])  # barra de progreso
    if s < EV["final"]:
        d.text((W - 20, H - 14), t("nota"), font=F["chico"], fill=(120, 128, 140), anchor="rd")
    return img


def main():
    print(f"{IDI}: {DUR:.1f}s, escena {EV['escena']:.1f}, cifras {EV['cifras']:.1f}, final {EV['final']:.1f}")
    wav, pulso, envn = mezcla()
    if ARG.muestras:
        n = ARG.muestras
        cols = 4
        filas = math.ceil(n / cols)
        hoja = Image.new("RGB", (cols * 320, filas * 200), (0, 0, 0))
        dd = ImageDraw.Draw(hoja)
        for i in range(n):
            s = DUR * (i + .5) / n
            im = cuadro(s, pulso, envn).resize((320, 180))
            hoja.paste(im, ((i % cols) * 320, (i // cols) * 200))
            dd.text(((i % cols) * 320 + 4, (i // cols) * 200 + 182), f"{s:.1f}s", fill=(255, 255, 255))
        ruta = os.path.splitext(SALIDA)[0] + "_hoja.png"
        hoja.save(ruta)
        print(ruta)
        return
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
           "-r", str(FPS), "-i", "-", "-i", wav, "-map", "0:v", "-map", "1:a",
           "-c:v", "libx264", "-preset", "medium", "-crf", "21", "-pix_fmt", "yuv420p",
           "-af", "loudnorm=I=-15:TP=-1.5:LRA=11", "-ar", str(SR), "-c:a", "aac", "-b:a", "160k",
           "-t", f"{DUR:.3f}", "-movflags", "+faststart", SALIDA]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for i in range(N):
        p.stdin.write(cuadro(i / FPS, pulso, envn).tobytes())
    p.stdin.close()
    p.wait()
    os.remove(wav)
    print(SALIDA, f"{os.path.getsize(SALIDA) / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
