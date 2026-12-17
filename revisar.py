"""Revisa cómo le fue al asistente.

  python revisar.py                    resumen de la última sesión (tabla + estadísticas + problemas)
  python revisar.py --orden 7          detalle de la orden 7 (acciones, resultados, audio, capturas)
  python revisar.py --sesion NOMBRE    otra sesión (nombre de la carpeta en logs/)
  python revisar.py --todas            estadísticas juntando todas las sesiones
  python revisar.py --retranscribir base   vuelve a transcribir los audios con otro modelo y compara
  python revisar.py --json             salida en JSON (para análisis automático)
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import statistics
import sys

RAIZ = os.path.join(os.path.dirname(os.path.abspath(__file__)), "logs")


def cargar(sesion_dir: str):
    ordenes, evaluaciones, inicio = [], {}, None
    with open(os.path.join(sesion_dir, "eventos.jsonl"), encoding="utf-8") as f:
        for linea in f:
            o = json.loads(linea)
            if o["tipo"] == "orden":
                ordenes.append(o)
            elif o["tipo"] == "evaluacion":
                evaluaciones[o["orden"]] = o["veredicto"]
            elif o["tipo"] == "inicio":
                inicio = o
    for o in ordenes:
        o["evaluacion"] = evaluaciones.get(o["id"])
    return inicio, ordenes


def sesiones():
    return sorted(d for d in glob.glob(os.path.join(RAIZ, "*")) if os.path.exists(os.path.join(d, "eventos.jsonl")))


def pct(valores, p):
    if not valores:
        return None
    v = sorted(valores)
    return v[min(len(v) - 1, int(round(p / 100 * (len(v) - 1))))]


def problemas(o) -> list[str]:
    p = []
    if o.get("error"):
        p.append("error: " + o["error"].splitlines()[0][:80])
    if o.get("evaluacion") == "mal":
        p.append("marcada MAL por ti")
    for a in o.get("acciones", []):
        r = a.get("resultado", "")
        if r in ("None", "no encontrado") or "error" in r.lower() or "fuera de rango" in r or "detenida" in r:
            p.append(f"{a['herramienta']} → {r[:60]}")
    t = o.get("tiempos_ms", {})
    if o.get("ruta") == "rapido" and t.get("total_desde_fin_voz", 0) > 1500:
        p.append(f"rápido pero lento ({t['total_desde_fin_voz']} ms)")
    if o.get("ruta", "").endswith("claude") and t.get("primera_accion", 0) > 2500:
        p.append(f"Claude tardó en actuar ({t['primera_accion']} ms)")
    if o.get("claude", {}) and o["claude"].get("turnos") and o["claude"]["turnos"] > 4:
        p.append(f"muchos turnos ({o['claude']['turnos']})")
    if o.get("ruta") in ("claude", "rapido→claude") and not o.get("acciones"):
        p.append("Claude no hizo ninguna acción")
    return p


def estadisticas(ordenes):
    reales = [o for o in ordenes if o.get("ruta") not in ("vacia", "ignorada", "evaluacion")]
    por_ruta = {}
    for o in reales:
        por_ruta[o.get("ruta")] = por_ruta.get(o.get("ruta"), 0) + 1

    def serie(clave, filtro=lambda o: True):
        return [o["tiempos_ms"][clave] for o in reales if clave in o.get("tiempos_ms", {}) and filtro(o)]

    filas = [
        ("voz→texto", serie("stt")),
        ("leer pantalla", serie("mapa")),
        ("total carril rápido", serie("total_desde_fin_voz", lambda o: o.get("ruta") == "rapido")),
        ("Claude: 1.ª acción", serie("primera_accion")),
        ("Claude: acciones listas", serie("acciones_listas")),
        ("Claude: respuesta", serie("total_desde_fin_voz", lambda o: "claude" in (o.get("ruta") or ""))),
    ]
    evals = [o["evaluacion"] for o in ordenes if o.get("evaluacion")]
    return {
        "ordenes": len(reales),
        "frases_vacias_o_ruido": sum(1 for o in ordenes if o.get("ruta") == "vacia"),
        "por_ruta": por_ruta,
        "con_problemas": sum(1 for o in reales if problemas(o)),
        "evaluadas_bien": evals.count("bien"),
        "evaluadas_mal": evals.count("mal"),
        "tiempos_ms": {n: {"n": len(v), "p50": pct(v, 50), "p90": pct(v, 90), "max": max(v) if v else None}
                       for n, v in filas},
    }


def tabla(ordenes):
    print(f"{'#':>3}  {'carril':13} {'oído / escrito':42} {'respuesta':28} {'stt':>5} {'total':>6}  problemas")
    print("-" * 130)
    for o in ordenes:
        t = o.get("tiempos_ms", {})
        ev = {"bien": " ✓", "mal": " ✗"}.get(o.get("evaluacion"), "")
        pr = "; ".join(problemas(o))
        print(f"{o['id']:>3}  {str(o.get('ruta')):13} {o.get('texto', '')[:42]:42} {str(o.get('respuesta', ''))[:28]:28} "
              f"{t.get('stt', ''):>5} {t.get('total_desde_fin_voz', ''):>6}{ev}  {pr[:70]}")


def detalle(sesion_dir, o):
    print(json.dumps({k: v for k, v in o.items() if k not in ("acciones",)}, ensure_ascii=False, indent=2))
    print("\nAcciones:")
    for a in o.get("acciones", []):
        print(f"  - {a['herramienta']} {json.dumps(a['entrada'], ensure_ascii=False)[:200]}\n      → {a['resultado'][:300]} ({a['ms']} ms)")
    for c in o.get("capturas", []):
        print("captura:", os.path.join(sesion_dir, c))
    if o.get("audio"):
        print("audio:", os.path.join(sesion_dir, o["audio"]))


def retranscribir(sesion_dir, ordenes, modelo):
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import wave

    import numpy as np

    import config
    config.WHISPER_MODELO = modelo
    from voz import Transcriptor
    stt = Transcriptor()
    print(f"Comparando lo que se entendió vs. modelo '{modelo}':\n")
    for o in ordenes:
        if not o.get("audio"):
            continue
        with wave.open(os.path.join(sesion_dir, o["audio"])) as w:
            a = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768
        nuevo = stt.transcribir(a)
        marca = "  " if nuevo.strip().lower() == (o.get("texto") or "").strip().lower() else "≠ "
        print(f"{marca}{o['id']:>3}  antes: {o.get('texto', '')!r}\n       {modelo}: {nuevo!r}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sesion")
    ap.add_argument("--orden", type=int)
    ap.add_argument("--todas", action="store_true")
    ap.add_argument("--retranscribir")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    todas = sesiones()
    if not todas:
        print("Aún no hay registros en", RAIZ)
        return
    if args.todas:
        ordenes = []
        for s in todas:
            ordenes += cargar(s)[1]
        sesion_dir = None
    else:
        sesion_dir = os.path.join(RAIZ, args.sesion) if args.sesion else todas[-1]
        _, ordenes = cargar(sesion_dir)

    if args.orden is not None:
        o = next((x for x in ordenes if x["id"] == args.orden), None)
        return detalle(sesion_dir, o) if o else print("No existe esa orden")
    if args.retranscribir:
        return retranscribir(sesion_dir, ordenes, args.retranscribir)

    est = estadisticas(ordenes)
    if args.json:
        print(json.dumps({"sesion": sesion_dir, "estadisticas": est,
                          "ordenes": [{**o, "problemas": problemas(o)} for o in ordenes]}, ensure_ascii=False, indent=1))
        return
    print(f"Sesión: {os.path.basename(sesion_dir) if sesion_dir else 'todas'}\n")
    tabla(ordenes)
    print(f"\nÓrdenes: {est['ordenes']}  ·  por carril: {est['por_ruta']}  ·  ruido/vacías: {est['frases_vacias_o_ruido']}")
    print(f"Con problemas: {est['con_problemas']}  ·  evaluadas por ti: {est['evaluadas_bien']} bien, {est['evaluadas_mal']} mal\n")
    print(f"{'tiempo':26} {'n':>3} {'p50':>7} {'p90':>7} {'máx':>7}")
    for nombre, s in est["tiempos_ms"].items():
        if s["n"]:
            print(f"{nombre:26} {s['n']:>3} {s['p50']:>7} {s['p90']:>7} {s['max']:>7}")


if __name__ == "__main__":
    main()
