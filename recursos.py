"""Cuánto consume el asistente: RAM, CPU, memoria de la GPU, disco y tokens de Claude.

Uso:  python recursos.py            (con el asistente abierto)
      python recursos.py <carpeta de logs>   (tokens de una sesión concreta)
"""
from __future__ import annotations

import glob
import json
import os
import subprocess
import sys
import time

import psutil

AQUI = os.path.dirname(os.path.abspath(__file__))
MB = 1024 * 1024


def _arbol():
    """El proceso del asistente (main.py) y todos sus hijos (Claude Code, node…)."""
    for p in psutil.process_iter(["name", "cmdline"]):
        try:
            cmd = " ".join(p.info["cmdline"] or [])
            if "python" in (p.info["name"] or "").lower() and "main.py" in cmd and "asistente" in cmd.lower() \
                    or (p.info["name"] or "").lower().startswith("python") and cmd.rstrip().endswith("main.py"):
                return p, p.children(recursive=True)
        except (psutil.Error, TypeError):
            pass
    return None, []


def _gpu_mb(pids: set[int]) -> float:
    """Memoria dedicada de la GPU usada por esos procesos (contador de Windows)."""
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-Command",
                            "(Get-Counter '\\GPU Process Memory(*)\\Dedicated Usage','\\GPU Process Memory(*)\\Shared Usage')"
                            ".CounterSamples | % { $_.InstanceName + '|' + $_.Path + '|' + $_.CookedValue }"],
                           capture_output=True, text=True, timeout=20, creationflags=0x08000000)
        total = 0.0
        for linea in r.stdout.splitlines():
            inst, _, val = linea.rpartition("|")
            inst = inst.split("|")[0]
            if inst.startswith("pid_") and int(inst.split("_")[1]) in pids:
                total += float(val)
        return total / MB
    except Exception:
        return -1


def _carpeta_mb(ruta: str) -> float:
    t = 0
    for raiz, _, archivos in os.walk(ruta):
        for a in archivos:
            try:
                t += os.path.getsize(os.path.join(raiz, a))
            except OSError:
                pass
    return t / MB


def _tokens(carpeta: str | None):
    if not carpeta:
        logs = sorted(glob.glob(os.path.join(AQUI, "logs", "*", "eventos.jsonl")))
        if not logs:
            return
        carpeta = os.path.dirname(logs[-1])
    n = ent = cache_r = cache_w = sal = 0
    costo = 0.0
    por_modelo: dict[str, int] = {}
    for linea in open(os.path.join(carpeta, "eventos.jsonl"), encoding="utf-8"):
        e = json.loads(linea)
        c = e.get("claude") or {}
        u = c.get("uso") or {}
        if not u:
            continue
        n += 1
        ent += u.get("input_tokens", 0)
        cache_r += u.get("cache_read_input_tokens", 0)
        cache_w += u.get("cache_creation_input_tokens", 0)
        sal += u.get("output_tokens", 0)
        costo += c.get("costo_usd") or 0
        por_modelo[c.get("modelo") or "haiku"] = por_modelo.get(c.get("modelo") or "haiku", 0) + 1
    if not n:
        print("\nTokens: sin órdenes a Claude en", os.path.basename(carpeta))
        return
    print(f"\nTokens de Claude · sesión {os.path.basename(carpeta)} · {n} órdenes ({por_modelo})")
    print(f"  entrada nueva   {ent:>9,}   ({ent // n:,}/orden)")
    print(f"  leída de caché  {cache_r:>9,}   ({cache_r // n:,}/orden)  ← barata, ~10 % del precio")
    print(f"  escrita a caché {cache_w:>9,}   ({cache_w // n:,}/orden)")
    print(f"  salida          {sal:>9,}   ({sal // n:,}/orden)")
    if costo:
        print(f"  equivalente API ≈ US$ {costo:.3f}  (con tu suscripción no se cobra aparte: cuenta para tus límites de uso)")


def main():
    raiz, hijos = _arbol()
    if raiz is None:
        print("El asistente no está abierto: solo muestro disco y tokens.")
    else:
        procs = [raiz] + hijos
        for p in procs:
            try:
                p.cpu_percent(None)
            except psutil.Error:
                pass
        time.sleep(3)
        print(f"{'proceso':<28}{'RAM MB':>9}{'CPU %':>8}")
        tot_ram = tot_cpu = 0.0
        for p in procs:
            try:
                ram = p.memory_info().rss / MB
                cpu = p.cpu_percent(None) / psutil.cpu_count()
                nombre = p.name() + (" (asistente)" if p is raiz else "")
                print(f"{nombre:<28}{ram:>9.0f}{cpu:>8.1f}")
                tot_ram += ram
                tot_cpu += cpu
            except psutil.Error:
                pass
        print(f"{'TOTAL':<28}{tot_ram:>9.0f}{tot_cpu:>8.1f}   (CPU % del equipo completo, promedio de 3 s)")
        gpu = _gpu_mb({p.pid for p in procs})
        if gpu >= 0:
            print(f"GPU Intel Arc (modelos de voz): {gpu:,.0f} MB de memoria")
        print(f"RAM del equipo: {psutil.virtual_memory().used / MB / 1024:.1f} de "
              f"{psutil.virtual_memory().total / MB / 1024:.1f} GB en uso")
    print(f"\nDisco: modelos {_carpeta_mb(os.path.join(AQUI, 'modelos')) / 1024:.2f} GB · "
          f"logs {_carpeta_mb(os.path.join(AQUI, 'logs')):.0f} MB · "
          f"entorno Python {_carpeta_mb(os.path.join(AQUI, '..', '.venv')) / 1024:.2f} GB")
    _tokens(sys.argv[1] if len(sys.argv) > 1 else None)


if __name__ == "__main__":
    main()
