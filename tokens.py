"""Contabilidad de tokens con cifras reales (las que devuelve Claude Code en cada respuesta).

Cada llamada a Claude (orden o ficha) se apunta en conocimiento/tokens.jsonl con:
  entrada nueva, caché leída, caché escrita, salida, modelo y costo equivalente en US$.
Con la suscripción Pro no se cobra por token: el costo equivalente es la forma más fiel de ver
cuánto pesa cada orden en tus límites de uso (los límites se miden por consumo, no por número de órdenes).
Si Claude Code avisa del estado del límite (ventana de 5 h / 7 días), también se guarda.

Uso:  python tokens.py            -> informe de hoy y de todo el historial
      python tokens.py 7          -> últimos 7 días
"""
from __future__ import annotations

import json
import os
import sys
import threading
import time

AQUI = os.path.dirname(os.path.abspath(__file__))
ARCHIVO = os.path.join(AQUI, "conocimiento", "tokens.jsonl")
os.makedirs(os.path.dirname(ARCHIVO), exist_ok=True)

_cerrojo = threading.Lock()
_sesion = {"llamadas": 0, "ordenes": 0, "nuevos": 0, "cache_leida": 0, "cache_escrita": 0, "salida": 0,
           "usd": 0.0, "fichas": 0, "inicio": time.time()}
limite: dict = {}          # último estado del límite de la suscripción que avisó Claude Code


def _n(u: dict, k: str) -> int:
    try:
        return int(u.get(k) or 0)
    except Exception:
        return 0


def registrar(uso: dict | None, costo_usd: float | None, modelo: str = "", origen: str = "orden",
              texto: str = "") -> dict:
    """Apunta una llamada. `costo_usd` es el de ESA llamada (no el acumulado)."""
    u = uso or {}
    fila = {"t": time.strftime("%Y-%m-%d %H:%M:%S"), "origen": origen, "modelo": modelo,
            "nuevos": _n(u, "input_tokens"), "cache_leida": _n(u, "cache_read_input_tokens"),
            "cache_escrita": _n(u, "cache_creation_input_tokens"), "salida": _n(u, "output_tokens"),
            "usd": round(float(costo_usd or 0), 6), "orden": texto[:60]}
    with _cerrojo:
        s = _sesion
        s["llamadas"] += 1
        s["ordenes" if origen == "orden" else "fichas"] += 1
        for k in ("nuevos", "cache_leida", "cache_escrita", "salida"):
            s[k] += fila[k]
        s["usd"] += fila["usd"]
        with open(ARCHIVO, "a", encoding="utf-8") as f:
            f.write(json.dumps(fila, ensure_ascii=False) + "\n")
    return fila


def anotar_limite(info) -> None:
    """RateLimitEvent de Claude Code: cuánto de la ventana de 5 h / 7 días va usado."""
    try:
        limite.update({"estado": info.status, "tipo": info.rate_limit_type,
                       "uso": info.utilization, "reinicia": info.resets_at, "t": time.time()})
    except Exception:
        pass


def k(n: float) -> str:
    return f"{n / 1_000_000:.2f} M" if n >= 1_000_000 else f"{n / 1000:.1f} k" if n >= 1000 else str(int(n))


def linea_orden(f: dict) -> str:
    """Una línea para la consola tras cada orden."""
    s = _sesion
    total = f["nuevos"] + f["cache_leida"] + f["cache_escrita"]
    txt = (f"🪙 {k(total)} entrada ({k(f['cache_leida'])} caché) · {f['salida']} salida · "
           f"US${f['usd']:.4f}  │ sesión: {s['ordenes']} órdenes · "
           f"{k(s['nuevos'] + s['cache_leida'] + s['cache_escrita'] + s['salida'])} tokens · US${s['usd']:.3f}")
    if limite.get("uso") is not None:
        txt += f" · límite {limite.get('tipo') or ''} {limite['uso'] * 100:.0f}%"
    return txt


def corto() -> str:
    """Resumen de la sesión para la isla."""
    s = _sesion
    tot = s["nuevos"] + s["cache_leida"] + s["cache_escrita"] + s["salida"]
    return f"{s['ordenes']} órdenes · {k(tot)} tokens · ≈US${s['usd']:.2f}"


def sesion() -> dict:
    return dict(_sesion)


# ---------------------------------------------------------------- informe
def _filas(dias: float | None = None):
    if not os.path.exists(ARCHIVO):
        return []
    desde = time.strftime("%Y-%m-%d", time.localtime(time.time() - dias * 86400)) if dias else ""
    res = []
    for l in open(ARCHIVO, encoding="utf-8"):
        try:
            f = json.loads(l)
        except Exception:
            continue
        if f["t"][:10] >= desde:
            res.append(f)
    return res


def informe(dias: float | None = None) -> str:
    filas = _filas(dias)
    if not filas:
        return "Aún no hay llamadas registradas."
    por_dia: dict = {}
    for f in filas:
        d = por_dia.setdefault(f["t"][:10], {"n": 0, "fichas": 0, "nuevos": 0, "cl": 0, "ce": 0, "sal": 0, "usd": 0.0,
                                             "modelos": {}})
        d["n" if f["origen"] == "orden" else "fichas"] += 1
        d["nuevos"] += f["nuevos"]; d["cl"] += f["cache_leida"]; d["ce"] += f["cache_escrita"]
        d["sal"] += f["salida"]; d["usd"] += f["usd"]
        d["modelos"][f["modelo"]] = d["modelos"].get(f["modelo"], 0) + 1
    out = ["Día         órdenes otras    nuevos  caché leída  caché escrita  salida   ≈US$   por orden"]
    for dia, d in sorted(por_dia.items()):
        n = max(d["n"], 1)
        out.append(f"{dia}  {d['n']:7d} {d['fichas']:6d} {k(d['nuevos']):>8} {k(d['cl']):>12} {k(d['ce']):>14}"
                   f" {k(d['sal']):>7} {d['usd']:7.3f}   {k((d['nuevos'] + d['cl'] + d['ce']) / n)} · US${d['usd'] / n:.4f}")
    caras = sorted((f for f in filas if f["origen"] == "orden"), key=lambda f: -f["usd"])[:5]
    if caras:
        out.append("\nÓrdenes más caras:")
        for f in caras:
            out.append(f"  US${f['usd']:.4f}  {k(f['nuevos'] + f['cache_leida'] + f['cache_escrita'])} entrada  "
                       f"[{f['modelo']}]  {f['orden']}")
    out.append("\nCon Claude Pro no se cobra por token: US$ es el equivalente de API y sirve para ver cuánto pesa en tus límites.")
    return "\n".join(out)


if __name__ == "__main__":
    print(informe(float(sys.argv[1]) if len(sys.argv) > 1 else None))
