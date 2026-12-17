"""Comprensión de programas y páginas: qué es cada cosa, dónde está y qué hace, ANTES de hacer clic.

Tres capas, todas guardadas en conocimiento/ y reutilizadas entre sesiones:

1. Estructura (local, 0 tokens, cada vez que miras una ventana):
   cada control lleva su ZONA (barra superior, panel izquierdo, centro…), su texto de ayuda,
   su atajo y, si es un enlace, a DÓNDE lleva. El mapa que recibe Claude va ordenado por zonas.

2. Memoria de efectos (local, 0 tokens, aprende sola):
   tras cada clic se anota qué pasó (abrió tal página, cambió el título, abrió una ventana…).
   La próxima vez, el mapa dice "→ abre «Pull requests»" junto al botón, y buscar() también
   encuentra un control por lo que HACE, no solo por su nombre.

3. Ficha de la página/programa (una sola vez por tipo de página, en segundo plano):
   Claude, como experto, escribe una ficha corta: para qué sirve la página, qué hay en cada zona,
   tareas frecuentes y cómo se hacen con SUS controles, y atajos. Se guarda en
   conocimiento/fichas/ (puedes editarla a mano) y acompaña cada orden en esa página.
"""
from __future__ import annotations

import asyncio
import json
import os
import re
import threading
import time
import urllib.parse

import config

AQUI = os.path.dirname(os.path.abspath(__file__))
DIR = os.path.join(AQUI, "conocimiento")
FICHAS = os.path.join(DIR, "fichas")
EFECTOS = os.path.join(DIR, "efectos.json")
os.makedirs(FICHAS, exist_ok=True)

_cerrojo = threading.Lock()
_efectos: dict | None = None
_generando: set[str] = set()
_visto_desde: dict[str, float] = {}

ORDEN_ZONAS = ["menú abierto", "navegador", "barra superior", "panel izquierdo", "centro", "panel derecho", "abajo", "fuera de vista"]


# ---------------------------------------------------------------- 1. estructura
def zona(rect, area) -> str:
    """Zona de un control dentro del área útil (la página, o la ventana si no es navegador)."""
    if rect is None or area is None:
        return "centro"
    l, t, r, b = rect
    al, at, ar, ab = area
    if r <= l or b <= t:
        return "fuera de vista"
    cx0, cy0 = (l + r) / 2, (t + b) / 2
    if not (al <= cx0 <= ar and at <= cy0 <= ab):
        return "navegador"               # fuera del contenido: pestañas, direcciones, paneles y barra de estado
    ancho, alto = max(ar - al, 1), max(ab - at, 1)
    cx, cy = ((l + r) / 2 - al) / ancho, ((t + b) / 2 - at) / alto
    if cy < 0.11:
        return "barra superior"
    if cy > 0.92:
        return "abajo"
    if cx < 0.22:
        return "panel izquierdo"
    if cx > 0.78:
        return "panel derecho"
    return "centro"


def clave_pagina(url: str, exe: str) -> str:
    """Tipo de página, sin datos concretos: github.com/*/*/tree, mail.google.com/mail/u/*#inbox, excel."""
    if not url or url.startswith(("chrome-extension:", "about:", "vivaldi:", "chrome:", "edge:")):
        return exe.removesuffix(".exe") or "desconocido"
    u = urllib.parse.urlparse(url)
    host = u.netloc.removeprefix("www.")
    partes = []
    for seg in [s for s in u.path.split("/") if s][:3]:
        partes.append(seg if re.fullmatch(r"[a-z]{2,14}", seg) else "*")
    clave = host + ("/" + "/".join(partes) if partes else "")
    frag = re.match(r"[a-z]{3,14}", u.fragment or "")
    if frag:
        clave += "#" + frag.group(0)
    return clave


def destino_corto(url_destino: str, url_actual: str) -> str:
    if not url_destino or url_destino.startswith("javascript"):
        return ""
    d, a = urllib.parse.urlparse(url_destino), urllib.parse.urlparse(url_actual or "")
    if d.netloc and d.netloc != a.netloc:
        return (d.netloc.removeprefix("www.") + d.path)[:50]
    return (d.path + (("#" + d.fragment) if d.fragment else ""))[:50] or "/"


# ---------------------------------------------------------------- 2. memoria de efectos
def _cargar_efectos() -> dict:
    global _efectos
    if _efectos is None:
        try:
            with open(EFECTOS, encoding="utf-8") as f:
                _efectos = json.load(f)
        except Exception:
            _efectos = {}
    return _efectos


def _guardar_efectos():
    tmp = EFECTOS + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(_efectos, f, ensure_ascii=False, indent=0)
    os.replace(tmp, EFECTOS)


def _llave_control(tipo: str, nombre: str) -> str:
    return f"{tipo}:{nombre[:60]}"


def efecto(app: str, pagina: str, tipo: str, nombre: str) -> str:
    """Lo que hizo este control la última vez (en esta página, o en cualquier página del programa)."""
    e = _cargar_efectos()
    k = _llave_control(tipo, nombre)
    for ambito in (pagina, app):
        d = (e.get(ambito) or {}).get(k)
        if d:
            return d["efecto"]
    return ""


def aprender_efecto(app: str, pagina: str, tipo: str, nombre: str, antes: dict, despues: dict):
    """Compara la pantalla antes/después de un clic y lo anota."""
    if not nombre:
        return
    if despues.get("ventana_nueva"):
        ef = f"abre ventana «{despues['titulo'][:40]}»"
    elif despues.get("url") and despues["url"] != antes.get("url"):
        ef = f"lleva a «{_titulo_limpio(despues['titulo'])[:40]}» ({destino_corto(despues['url'], antes.get('url', ''))})"
    elif despues.get("titulo") and despues["titulo"] != antes.get("titulo"):
        ef = f"cambia a «{_titulo_limpio(despues['titulo'])[:45]}»"
    elif despues.get("controles", 0) - antes.get("controles", 0) >= 4:
        ef = "abre un menú o panel"
    else:
        return                      # sin efecto visible: no se aprende nada (no ensucia la memoria)
    with _cerrojo:
        e = _cargar_efectos()
        for ambito in {pagina, app}:
            d = e.setdefault(ambito, {})
            k = _llave_control(tipo, nombre)
            prev = d.get(k, {})
            d[k] = {"efecto": ef, "veces": prev.get("veces", 0) + 1, "ultima": time.strftime("%Y-%m-%d")}
            if len(d) > 600:        # tope: se olvidan los menos usados
                for kk in sorted(d, key=lambda x: d[x].get("veces", 0))[:100]:
                    d.pop(kk, None)
        _guardar_efectos()


def buscar_por_efecto(app: str, pagina: str, consulta: str, parecido) -> list[tuple[float, str, str]]:
    """Controles cuyo EFECTO conocido se parece a lo pedido ("los PR" -> botón que lleva a Pull requests)."""
    e = _cargar_efectos()
    res = []
    for ambito in (pagina, app):
        for k, d in (e.get(ambito) or {}).items():
            s = parecido(consulta, d["efecto"])
            if s >= 0.75:
                tipo, _, nombre = k.partition(":")
                res.append((s, nombre, d["efecto"]))
    res.sort(key=lambda r: -r[0])
    return res[:4]


def _titulo_limpio(t: str) -> str:
    return re.sub(r"\s+[-–—]\s+(Vivaldi|Google Chrome|Microsoft​? Edge|Brave|Opera|Mozilla Firefox)$", "", t or "")


# ---------------------------------------------------------------- 3. fichas de página / programa
def _ruta_ficha(clave: str) -> str:
    return os.path.join(FICHAS, re.sub(r"[^\w.#-]+", "_", clave)[:90] + ".md")


def ficha(clave: str) -> str:
    try:
        with open(_ruta_ficha(clave), encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return ""


SISTEMA_FICHA = """Eres un usuario experto y profesional de todo tipo de software y sitios web. Escribes una
FICHA corta que otro agente usará para manejar este programa/página por voz como lo haría un experto.
Usa los nombres EXACTOS de los controles que aparecen en la lista (entre comillas). Español, sin relleno,
máximo 170 palabras, exactamente estas secciones:
Propósito: (1 línea: para qué sirve esta página/programa y qué tipo de usuario la usa)
Zonas: (una línea por zona presente: qué hay ahí y para qué)
Tareas frecuentes: (4-8 líneas "tarea en lenguaje del usuario → cómo: controles exactos / ruta de menú")
Atajos: (los atajos de teclado reales más útiles de este programa, si los hay)
Jerga: (2-6 términos que el usuario podría decir y a qué control/sección corresponden)"""


def asegurar_ficha(clave: str, app: str, titulo: str, url: str, resumen: str):
    """Si esta página/programa no tiene ficha, la pide a Claude en segundo plano (una sola vez)."""
    if not config.FICHAS_AUTOMATICAS or not clave or ficha(clave) or clave in _generando:
        return
    # solo páginas en las que el usuario se queda (no las que pasan de largo)
    t0 = _visto_desde.setdefault(clave, time.time())
    if time.time() - t0 < config.FICHA_TRAS_S:
        return
    _generando.add(clave)
    threading.Thread(target=lambda: asyncio.run(_generar(clave, app, titulo, url, resumen)),
                     daemon=True, name="ficha").start()


async def _generar(clave, app, titulo, url, resumen):
    from claude_agent_sdk import AssistantMessage, ClaudeAgentOptions, ResultMessage, TextBlock, query
    import tokens
    texto = ""
    try:
        opciones = ClaudeAgentOptions(model=config.MODELO_FICHAS, system_prompt=SISTEMA_FICHA, tools=[],
                                      setting_sources=[], max_turns=1, strict_mcp_config=True)
        prompt = (f"Programa: {app}\nTipo de página: {clave}\nTítulo: {_titulo_limpio(titulo)}\n"
                  f"Controles visibles por zona:\n{resumen[:3500]}")
        async for m in query(prompt=prompt, options=opciones):
            if isinstance(m, AssistantMessage):
                for b in m.content:
                    if isinstance(b, TextBlock):
                        texto += b.text
            elif isinstance(m, ResultMessage):
                tokens.registrar(m.usage, m.total_cost_usd, config.MODELO_FICHAS, "ficha", clave)
        texto = texto.strip()
        if len(texto) > 40:
            with open(_ruta_ficha(clave), "w", encoding="utf-8") as f:
                f.write(f"<!-- {clave} · generada {time.strftime('%Y-%m-%d %H:%M')} · edítala si quieres -->\n{texto}\n")
            if al_aprender:
                al_aprender(clave)
    except Exception as e:
        print(f"   (no pude crear la ficha de {clave}: {e})")
    finally:
        _generando.discard(clave)


al_aprender = None     # main lo conecta: avisa en el registro cuando se aprende una página nueva


def contexto(clave: str, app_clave: str) -> str:
    """Texto para Claude: ficha de esta página (o del programa en general)."""
    f = ficha(clave) or (ficha(app_clave) if app_clave != clave else "")
    if not f:
        return ""
    f = re.sub(r"<!--.*?-->\s*", "", f, flags=re.S)
    return f"Ficha de esta página (conocimiento previo):\n{f[:1600]}\n"
