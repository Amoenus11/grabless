"""Contexto de "experto": qué programa está en pantalla y TU vocabulario profesional.

- encabezado(): una línea que le dice a Claude en qué programa estás (nombre real del producto,
  ventana y sitio web si es el navegador). Claude ya conoce esos programas; con esto los trata como
  un usuario experto en vez de como alguien que los ve por primera vez.
- Glosario (glosario.json): términos que le enseñas ("cuando digo X me refiero a Y"), generales o de
  un programa. Se manda con cada orden y también ayuda al reconocedor de voz.
- Perfiles (perfiles/<programa>.md): notas tuyas opcionales sobre cómo usas un programa.
Todo es local y pequeño: unas decenas de tokens por orden.
"""
from __future__ import annotations

import json
import os
import subprocess
import threading
import urllib.parse

import acciones as A

AQUI = os.path.dirname(os.path.abspath(__file__))
GLOSARIO = os.path.join(AQUI, "glosario.json")
PERFILES = os.path.join(AQUI, "perfiles")
_descripciones: dict[str, str] = {}
_cerrojo = threading.Lock()


def _descripcion(exe_ruta: str) -> str:
    """Nombre del producto según el propio .exe ("Microsoft Excel", "Adobe Photoshop 2025"…). Se guarda."""
    if exe_ruta in _descripciones:
        return _descripciones[exe_ruta]
    _descripciones[exe_ruta] = ""
    try:
        # La ruta va en una variable de entorno, nunca dentro del comando: un archivo con comillas en
        # el nombre no puede inyectar código de PowerShell.
        r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command",
                            "$v=(Get-Item -LiteralPath $env:ASIS_RUTA).VersionInfo; \"$($v.ProductName)|$($v.FileDescription)\""],
                           capture_output=True, text=True, timeout=4, creationflags=0x08000000,
                           env={**os.environ, "ASIS_RUTA": exe_ruta})
        prod, desc = (r.stdout.strip().split("|") + [""])[:2]
        _descripciones[exe_ruta] = (desc or prod).strip()[:60]
    except Exception:
        pass
    return _descripciones[exe_ruta]


def _ruta_exe(pid: int) -> str:
    import ctypes
    k32 = ctypes.windll.kernel32
    h = k32.OpenProcess(0x1000, False, pid)
    if not h:
        return ""
    try:
        buf = ctypes.create_unicode_buffer(260)
        n = ctypes.c_uint32(260)
        k32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(n))
        return buf.value
    finally:
        k32.CloseHandle(h)


def programa_activo() -> tuple[str, str, str]:
    """(clave del programa, nombre legible, sitio) de la ventana activa."""
    w = A.ventana_activa()
    if w is None:
        return "", "", ""
    ruta = _ruta_exe(w.ProcessId)
    exe = os.path.basename(ruta).lower()
    nombre = _descripcion(ruta) or exe
    sitio = ""
    if exe in A.NAVEGADORES:
        url = A._url_activa()
        if url:
            sitio = urllib.parse.urlparse(url).netloc.removeprefix("www.")
            ruta_url = urllib.parse.urlparse(url).path.strip("/").split("/")
            if ruta_url and ruta_url[0]:
                sitio += "/" + "/".join(ruta_url[:3])
    clave = (sitio.split("/")[0] if sitio else exe.removesuffix(".exe"))
    return clave, nombre, sitio


# ---------------------------------------------------------------- glosario
def _leer() -> dict:
    try:
        with open(GLOSARIO, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def aprender(termino: str, significado: str, programa: str = "") -> str:
    termino, significado = termino.strip(), significado.strip()
    if not termino or not significado:
        return "error: falta término o significado"
    with _cerrojo:
        g = _leer()
        g.setdefault(programa.strip().lower() or "general", {})[termino] = significado
        with open(GLOSARIO, "w", encoding="utf-8") as f:
            json.dump(g, f, ensure_ascii=False, indent=1)
    return f"Aprendido: “{termino}” = {significado}" + (f" (en {programa})" if programa else "")


def terminos_para_voz() -> str:
    """Tus términos, para que el reconocedor de voz los espere."""
    g = _leer()
    return ", ".join(list(dict.fromkeys(t for d in g.values() for t in d))[:25])


def _glosario_de(clave: str) -> str:
    g = _leer()
    partes = []
    for k in ("general", clave):
        for t, s in (g.get(k) or {}).items():
            partes.append(f"“{t}” = {s}")
    return "; ".join(partes[:40])


def _perfil(clave: str) -> str:
    for nombre in (clave, clave.split(".")[0]):
        ruta = os.path.join(PERFILES, f"{nombre}.md")
        if nombre and os.path.exists(ruta):
            with open(ruta, encoding="utf-8") as f:
                return f.read().strip()[:1500]
    return ""


def encabezado() -> str:
    """Bloque corto que va antes del mapa en cada orden a Claude."""
    try:
        clave, nombre, sitio = programa_activo()
    except Exception:
        return ""
    if not nombre:
        return ""
    txt = f"Programa: {nombre}" + (f" · sitio: {sitio}" if sitio else "")
    glos = _glosario_de(clave)
    if glos:
        txt += f"\nGlosario del usuario: {glos}"
    perfil = _perfil(clave)
    if perfil:
        txt += f"\nNotas del usuario sobre este programa:\n{perfil}"
    try:   # ficha aprendida de esta página: propósito, zonas, tareas, atajos
        import ctypes
        import acciones as A
        import comprension as K
        m = A._meta.get(ctypes.windll.user32.GetForegroundWindow(), {})
        if m:
            f = K.contexto(m["pagina"], m["app"] if not m.get("url") else m["pagina"].split("/")[0])
            if f:
                txt += "\n" + f.rstrip()
    except Exception:
        pass
    return txt + "\n"
