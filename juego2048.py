"""Jugador local de 2048: mira el tablero (colores de la pantalla), piensa cada jugada y juega en continuo.

Sin tokens: leer el tablero ~30 ms, decidir ~20-60 ms. Velocidad ajustable mientras juega.
"""
from __future__ import annotations

import random
import time

from PIL import ImageGrab

# Colores medidos en tu pantalla (play2048.co, paleta clásica).
PALETA = {
    0: (189, 172, 151), 2: (238, 228, 218), 4: (235, 216, 182), 8: (242, 177, 119), 16: (246, 148, 97),
    32: (247, 127, 99), 64: (246, 94, 59), 128: (237, 207, 114), 256: (237, 204, 97), 512: (237, 200, 80),
    1024: (237, 197, 63), 2048: (237, 194, 46), 4096: (60, 58, 50),
}
BORDE = (155, 138, 123)


def _cerca(a, b, tol):
    return abs(a[0] - b[0]) <= tol and abs(a[1] - b[1]) <= tol and abs(a[2] - b[2]) <= tol


def encontrar_tablero(img):
    """Caja del tablero buscando su marco (color de borde), sobre una versión reducida de la captura."""
    """El marco del tablero llena filas y columnas enteras de ese color; botones del mismo tono no."""
    pequeña = img.resize((img.width // 4, img.height // 4), 0)   # 0 = vecino más cercano: sin mezclar colores
    px = pequeña.load()
    W, H = pequeña.size
    # El borde superior del tablero es el trazo horizontal continuo más largo del color del marco.
    por_fila = []             # (largo, y, x_inicio, x_fin) de la corrida más larga de cada fila
    for y in range(H):
        corrida, mejor_fila = 0, (0, y, 0, 0)
        for x in range(W):
            if _cerca(px[x, y][:3], BORDE, 12):
                corrida += 1
                if corrida > mejor_fila[0]:
                    mejor_fila = (corrida, y, x - corrida + 1, x)
            else:
                corrida = 0
        por_fila.append(mejor_fila)
    maximo = max(por_fila)
    largo, _, x0, x1 = maximo
    if largo < 40:
        return None
    # Las líneas entre filas de fichas miden lo mismo: el borde de arriba es la PRIMERA casi tan larga
    # (sus esquinas redondeadas la acortan un poco).
    y0 = next(f[1] for f in por_fila if f[0] >= largo * 0.85 and abs(f[2] - x0) <= 3)
    y1 = y0 + (x1 - x0)          # el tablero es cuadrado
    x0, x1, y0, y1 = x0 * 4, x1 * 4 + 3, y0 * 4, y1 * 4 + 3
    if x1 - x0 < 150 or abs((x1 - x0) - (y1 - y0)) > (x1 - x0) * 0.15:
        return None
    return x0, y0, x1, y1


def leer_tablero(caja=None):
    img = ImageGrab.grab()
    caja = caja or encontrar_tablero(img)
    if caja is None:
        return None, None
    x0, y0, x1, y1 = caja
    paso = (x1 - x0) / 4
    t = []
    for f in range(4):
        fila = []
        for c in range(4):
            p = img.getpixel((int(x0 + paso * c + paso * 0.2), int(y0 + paso * f + paso * 0.2)))[:3]
            valor = min(PALETA, key=lambda v: sum((p[i] - PALETA[v][i]) ** 2 for i in range(3)))
            fila.append(valor)
        t.append(fila)
    return t, caja


# ---------------------------------------------------------------- lógica del juego
def _deslizar_fila(fila):
    xs = [v for v in fila if v]
    out, puntos, i = [], 0, 0
    while i < len(xs):
        if i + 1 < len(xs) and xs[i] == xs[i + 1]:
            out.append(xs[i] * 2); puntos += xs[i] * 2; i += 2
        else:
            out.append(xs[i]); i += 1
    return out + [0] * (4 - len(out)), puntos


def mover(t, d):
    """d: 'left','right','up','down'. Devuelve (nuevo tablero, puntos, cambió)."""
    if d in ("left", "right"):
        filas = [r[:] if d == "left" else r[::-1] for r in t]
    else:
        cols = [[t[f][c] for f in range(4)] for c in range(4)]
        filas = [c if d == "up" else c[::-1] for c in cols]
    nuevas, pts = [], 0
    for r in filas:
        n, p = _deslizar_fila(r); nuevas.append(n); pts += p
    if d == "right":
        nuevas = [r[::-1] for r in nuevas]
    if d in ("up", "down"):
        if d == "down":
            nuevas = [c[::-1] for c in nuevas]
        nuevas = [[nuevas[c][f] for c in range(4)] for f in range(4)]
    return nuevas, pts, nuevas != t


def _valor(t):
    """Heurística: casillas vacías, monotonía, suavidad y la ficha mayor en una esquina."""
    vacias = sum(v == 0 for r in t for v in r)
    import math
    lg = [[math.log2(v) if v else 0 for v in r] for r in t]
    mono = 0
    for r in lg:
        mono -= min(sum(max(0, r[i + 1] - r[i]) for i in range(3)), sum(max(0, r[i] - r[i + 1]) for i in range(3)))
    for c in range(4):
        col = [lg[f][c] for f in range(4)]
        mono -= min(sum(max(0, col[i + 1] - col[i]) for i in range(3)), sum(max(0, col[i] - col[i + 1]) for i in range(3)))
    suave = 0
    for f in range(4):
        for c in range(4):
            if lg[f][c]:
                if c < 3 and lg[f][c + 1]:
                    suave -= abs(lg[f][c] - lg[f][c + 1])
                if f < 3 and lg[f + 1][c]:
                    suave -= abs(lg[f][c] - lg[f + 1][c])
    maximo = max(max(r) for r in lg)
    esquina = maximo if maximo in (lg[0][0], lg[0][3], lg[3][0], lg[3][3]) else 0
    return 2.7 * vacias + 1.0 * mono + 0.1 * suave + 1.0 * esquina + 0.05 * sum(map(sum, lg))


DIRS = ("left", "up", "right", "down")


def decidir(t):
    """Expectimax de 2 niveles: mi jugada → ficha al azar (muestreo) → mi mejor jugada siguiente."""
    mejor, mejor_v = None, -1e9
    for d in DIRS:
        n, pts, ok = mover(t, d)
        if not ok:
            continue
        vacias = [(f, c) for f in range(4) for c in range(4) if n[f][c] == 0]
        muestra = vacias if len(vacias) <= 6 else random.sample(vacias, 6)
        esperado = 0.0
        for (f, c) in muestra:
            for ficha, prob in ((2, 0.9), (4, 0.1)):
                m = [r[:] for r in n]; m[f][c] = ficha
                sig = max((_valor(mover(m, d2)[0]) for d2 in DIRS if mover(m, d2)[2]), default=-50)
                esperado += prob * sig
        esperado = esperado / max(1, len(muestra)) + pts * 0.002
        if esperado > mejor_v:
            mejor, mejor_v = d, esperado
    return mejor


FLECHAS = {"left": "←", "right": "→", "up": "↑", "down": "↓"}
NOMBRES = {"left": "izquierda", "right": "derecha", "up": "arriba", "down": "abajo"}


class Jugador:
    """Juega en continuo hasta que lo detengas. Velocidad ajustable en caliente."""

    def __init__(self, enviar_tecla, avisar):
        self.enviar_tecla = enviar_tecla      # función(dir) que manda la flecha
        self.avisar = avisar                  # función(texto) para el indicador
        self.pausa_s = 0.55                   # ritmo inicial: se alcanza a ver cada jugada
        self.activo = False
        self.jugadas = 0

    def acelerar(self):
        self.pausa_s = max(0.05, self.pausa_s * 0.6)
        return f"Más rápido ({1 / self.pausa_s:.1f} jugadas/s)"

    def frenar(self):
        self.pausa_s = min(2.0, self.pausa_s * 1.6)
        return f"Más lento ({1 / self.pausa_s:.1f} jugadas/s)"

    def detener(self):
        self.activo = False

    def jugar(self, vigente=lambda: True):
        """Bucle bloqueante (correr en un hilo). Devuelve un resumen corto.
        vigente(): False si cambiaste de ventana -> se pausa (nunca manda flechas a otra app)."""
        self.activo = True
        caja = None
        sin_cambio = 0
        while self.activo:
            if not vigente():
                self.activo = False
                return f"Pausé: cambiaste de ventana ({self.jugadas} jugadas)"
            t, caja = leer_tablero(caja)
            if t is None:
                return "No veo el tablero de 2048"
            d = decidir(t)
            if d is None:
                self.activo = False
                return f"Fin del juego: {self.jugadas} jugadas, ficha mayor {max(max(r) for r in t)}"
            self.enviar_tecla(d)
            self.jugadas += 1
            maximo = max(max(r) for r in t)
            self.avisar(f"2048 · {FLECHAS[d]} {NOMBRES[d]} · jugada {self.jugadas} · mayor {maximo}")
            time.sleep(self.pausa_s)
            t2, _ = leer_tablero(caja)
            if t2 == t:
                sin_cambio += 1
                if sin_cambio >= 3:      # las teclas no llegan o el tablero se movió de lugar
                    caja = None
                if sin_cambio >= 6:
                    self.activo = False
                    return "El tablero no responde a las flechas"
            else:
                sin_cambio = 0
        return f"Pausé tras {self.jugadas} jugadas"
