"""Acciones directas sobre Windows: teclas, texto, apps, ventanas y clics por nombre.

Todo corre en UN hilo dedicado (EJECUTOR) que tiene UI Automation inicializado,
así las acciones nunca se pisan entre sí.
"""
from __future__ import annotations

import ctypes
import re
import os
import threading
import time
import unicodedata
import urllib.parse
from concurrent.futures import ThreadPoolExecutor

# Coordenadas reales de pantalla (tu pantalla está al 150 %): debe ir antes de cualquier ventana.
try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception:
    ctypes.windll.user32.SetProcessDPIAware()

import uiautomation as auto

import config

user32 = ctypes.windll.user32
auto.SetGlobalSearchTimeout(0.5)

# ---------------------------------------------------------------- hilo único
_init_tls = threading.local()


def _init_hilo():
    _init_tls.uia = auto.UIAutomationInitializerInThread()


EJECUTOR = ThreadPoolExecutor(max_workers=1, thread_name_prefix="acciones", initializer=_init_hilo)


def normalizar(s: str) -> str:
    s = unicodedata.normalize("NFD", s.lower())
    return "".join(c for c in s if unicodedata.category(c) != "Mn").strip()


# ---------------------------------------------------------------- teclado
VK = {
    "ctrl": 0x11, "control": 0x11, "shift": 0x10, "mayus": 0x10, "alt": 0x12, "win": 0x5B, "windows": 0x5B,
    "enter": 0x0D, "intro": 0x0D, "tab": 0x09, "esc": 0x1B, "escape": 0x1B, "space": 0x20, "espacio": 0x20,
    "backspace": 0x08, "borrar": 0x08, "retroceso": 0x08, "delete": 0x2E, "suprimir": 0x2E,
    "up": 0x26, "arriba": 0x26, "down": 0x28, "abajo": 0x28, "left": 0x25, "izquierda": 0x25,
    "right": 0x27, "derecha": 0x27, "home": 0x24, "inicio": 0x24, "end": 0x23, "fin": 0x23,
    "pageup": 0x21, "pagedown": 0x22, "volup": 0xAF, "voldown": 0xAE, "mute": 0xAD,
    "playpause": 0xB3, "next": 0xB0, "prev": 0xB1,
}
VK.update({f"f{i}": 0x6F + i for i in range(1, 13)})
_EXTENDIDAS = {0x26, 0x28, 0x25, 0x27, 0x24, 0x23, 0x21, 0x22, 0x2E, 0x5B, 0xAF, 0xAE, 0xAD, 0xB3, 0xB0, 0xB1}


def _vk(nombre: str) -> int:
    n = normalizar(nombre)
    if n in VK:
        return VK[n]
    if len(n) == 1:
        return user32.VkKeyScanW(ord(n)) & 0xFF
    raise ValueError(f"Tecla desconocida: {nombre}")


def _evento(vk: int, soltar: bool):
    flags = (0x2 if soltar else 0) | (0x1 if vk in _EXTENDIDAS else 0)
    user32.keybd_event(vk, 0, flags, 0)


_DEL_SISTEMA = {0xAF, 0xAE, 0xAD, 0xB3, 0xB0, 0xB1, 0x5B}   # volumen, multimedia y Windows: los atiende Windows


def _ventana_pagina() -> int | None:
    """La ventana interna de la página (Chromium) de la ventana activa: ahí Vivaldi SÍ acepta teclas
    si se le mandan como mensajes directos (comprobado: escribe y Enter funcionan)."""
    import ctypes.wintypes as W
    top = user32.GetForegroundWindow()
    mejores = []

    @ctypes.WINFUNCTYPE(ctypes.c_bool, W.HWND, W.LPARAM)
    def cb(h, _):
        b = ctypes.create_unicode_buffer(64)
        user32.GetClassNameW(h, b, 64)
        if b.value == "Chrome_RenderWidgetHostHWND" and user32.IsWindowVisible(h):
            r = W.RECT()
            user32.GetWindowRect(h, ctypes.byref(r))
            mejores.append(((r.right - r.left) * (r.bottom - r.top), h))
        return True

    user32.EnumChildWindows(top, cb, 0)
    return max(mejores)[1] if mejores else None


_CARACTER = {0x0D: "\r", 0x09: "\t", 0x08: "\b", 0x20: " ", 0x1B: "\x1b"}


def _post_tecla(h: int, vk: int):
    sc = user32.MapVirtualKeyW(vk, 0)
    abajo = 1 | (sc << 16) | ((1 << 24) if vk in _EXTENDIDAS else 0)
    user32.PostMessageW(h, 0x0100, vk, abajo)                   # WM_KEYDOWN
    if vk in _CARACTER:
        user32.PostMessageW(h, 0x0102, ord(_CARACTER[vk]), abajo)   # WM_CHAR (Enter, Tab, espacio…)
    user32.PostMessageW(h, 0x0101, vk, abajo | 0xC0000000)       # WM_KEYUP


def teclas(combo: str, veces: int = 1) -> str:
    """'ctrl+s', 'alt+f4', 'enter', 'ctrl+shift+t'."""
    partes = [p for p in combo.replace(" ", "").split("+") if p]
    vks = [_vk(p) for p in partes]
    if sin_teclado() and not (set(vks) & _DEL_SISTEMA):
        # Vivaldi: teclas sueltas (flechas, Enter, Tab, Esc, letras) como mensajes a la página.
        h = _ventana_pagina()
        if len(vks) == 1 and h:
            for _ in range(max(1, veces)):
                _post_tecla(h, vks[0])
                time.sleep(0.03)
            return f"Tecla {combo}"
        return "No pude: en Vivaldi solo funcionan teclas sueltas; para pestañas usa nav"
    for _ in range(max(1, veces)):
        for v in vks:
            _evento(v, False)
        for v in reversed(vks):
            _evento(v, True)
    return f"Tecla {combo}"


def _campo_contrasena() -> bool:
    try:
        c = auto.GetFocusedControl()
        return bool(c and c.IsPassword)
    except Exception:
        return False


def escribir(texto: str) -> str:
    """Pega el texto (rápido y respeta acentos) y luego restaura tu portapapeles.
    En Vivaldi lo manda carácter por carácter como mensajes a la página."""
    if getattr(config, "PROTEGER_SISTEMA", True) and _campo_contrasena():
        return "Bloqueado por seguridad: es un campo de contraseña; que lo escriba el usuario."
    if sin_teclado():
        h = _ventana_pagina()
        if not h:
            return "No pude escribir aquí: haz clic en un campo primero"
        for ch in texto:
            user32.PostMessageW(h, 0x0102, ord(ch), 1)
        time.sleep(0.05)
        return "Escrito"
    previo = auto.GetClipboardText() or ""
    auto.SetClipboardText(texto)
    teclas("ctrl+v")
    time.sleep(0.12)
    auto.SetClipboardText(previo)
    return "Escrito"


def rueda(pasos: int) -> str:
    user32.mouse_event(0x0800, 0, 0, int(pasos) * 120, 0)
    return "Bajando" if pasos < 0 else "Subiendo"


# ---------------------------------------------------------------- mouse visible
class _PUNTO(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]


def mover_mouse(x: int, y: int, ms: int | None = None):
    """Desliza el puntero hasta (x, y) para que puedas seguir a dónde va."""
    ms = config.MOUSE_MS if ms is None else ms
    if señalador is not None:      # la isla no se abre mientras el asistente mueve el mouse
        señalador.mouse_ocupado_hasta = time.monotonic() + ms / 1000 + 0.8
    p = _PUNTO()
    user32.GetCursorPos(ctypes.byref(p))
    x0, y0 = p.x, p.y
    pasos = max(1, ms // 8)
    for i in range(1, pasos + 1):
        k = i / pasos
        k = 1 - (1 - k) ** 3          # sale rápido y frena al llegar
        user32.SetCursorPos(int(x0 + (x - x0) * k), int(y0 + (y - y0) * k))
        time.sleep(ms / 1000 / pasos)
    user32.SetCursorPos(int(x), int(y))


def _apartar_isla(*puntos):
    """Si la isla del asistente está encima de algún punto, la esconde un momento (si no, se come el clic)."""
    isla = señalador
    if isla is not None and hasattr(isla, "tapa") and any(isla.tapa(int(px), int(py)) for px, py in puntos):
        isla.apartar()
        time.sleep(0.05)


def clic_xy(x: int, y: int, doble: bool = False, derecho: bool = False):
    _apartar_isla((x, y))
    mover_mouse(x, y)
    time.sleep(config.PAUSA_ANTES_CLIC_MS / 1000)
    abajo, arriba = (0x0008, 0x0010) if derecho else (0x0002, 0x0004)
    for _ in range(2 if doble else 1):
        user32.mouse_event(abajo, 0, 0, 0, 0)
        user32.mouse_event(arriba, 0, 0, 0, 0)


# ---------------------------------------------------------------- apps y ventanas
APPS = {
    "bloc de notas": "notepad.exe", "notepad": "notepad.exe", "notas": "notepad.exe",
    "calculadora": "calc.exe", "paint": "mspaint.exe", "explorador": "explorer.exe",
    "explorador de archivos": "explorer.exe", "archivos": "explorer.exe",
    "configuracion": "ms-settings:", "ajustes": "ms-settings:",
    "word": "winword", "excel": "excel", "powerpoint": "powerpnt", "outlook": "outlook",
    "terminal": "wt.exe", "msedge": "msedge", "edge": "msedge", "microsoft edge": "msedge", "administrador de tareas": "taskmgr.exe",
}


def _esperar_ventana_nueva(antes: int, limite: float = 3.0) -> str:
    """Espera a que cambie la ventana en primer plano (la app abrió) en vez de dormir un tiempo fijo."""
    t0 = time.perf_counter()
    while time.perf_counter() - t0 < limite:
        h = user32.GetForegroundWindow()
        if h and h != antes:
            # Las apps modernas (Calculadora, Configuración…) muestran primero un marco vacío de
            # ApplicationFrameHost; esperamos a que el foco de teclado esté dentro de la app real.
            while time.perf_counter() - t0 < limite:
                try:
                    f = auto.GetFocusedControl()
                    if f and f.ProcessId and _nombre_proceso(f.ProcessId) not in ("applicationframehost.exe", "explorer.exe", "searchhost.exe", "startmenuexperiencehost.exe"):
                        break
                except Exception:
                    pass
                time.sleep(0.03)
            time.sleep(0.1)
            return ""
        time.sleep(0.03)
    return " (aún cargando)"


def _nombre_proceso(pid: int) -> str:
    k32 = ctypes.windll.kernel32
    h = k32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        return ""
    try:
        buf = ctypes.create_unicode_buffer(260)
        n = ctypes.c_uint32(260)
        k32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(n))
        return os.path.basename(buf.value).lower()
    finally:
        k32.CloseHandle(h)


# ---- índice de apps instaladas (menú Inicio) y parecido "fonético" de nombres
_APPS_INSTALADAS: dict[str, tuple[str, str]] = {}   # clave fonética -> (nombre visible, AppID)
_indice_listo = threading.Event()


def fonetico(s: str) -> str:
    """Normaliza como suena en español: 'Bíbaldi', 'Avivaldi' y 'Vivaldi' quedan parecidos."""
    import re
    s = normalizar(s)
    s = re.sub(r"[^a-z0-9 ]", " ", s)
    for a, b in (("b", "v"), ("z", "s"), ("ce", "se"), ("ci", "si"), ("ll", "y"), ("qu", "k"), ("c", "k"),
                 ("h", ""), ("w", "u"), ("x", "ks")):
        s = s.replace(a, b)
    s = re.sub(r"(.)\1+", r"\1", s)
    return " ".join(s.split())


def _cargar_indice():
    import json
    import subprocess
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-Command",
                            "[Console]::OutputEncoding=[Text.Encoding]::UTF8; "
                            "Get-StartApps | Select-Object Name, AppID | ConvertTo-Json -Compress"],
                           capture_output=True, timeout=20, creationflags=0x08000000)
        salida = r.stdout
        texto = salida.decode("utf-16") if salida[:2] in (b"\xff\xfe", b"\xfe\xff") else salida.decode("utf-8-sig", "replace")
        for a in json.loads(texto or "[]"):
            n = a.get("Name") or ""
            if n and not any(x in n.lower() for x in ("uninstall", "desinstalar", "readme", "léame", "help", "manual")):
                _APPS_INSTALADAS.setdefault(fonetico(n), (n, a["AppID"]))
    except Exception:
        pass
    _indice_listo.set()


threading.Thread(target=_cargar_indice, daemon=True, name="indice-apps").start()


def buscar_app(nombre: str) -> tuple[str, str] | None:
    """Mejor app instalada para lo que se dijo, o None si nada se parece lo suficiente."""
    import difflib
    _indice_listo.wait(20)
    f = fonetico(nombre)
    f = " ".join(w for w in f.split() if w not in ("la", "el", "app", "aplikasion", "programa", "ke", "se", "yama"))
    if not f:
        return None
    mejor, puntaje = None, 0.0
    for clave, valor in _APPS_INSTALADAS.items():
        p = difflib.SequenceMatcher(None, f, clave).ratio()
        if clave.startswith(f) or f in clave.split():
            p = max(p, 0.9)
        elif f.replace(" ", "") in clave.replace(" ", "") and len(f) >= 4:
            p = max(p, 0.85)
        # la palabra principal de la app aparece dentro de lo dicho ("avivaldi" contiene "vivaldi")
        principal = clave.split()[0] if clave else ""
        if len(principal) >= 5 and principal in f.replace(" ", ""):
            p = max(p, 0.86)
        if p > puntaje:
            mejor, puntaje = valor, p
    return mejor if puntaje >= 0.72 else None


def abrir_app(nombre: str) -> str | None:
    n = normalizar(nombre)
    antes = user32.GetForegroundWindow()
    destino = APPS.get(n)
    if destino:
        try:
            os.startfile(destino)
            return f"Abrí {nombre}" + _esperar_ventana_nueva(antes)
        except OSError:
            pass
    app = buscar_app(nombre)
    if app is None:
        return None          # nada parecido instalado: NO se teclea a ciegas en el menú Inicio
    visible, appid = app
    # Si ya está abierta, solo se trae al frente.
    if enfocar(visible) is not None:
        return f"En {visible}"
    os.startfile("shell:AppsFolder\\" + appid)
    return f"Abrí {visible}" + _esperar_ventana_nueva(antes, 6.0)


# ---------------------------------------------------------------- ventanas por nombre (sin teclado)
def _buscar_ventana(nombre: str | None):
    """Ventana por título, programa o parecido de nombre. None = la activa."""
    if not nombre or normalizar(nombre) in ("", "esto", "esta", "la ventana", "ventana", "la app", "la aplicacion", "actual"):
        w = ventana_activa()
        return w
    objetivo, f = normalizar(nombre), fonetico(nombre)
    if objetivo in ("navegador", "el navegador"):
        objetivo = f = config.NAVEGADOR.replace(".exe", "")
    app = buscar_app(nombre)
    for w in _ventanas():
        try:
            titulo, proc = normalizar(w.Name), _nombre_proceso(w.ProcessId)
        except Exception:
            continue
        if objetivo in titulo or objetivo in proc or f in fonetico(proc) or (app and fonetico(app[0]) in fonetico(w.Name)):
            return w
    return None


def ventana_accion(accion: str, nombre: str | None = None) -> str | None:
    """minimizar | maximizar | restaurar | cerrar | enfocar, sin teclas (funciona en Vivaldi)."""
    w = _buscar_ventana(nombre)
    if w is None:
        return None
    h = w.NativeWindowHandle
    etiqueta = (nombre or w.Name or "ventana")[:30]
    if accion == "minimizar":
        user32.ShowWindow(h, 6)
        return f"Minimicé {etiqueta}"
    if accion == "maximizar":
        user32.ShowWindow(h, 3)
        traer_al_frente(h)
        return f"Maximicé {etiqueta}"
    if accion == "restaurar":
        user32.ShowWindow(h, 9)
        traer_al_frente(h)
        return f"Restauré {etiqueta}"
    if accion == "cerrar":
        user32.PostMessageW(h, 0x0010, 0, 0)   # WM_CLOSE: como pulsar la X
        return f"Cerré {etiqueta}"
    if accion == "enfocar":
        return f"En {etiqueta}" if traer_al_frente(h) else None
    return None


# ---------------------------------------------------------------- navegador
NAVEGADORES = ("vivaldi.exe", "chrome.exe", "msedge.exe", "opera.exe", "brave.exe", "firefox.exe")

SITIOS = {
    "google": "https://www.google.com", "gmail": "https://mail.google.com", "correo": "https://mail.google.com",
    "mi correo": "https://mail.google.com", "el correo": "https://mail.google.com",
    "youtube": "https://www.youtube.com", "drive": "https://drive.google.com", "google drive": "https://drive.google.com",
    "calendario": "https://calendar.google.com", "whatsapp": "https://web.whatsapp.com",
    "facebook": "https://www.facebook.com", "instagram": "https://www.instagram.com", "github": "https://github.com",
    "chatgpt": "https://chatgpt.com", "claude": "https://claude.ai", "netflix": "https://www.netflix.com",
    "maps": "https://maps.google.com", "google maps": "https://maps.google.com", "traductor": "https://translate.google.com",
    "outlook web": "https://outlook.live.com", "linkedin": "https://www.linkedin.com", "twitter": "https://x.com", "x": "https://x.com",
}


def ventana_navegador():
    preferido = config.NAVEGADOR.lower()
    candidatas = []
    for w in _ventanas():
        try:
            proc = _nombre_proceso(w.ProcessId)
        except Exception:
            continue
        if proc == preferido:   # solo el navegador elegido (Vivaldi, p. ej., ignora las teclas)
            candidatas.append(w)
    return candidatas[0] if candidatas else None


def traer_al_frente(hwnd: int, limite: float = 0.6) -> bool:
    """Pone una ventana en primer plano de verdad y lo VERIFICA.
    Windows bloquea que un programa en segundo plano robe el foco; estos son los trucos estándar
    para pasar ese bloqueo (tecla Alt + unir colas de entrada)."""
    if user32.GetForegroundWindow() == hwnd:
        return True
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, 9)  # SW_RESTORE
    k32 = ctypes.windll.kernel32
    t0 = time.perf_counter()
    while time.perf_counter() - t0 < limite:
        fg = user32.GetForegroundWindow()
        hilo_fg = user32.GetWindowThreadProcessId(fg, None)
        hilo_yo = k32.GetCurrentThreadId()
        # Un movimiento de mouse nulo nos convierte en "el último que dio una entrada", lo que
        # Windows exige para cambiar el foco. (No usamos Alt: activa la barra de menús en algunas apps.)
        user32.mouse_event(0x0001, 0, 0, 0, 0)
        user32.AttachThreadInput(hilo_yo, hilo_fg, True)
        user32.BringWindowToTop(hwnd)
        user32.SetForegroundWindow(hwnd)
        user32.AttachThreadInput(hilo_yo, hilo_fg, False)
        time.sleep(0.04)
        if user32.GetForegroundWindow() == hwnd:
            time.sleep(0.05)
            return True
    return False


def _proceso_activo() -> str:
    h = user32.GetForegroundWindow()
    pid = ctypes.c_ulong()
    user32.GetWindowThreadProcessId(h, ctypes.byref(pid))
    return _nombre_proceso(pid.value)


def enfocar_navegador() -> str | None:
    """Trae el navegador al frente (o lo abre). Devuelve None si no se pudo: así nunca se
    teclea en la ventana equivocada."""
    if _proceso_activo() == config.NAVEGADOR.lower():
        return "ya"
    w = ventana_navegador()
    if w is None:
        abrir_app(config.NAVEGADOR.replace(".exe", ""))
        time.sleep(0.4)
        return "abierto" if _proceso_activo() == config.NAVEGADOR.lower() else None
    return "enfocado" if traer_al_frente(w.NativeWindowHandle) else None


NO_RECIBE = "No pude: el navegador no recibe teclas"


def _titulo_activo() -> str:
    b = ctypes.create_unicode_buffer(400)
    user32.GetWindowTextW(user32.GetForegroundWindow(), b, 400)
    return b.value


def _cambio_titulo(antes: str, limite: float) -> bool:
    """El navegador obedeció si el título de la pestaña cambia (pestaña nueva o página nueva)."""
    t0 = time.perf_counter()
    while time.perf_counter() - t0 < limite:
        if _titulo_activo() != antes:
            return True
        time.sleep(0.04)
    return False


def sin_teclado() -> bool:
    """¿La ventana activa ignora las teclas simuladas? (Vivaldi en tu PC)."""
    return _proceso_activo() in config.SIN_TECLADO


def _exe_navegador() -> str:
    import winreg
    nombre = config.NAVEGADOR
    for raiz in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        try:
            with winreg.OpenKey(raiz, rf"Software\Microsoft\Windows\CurrentVersion\App Paths\{nombre}") as k:
                return winreg.QueryValue(k, None)
        except OSError:
            continue
    return nombre


def ir_a(url_o_texto: str, nueva_pestana: bool = True) -> str | None:
    """Abre una dirección (o una búsqueda) en una pestaña nueva del navegador.
    Se la pasa directamente al programa: no depende del teclado y funciona con Vivaldi (~0,5 s)."""
    import subprocess
    destino = url_o_texto.strip()
    if " " in destino or "." not in destino:
        destino = "https://www.google.com/search?q=" + urllib.parse.quote_plus(destino)
    elif not destino.startswith(("http://", "https://")):
        destino = "https://" + destino
    if not nueva_pestana and not sin_teclado() and enfocar_navegador():
        antes = _titulo_activo()
        teclas("ctrl+l")
        time.sleep(0.1)
        escribir(destino)
        teclas("enter")
        if _cambio_titulo(antes, 2.0):
            return "Listo"
    antes = _titulo_activo()
    subprocess.Popen([_exe_navegador(), destino], creationflags=0x08000000)
    _cambio_titulo(antes, 2.5)
    if _proceso_activo() != config.NAVEGADOR.lower():
        enfocar_navegador()
    return "Listo"


def abrir_sitio(nombre: str, nueva_pestana: bool = True) -> str | None:
    url = SITIOS.get(normalizar(nombre))
    if not url:
        return None
    return f"Abrí {nombre}" if ir_a(url, nueva_pestana) else None


def buscar_web(consulta: str) -> str | None:
    url = "https://www.google.com/search?q=" + urllib.parse.quote_plus(consulta)
    return f"Buscando {consulta[:30]}" if ir_a(url, True) else None


def _boton_navegador(nombres: tuple[str, ...]) -> str | None:
    """Clic (con el mouse visible) en un botón de la barra del navegador por su nombre."""
    w = ventana_activa()
    if w is None:
        return None
    cond, cr = _preparar_consulta()
    arr = w.Element.FindAllBuildCache(4, cond, cr)
    objetivos = [normalizar(n) for n in nombres]
    for i in range(arr.Length):
        e = arr.GetElement(i)
        try:
            n = normalizar(e.CachedName or "")
        except Exception:
            continue
        if n in objetivos and not e.CachedIsOffscreen:
            c = auto.Control.CreateControlFromElement(e)
            r = c.BoundingRectangle
            clic_xy(r.xcenter(), r.ycenter())
            return c.Name
    return None


_cerradas: list[tuple[str, str]] = []     # (título, dirección) de pestañas cerradas, para reabrirlas


def _url_activa() -> str:
    """Dirección de la pestaña activa, leída de la barra de direcciones (sin teclado)."""
    import uiautomation.uiautomation as U
    try:
        ua = U._AutomationClient.instance().IUIAutomation
        cond = ua.CreatePropertyCondition(auto.PropertyId.ControlTypeProperty, auto.ControlType.EditControl)
        arr = ventana_activa().Element.FindAll(4, cond)
        for i in range(min(arr.Length, 8)):
            c = auto.Control.CreateControlFromElement(arr.GetElement(i))
            p = c.GetValuePattern()
            v = (p.Value if p else "") or ""
            if v and " " not in v.strip() and "." in v:
                return v.strip() if "://" in v else "https://" + v.strip()
    except Exception:
        pass
    return ""


def nav(accion: str) -> str | None:
    """atras | adelante | recargar | nueva_pestana | cerrar_pestana | reabrir_pestana
    — con clics si el navegador no acepta teclas."""
    if enfocar_navegador() is None:
        return None
    if accion == "reabrir_pestana":
        if not _cerradas:
            return "No tengo pestañas cerradas por mí para reabrir"
        titulo, url = _cerradas.pop()
        if not url:
            return f"No guardé la dirección de “{titulo[:30]}”"
        ir_a(url, True)
        return f"Reabrí {titulo[:30]}"
    if accion == "cerrar_pestana":
        _cerradas.append((_titulo_activo().rsplit(" - ", 1)[0], _url_activa()))
    etiquetas = {"atras": "Atrás", "adelante": "Adelante", "recargar": "Recargado",
                 "nueva_pestana": "Nueva pestaña", "cerrar_pestana": f"Cerré {_cerradas[-1][0][:30] if _cerradas else 'la pestaña'}"}
    if not sin_teclado():
        teclas({"atras": "alt+left", "adelante": "alt+right", "recargar": "f5",
                "nueva_pestana": "ctrl+t", "cerrar_pestana": "ctrl+w"}[accion])
        return etiquetas[accion]
    if accion == "cerrar_pestana":
        # Clic central SOLO sobre la pestaña seleccionada. (Antes buscaba por nombre y "YouTube" coincidió
        # con otra pestaña tuya que también tenía YouTube en el título: nunca más por nombre parcial.)
        w = ventana_activa()
        titulo = _titulo_activo().rsplit(" - ", 1)[0].strip()
        candidatas = []
        for c, _ in auto.WalkControl(w, maxDepth=25):
            if c.ControlTypeName != "TabItemControl":
                continue
            try:
                p = c.GetSelectionItemPattern()
                sel = bool(p and p.IsSelected)
            except Exception:
                sel = False
            if sel:
                candidatas.append(c)
        if len(candidatas) != 1 or not (candidatas[0].Name or "").strip() or (candidatas[0].Name or "").strip() not in titulo:
            _cerradas.pop()
            return None      # sin certeza de cuál es la activa: no se cierra nada
        r = candidatas[0].BoundingRectangle
        mover_mouse(r.xcenter(), r.ycenter())
        user32.mouse_event(0x20, 0, 0, 0, 0)
        user32.mouse_event(0x40, 0, 0, 0, 0)
        return etiquetas[accion]
    botones = {"atras": ("Página anterior", "Atrás"), "adelante": ("Página siguiente", "Adelante"),
               "recargar": ("Recargar", "Actualizar"), "nueva_pestana": ("Nueva pestaña",)}[accion]
    return etiquetas[accion] if _boton_navegador(botones) else None


def nueva_pestana() -> str | None:
    return nav("nueva_pestana")


def nueva_ventana() -> str | None:
    """Ventana nueva del navegador (por línea de comandos: funciona también en Vivaldi)."""
    import subprocess
    antes = user32.GetForegroundWindow()
    subprocess.Popen([_exe_navegador(), "--new-window"], creationflags=0x08000000)
    _esperar_ventana_nueva(antes, 4.0)
    return "Ventana nueva"


def ir_a_pestana(nombre: str) -> str | None:
    """Clic en la pestaña del navegador cuyo título más se parezca a lo dicho ("la de 2048", "gmail")."""
    import difflib
    import re
    if enfocar_navegador() is None:
        return None
    objetivo = re.sub(r"(\d)\s+(\d)", r"\1\2", normalizar(nombre))     # "20 48" -> "2048"
    mejor, puntaje = None, 0.0
    for e, nombre_tab in _pestanas():
        n = normalizar(nombre_tab)
        p = 0.95 if objetivo in n else difflib.SequenceMatcher(None, objetivo, n[:len(objetivo) + 10]).ratio()
        if p > puntaje:
            mejor, puntaje = (e, nombre_tab), p
    if mejor is None or puntaje < 0.6:
        return None
    c = auto.Control.CreateControlFromElement(mejor[0])
    r = c.BoundingRectangle
    clic_xy(r.xcenter(), r.ycenter())
    return f"En {mejor[1][:30]}"


def _pestanas():
    """Pestañas de la ventana activa en UNA consulta a Windows (rápido, ~50 ms)."""
    import uiautomation.uiautomation as U
    ua = U._AutomationClient.instance().IUIAutomation
    cond = ua.CreatePropertyCondition(auto.PropertyId.ControlTypeProperty, auto.ControlType.TabItemControl)
    cr = ua.CreateCacheRequest()
    cr.AddProperty(auto.PropertyId.NameProperty)
    w = ventana_activa()
    arr = w.Element.FindAllBuildCache(4, cond, cr)
    return [(arr.GetElement(i), arr.GetElement(i).CachedName or "") for i in range(arr.Length)
            if arr.GetElement(i).CachedName]


# ---------------------------------------------------------------- señalar y preguntar
señalador = None          # el indicador (main lo conecta): dibuja el recuadro
_señalado: dict | None = None


def señalar(indice: int | None = None, x: float | None = None, y: float | None = None) -> str:
    """Mueve el mouse al candidato y lo marca con un recuadro, SIN hacer clic. Queda pendiente de tu 'sí'."""
    global _señalado
    if indice is not None:
        c, motivo = _vigente(int(indice))
        if c is None:
            return _cambio(int(indice), motivo)
        _a_la_vista(c)
        r = c.BoundingRectangle
        rect = (r.left, r.top, r.width(), r.height())
        nombre = (c.Name or "").strip()[:40] or "eso"
        sabido = ""
        if int(indice) < len(_cache_info):
            import comprension as K
            m = _meta.get(user32.GetForegroundWindow(), {})
            sabido = K.efecto(m.get("app", ""), m.get("pagina", ""), *_cache_info[int(indice)])
    elif x is not None and y is not None:
        cx, cy = int(float(x) * _escala_captura), int(float(y) * _escala_captura)
        rect = (cx - 30, cy - 20, 60, 40)
        nombre = "ese punto"
    else:
        return "error: indica indice o x,y"
    mover_mouse(rect[0] + rect[2] // 2, rect[1] + rect[3] // 2)
    if señalador:
        señalador.resaltar(*rect)
    _señalado = {"rect": rect, "nombre": nombre, "t": time.perf_counter()}
    efecto_txt = f" (la última vez: {sabido})" if indice is not None and sabido else ""
    return f"Señalado {nombre}{efecto_txt}. Ahora pregunta en pocas palabras; si dice sí, se hará clic solo."


def hay_señalado(max_s: float = 60) -> bool:
    return _señalado is not None and time.perf_counter() - _señalado["t"] < max_s


def confirmar_señalado() -> str | None:
    """El usuario dijo 'sí': clic en lo señalado, al instante."""
    global _señalado
    if not hay_señalado():
        return None
    x, y, w, h = _señalado["rect"]
    nombre = _señalado["nombre"]
    _señalado = None
    if señalador:
        señalador.quitar_resaltado()
    clic_xy(x + w // 2, y + h // 2)
    return f"Clic en {nombre}"


def cancelar_señalado():
    global _señalado
    _señalado = None
    if señalador:
        señalador.quitar_resaltado()


# ---------------------------------------------------------------- clics por coordenadas (sobre la captura)
_escala_captura = 1.0     # píxeles reales por píxel de la última captura que vio Claude


def clic_pantalla(x: float, y: float, doble: bool = False) -> str:
    """Clic en un punto de la última captura (para juegos, lienzos o lo que no tiene botones)."""
    clic_xy(int(x * _escala_captura), int(y * _escala_captura), doble=doble)
    return f"Clic en ({int(x)}, {int(y)})"


def arrastrar(x1: float, y1: float, x2: float, y2: float, ms: int = 250) -> str:
    """Arrastra con el mouse entre dos puntos de la última captura (deslizar, mover cosas)."""
    e = _escala_captura
    _apartar_isla((x1 * e, y1 * e), (x2 * e, y2 * e))
    mover_mouse(int(x1 * e), int(y1 * e))
    user32.mouse_event(0x0002, 0, 0, 0, 0)
    mover_mouse(int(x2 * e), int(y2 * e), ms)
    time.sleep(0.05)
    user32.mouse_event(0x0004, 0, 0, 0, 0)
    return "Arrastrado"


def _ventanas():
    for w in auto.GetRootControl().GetChildren():
        try:
            # Incluye minimizadas; excluye el indicador del propio asistente.
            if w.Name and w.ControlTypeName in ("WindowControl", "PaneControl") and w.Name != config.TITULO_INDICADOR \
                    and w.ClassName not in ("Shell_TrayWnd", "Progman", "WorkerW", "Shell_SecondaryTrayWnd"):
                yield w
        except Exception:
            continue


def enfocar(titulo: str) -> str | None:
    objetivo = normalizar(titulo)
    if objetivo in ("navegador", "el navegador", "browser", "internet"):
        return "En el navegador" if enfocar_navegador() else None
    for w in _ventanas():
        try:
            coincide = objetivo in normalizar(w.Name) or objetivo in _nombre_proceso(w.ProcessId)
        except Exception:
            coincide = False
        if coincide:
            return f"En {titulo}" if traer_al_frente(w.NativeWindowHandle) else None
    return None


def ventana_activa():
    """Ventana en primer plano, o None si Windows no reporta ninguna."""
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return None
    c = auto.ControlFromHandle(hwnd)
    if c is None:
        return None
    return c.GetTopLevelControl() or c


def minimizar() -> str | None:
    w = ventana_activa()
    if w is None:
        return None
    w.Minimize()
    return "Minimizada"


def maximizar() -> str | None:
    w = ventana_activa()
    if w is None:
        return None
    w.Restore() if w.IsMaximize() else w.Maximize()
    return "Hecho"


# ---------------------------------------------------------------- mapa de la ventana activa
_INTERACTIVOS = {
    "ButtonControl": "botón", "EditControl": "campo", "MenuItemControl": "menú", "TabItemControl": "pestaña",
    "HyperlinkControl": "enlace", "CheckBoxControl": "casilla", "RadioButtonControl": "opción",
    "ComboBoxControl": "lista", "ListItemControl": "elemento", "TreeItemControl": "elemento",
    "SplitButtonControl": "botón", "DocumentControl": "documento", "DataItemControl": "celda",
}
_cache: list = []          # controles del último mapa (el índice es lo que ve Claude)
_cache_info: list = []     # (tipo, nombre) de cada índice de _cache: para aprender qué hace cada clic
_meta: dict = {}           # hwnd -> {"exe", "app", "url", "pagina"}: qué programa/página es
_cache_titulo = ""
_cache_hwnd = 0            # ventana de la que salió el mapa
_cache_zona: list = []     # zona de cada índice ("menú abierto" vive en otra ventana)


_consulta = None             # (condición, cache_request) de UI Automation, se arma una vez por hilo
_despiertas: set[int] = set()


def _preparar_consulta():
    global _consulta
    if _consulta is None:
        import uiautomation.uiautomation as U
        ua = U._AutomationClient.instance().IUIAutomation
        P = auto.PropertyId
        cond = None
        for nombre in _INTERACTIVOS:
            c = ua.CreatePropertyCondition(P.ControlTypeProperty, getattr(auto.ControlType, nombre))
            cond = c if cond is None else ua.CreateOrCondition(cond, c)
        cr = ua.CreateCacheRequest()
        for p in (P.NameProperty, P.ControlTypeProperty, P.IsOffscreenProperty, P.BoundingRectangleProperty,
                  P.HelpTextProperty, P.AcceleratorKeyProperty, P.ValueValueProperty):
            cr.AddProperty(p)
        _consulta = (cond, cr)
    return _consulta


def _despertar_chromium(hwnd: int):
    """Las apps Chromium/Electron (Claude, Vivaldi, Discord, VS Code…) esconden sus controles
    hasta que alguien pide accesibilidad. Se lo pedimos una vez por ventana."""
    if hwnd in _despiertas:
        return
    _despiertas.add(hwnd)
    import ctypes.wintypes as W
    hijos = []

    @ctypes.WINFUNCTYPE(ctypes.c_bool, W.HWND, W.LPARAM)
    def cb(h, _):
        buf = ctypes.create_unicode_buffer(64)
        user32.GetClassNameW(h, buf, 64)
        if buf.value == "Chrome_RenderWidgetHostHWND":
            hijos.append(h)
        return True

    user32.EnumChildWindows(hwnd, cb, 0)
    r = W.DWORD()
    for h in hijos:
        for objid in (-4, -25):  # OBJID_CLIENT y raíz de UIA
            user32.SendMessageTimeoutW(h, 0x003D, 0, objid & 0xFFFFFFFF, 2, 200, ctypes.byref(r))
    if hijos:
        time.sleep(0.25)


def mapa(max_items: int = config.MAX_CONTROLES) -> str:
    """Lista numerada de controles con nombre de la ventana activa (texto, sin capturas).
    Una sola consulta a Windows trae todo: ~20-120 ms."""
    global _cache, _cache_titulo
    w = ventana_activa()
    if w is None:
        _cache, _cache_titulo = [], ""
        abiertas = ", ".join(v.Name[:40] for v in _ventanas())
        return f"Ventana activa: ninguna. Ventanas abiertas: {abiertas}"
    leido = _leer_ventana(w, max_items)
    if leido is None:
        _cache, _cache_titulo = [], ""
        return (f"Ventana activa: {w.Name}\n(ventana lenta o sin controles legibles: no pude leerla a tiempo; "
                f"usa captura() o atajos)")
    titulo, controles = leido
    controles = _con_menus(w.NativeWindowHandle, controles)
    _fijar_cache(titulo, controles, w.NativeWindowHandle)
    return f"Ventana activa: {titulo}\n" + _lineas_mapa(controles, range(len(controles)), w.NativeWindowHandle)


# ---------------------------------------------------------------- lectura anticipada de la pantalla
# Un hilo en segundo plano lee la ventana activa cuando cambia (o cada pocos segundos), así al
# hablar el mapa ya está listo. Todo es local: no gasta tokens; solo lo relevante llega a Claude.
_pre = {"hwnd": 0, "t": 0.0, "titulo": "", "controles": None}


def _observador():
    _init = auto.UIAutomationInitializerInThread()  # noqa: F841 (debe vivir con el hilo)
    ultimo = 0
    while True:
        try:
            h = user32.GetForegroundWindow()
            viejo = time.perf_counter() - _pre["t"] > config.RELEER_PANTALLA_S
            if h and (h != ultimo or viejo):
                ultimo = h
                w = ventana_activa()
                if w is not None and w.Name != config.TITULO_INDICADOR:
                    leido = _leer_ventana(w, config.MAX_CONTROLES)
                    if leido is not None and user32.GetForegroundWindow() == h:
                        _pre.update(hwnd=h, t=time.perf_counter(), titulo=leido[0], controles=leido[1])
                        _quizas_ficha(h, leido[1])
                    _actualizar_vocabulario()
        except Exception:
            pass
        time.sleep(0.25)


def _quizas_ficha(h, controles):
    """Si llevas un rato en una página/programa que no conoce, aprende su ficha (una sola vez)."""
    import comprension as K
    m = _meta.get(h)
    if not m or not controles:
        return
    resumen = _lineas_mapa(controles, range(min(len(controles), 120)), h)
    resumen = re.sub(r"\[\d+\] ", "", resumen)
    nombre_app = m["app"] if m.get("url") else (m["exe"] or m["app"])
    K.asegurar_ficha(m["pagina"], nombre_app, m.get("titulo", ""), m.get("url", ""), resumen)


_vocab = {"texto": ""}


def _actualizar_vocabulario():
    """Nombres de lo que hay en pantalla (ventanas, pestañas) para ayudar al reconocedor de voz."""
    import re
    nombres = []
    try:
        fuentes = [v.Name for v in _ventanas()][:12]
        if _proceso_activo() in NAVEGADORES:
            fuentes += [n for _, n in _pestanas()][:15]
        for f in fuentes:
            for parte in re.split(r"\s[-–—|•·]\s|\(|\)|:", f):
                parte = parte.strip()
                # nombres cortos y con mayúscula (GitHub, Promociones, 2048…), no frases largas
                if 2 <= len(parte) <= 24 and len(parte.split()) <= 3 and (parte[0].isupper() or parte[0].isdigit()):
                    if parte.lower() not in (n.lower() for n in nombres) and "@" not in parte:
                        nombres.append(parte)
    except Exception:
        pass
    _vocab["texto"] = ", ".join(nombres[:20])


def _nombres_pantalla() -> list[str]:
    """Nombres propios cortos que se ven ahora: ventanas, pestañas y controles de la ventana activa."""
    nombres = [n.strip() for n in _vocab["texto"].split(",") if n.strip()]
    for c in (_pre.get("controles") or [])[:200]:
        n = c[1]
        for parte in re.split(r"[\s/|·•:()]+", n):
            parte = parte.strip(".,")
            for trozo in [parte] + (re.split(r"[-_]+", parte) if re.search(r"[-_]", parte) else []):
                if 3 <= len(trozo) <= 24 and (trozo[0].isupper() or "-" in trozo or trozo.isupper()
                                              or trozo is not parte):
                    nombres.append(trozo)
    return list(dict.fromkeys(nombres))


def corregir_con_pantalla(texto: str) -> str:
    """Cambia palabras mal oídas por un nombre que SÍ está en pantalla y suena casi igual
    ("Exel" -> "Excel", "Promosiones" -> "Promociones"). Solo palabras raras, nunca palabras comunes."""
    import difflib
    comunes = {"abre", "cierra", "busca", "baja", "sube", "dale", "entra", "pon", "quita", "para", "mira",
               "este", "esta", "eso", "ese", "uno", "una", "que", "con", "por", "para", "pero", "todo", "nada",
               "mas", "menos", "donde", "como", "cuando", "aqui", "alla", "ahi", "hay", "dice", "diga", "ver"}
    nombres = _nombres_pantalla()
    if not nombres:
        return texto
    claves = {fonetico(normalizar(n)): n for n in nombres if len(n) >= 3}
    salida = []
    for pal in texto.split():
        limpia = pal.strip(".,¿?¡!")
        n = normalizar(limpia)
        cambio = None
        if len(n) >= 3 and n not in comunes and not any(normalizar(x) == n for x in nombres):
            f = fonetico(n)
            mejor = difflib.get_close_matches(f, list(claves), n=1, cutoff=0.8)
            # siglas (EXL/XLS) o palabras que no parecen españolas comunes
            # Siglas (EXL/XLS) y nombres propios con mayúscula: basta con sonar parecido.
            # Palabras en minúscula: solo si suenan casi idénticas y no parecen un verbo o
            # gerundio español ("separar" nunca debe volverse "Cerrar").
            if mejor and (limpia.isupper() or limpia[:1].isupper()):
                cambio = claves[mejor[0]]
            elif mejor and len(n) >= 6 and not re.search(r"(?:ar|er|ir|ando|iendo|ado|ido|aba|ia|mos|ste)$", n) \
                    and difflib.SequenceMatcher(None, f, mejor[0]).ratio() >= 0.9:
                cambio = claves[mejor[0]]
        salida.append(pal.replace(limpia, cambio) if cambio else pal)
    return " ".join(salida)


def pista_voz() -> str:
    """Pista para Whisper: vocabulario fijo + nombres en pantalla (sin tokens, todo local)."""
    extra = _vocab["texto"]
    import textos
    base = textos.PISTA_EN if textos.es_ingles() else config.PISTA_BASE
    return base + (" " + extra + "." if extra else "")


def iniciar_observador():
    threading.Thread(target=_observador, daemon=True, name="observador").start()


def _ventanas_emergentes(h) -> list[int]:
    """Menús y desplegables abiertos de la ventana activa: en Windows son ventanas aparte, así que
    el mapa normal no los ve (por eso antes se clicaba a ciegas dentro de un menú)."""
    import ctypes.wintypes as wt
    pid = wt.DWORD()
    user32.GetWindowThreadProcessId(h, ctypes.byref(pid))
    hallados = []

    @ctypes.WINFUNCTYPE(ctypes.c_bool, wt.HWND, wt.LPARAM)
    def cada(hw, _l):
        try:
            if hw == h or not user32.IsWindowVisible(hw):
                return True
            clase = ctypes.create_unicode_buffer(64)
            user32.GetClassNameW(hw, clase, 64)
            otro = wt.DWORD()
            user32.GetWindowThreadProcessId(hw, ctypes.byref(otro))
            estilo = user32.GetWindowLongW(hw, -16) & 0xFFFFFFFF
            r = wt.RECT()
            user32.GetWindowRect(hw, ctypes.byref(r))
            ancho, alto = r.right - r.left, r.bottom - r.top
            titulo = ctypes.create_unicode_buffer(80)
            user32.GetWindowTextW(hw, titulo, 80)
            if titulo.value == config.TITULO_INDICADOR or ancho < 40 or alto < 20:
                return True
            if clase.value == "#32768" or (otro.value == pid.value and estilo & 0x80000000
                                           and ancho < user32.GetSystemMetrics(0) * 0.9):
                hallados.append(hw)
        except Exception:
            pass
        return True

    user32.EnumWindows(cada, 0)
    return hallados[:3]


def _con_menus(h, controles):
    """Agrega al mapa lo que hay en los menús abiertos, en su propia zona y primero."""
    extra = []
    for hw in _ventanas_emergentes(h):
        try:
            leido = _leer_ventana(auto.ControlFromHandle(hw), 80)
        except Exception:
            leido = None
        for c in (leido[1] if leido else []):
            c[3]["zona"] = "menú abierto"
            extra.append(c)
    return extra + list(controles)


def tomar_mapa(orden: str = "", fresco: bool = False) -> str:
    """Mapa para Claude: usa el leído por adelantado si es de esta misma ventana y reciente; si hay
    muchos controles, solo manda los relevantes para la orden (menos tokens, más rápido)."""
    global _cache, _cache_titulo
    h = user32.GetForegroundWindow()
    if not fresco and _pre["controles"] is not None and _pre["hwnd"] == h and time.perf_counter() - _pre["t"] < config.RELEER_PANTALLA_S + 1:
        titulo, controles = _pre["titulo"], _pre["controles"]
        origen = "adelantado"
    else:
        w = ventana_activa()
        leido = _leer_ventana(w, config.MAX_CONTROLES) if w is not None else None
        if leido is None:
            return mapa()
        titulo, controles = leido
        origen = "ahora"
    controles = _con_menus(h, controles)
    _fijar_cache(titulo, controles, h)
    indices = list(range(len(controles)))
    if len(controles) > config.MAX_CONTROLES_PROMPT:
        palabras = {p for p in normalizar(orden).replace(",", " ").split() if len(p) >= 4}
        relevantes = [i for i in indices if palabras & set(normalizar(controles[i][1]).split())
                      or controles[i][3].get("zona") == "menú abierto"]
        resto = [i for i in indices if i not in relevantes][: max(0, config.MAX_CONTROLES_PROMPT - len(relevantes))]
        indices = sorted(set(relevantes) | set(resto))
    omitidos = len(controles) - len(indices)
    extra = f"\n(+{omitidos} controles más; pide mapa() si no ves lo que buscas)" if omitidos else ""
    return (f"Ventana activa: {titulo}  [{origen}]\n" + _lineas_mapa(controles, indices, h) + extra
            + _contexto_corto())


def _fijar_cache(titulo, controles, hwnd=None):
    global _cache, _cache_info, _cache_titulo, _cache_hwnd, _cache_zona
    _cache = [c[2] for c in controles]
    _cache_info = [(c[0], c[1]) for c in controles]
    _cache_zona = [c[3].get("zona", "") for c in controles]
    _cache_titulo = titulo
    _cache_hwnd = hwnd or user32.GetForegroundWindow()


def _pid(h: int) -> int:
    pid = ctypes.c_ulong()
    user32.GetWindowThreadProcessId(h, ctypes.byref(pid))
    return pid.value


def _vigente(i: int):
    """Antes de actuar sobre [i] comprueba que sigue ahí y es el mismo (como el stale_target de Freefall):
    si la página cambió, un clic por el mapa viejo caería en otra cosa. Devuelve (control, None) o (None, motivo)."""
    if not (0 <= i < len(_cache)):
        return None, "no existe en el último mapa"
    zona = _cache_zona[i] if i < len(_cache_zona) else ""
    fg = user32.GetForegroundWindow()
    if _cache_hwnd and fg != _cache_hwnd and zona != "menú abierto" and _pid(fg) != _pid(_cache_hwnd):
        return None, "es de otra ventana: ahora está al frente otra"
    c = _cache[i]
    try:
        if not isinstance(c, auto.Control):
            c = _cache[i] = auto.Control.CreateControlFromElement(c)
        vivo = (c.Name or "").strip().replace("\n", " ")
        r = c.BoundingRectangle
    except Exception:
        return None, "ya no existe (la pantalla cambió)"
    if r.width() <= 0 or r.height() <= 0:
        return None, "ya no está en pantalla"
    esperado = _cache_info[i][1] if i < len(_cache_info) else ""
    if esperado and normalizar(vivo)[:30] != normalizar(esperado)[:30]:
        return None, f"ahora es «{vivo[:30] or 'sin nombre'}»"
    return c, None


def _cambio(i: int, motivo: str) -> str:
    previo = _cache_info[i][1] if 0 <= i < len(_cache_info) else ""
    return (f"CAMBIÓ: [{i}] «{previo[:30]}» {motivo}. NO hice nada. Pantalla actual (índices nuevos):\n"
            + tomar_mapa(previo, fresco=True))


def _lineas_mapa(controles, indices, hwnd) -> str:
    """Mapa por zonas, cada control con lo que se sabe de él: ayuda, atajo, destino y efecto aprendido.
    Así Claude sabe dónde está cada cosa y qué hace ANTES de hacer clic."""
    import comprension as K
    m = _meta.get(hwnd, {})
    app, pagina = m.get("app", ""), m.get("pagina", "")
    por_zona: dict[str, list[str]] = {}
    for i in indices:
        tipo, nombre, _e, info = controles[i]
        z = info.get("zona", "centro")
        if z == "navegador":     # la barra del navegador en una línea: ya se conoce, pocos tokens
            por_zona.setdefault(z, []).append(f"[{i}] {nombre[:28]}")
            continue
        notas = []
        ef = K.efecto(app, pagina, tipo, nombre)
        if ef:
            notas.append("→ " + ef)
        elif info.get("destino"):
            notas.append("→ " + info["destino"])
        ayuda = info.get("ayuda", "")
        if ayuda and normalizar(ayuda)[:25] != normalizar(nombre)[:25]:
            notas.append(f"({ayuda[:50]})")
        if info.get("atajo"):
            notas.append("⌨ " + info["atajo"])
        por_zona.setdefault(z, []).append(f"[{i}] {tipo}: {nombre or '(sin nombre)'}" + (" " + " ".join(notas) if notas else ""))
    salida = []
    for z in K.ORDEN_ZONAS:
        if z not in por_zona:
            continue
        if z == "navegador":
            salida.append("Barra del navegador: " + " · ".join(por_zona[z][:25]))
        else:
            salida.append(f"── {z}")
            salida.extend(por_zona[z])
    return "\n".join(salida)


def _contexto_corto() -> str:
    """Otras ventanas y pestañas abiertas, en una línea cada una (pocos tokens)."""
    try:
        otras = [v.Name[:35] for v in _ventanas() if v.NativeWindowHandle != user32.GetForegroundWindow()][:8]
        txt = "\nOtras ventanas: " + " | ".join(otras) if otras else ""
        if _proceso_activo() in NAVEGADORES:
            tabs = [n[:30] for _, n in _pestanas()][:12]
            if tabs:
                txt += "\nPestañas: " + " | ".join(tabs)
        return txt
    except Exception:
        return ""


def _leer_ventana(w, max_items: int):
    """(título, [(tipo, nombre, elemento)]) de una ventana, o None si tarda demasiado."""
    _despertar_chromium(w.NativeWindowHandle)
    cond, cr = _preparar_consulta()
    # Algunas ventanas (Word con documentos grandes) tardan segundos: se corta a MAX_MAPA_S.
    caja = {}

    def _leer():
        try:
            caja["init"] = auto.UIAutomationInitializerInThread()     # se mantiene vivo junto al resultado
            caja["arr"] = w.Element.FindAllBuildCache(4, cond, cr)    # 4 = todos los descendientes
        except Exception as e:
            caja["error"] = e

    hilo = threading.Thread(target=_leer, daemon=True)
    hilo.start()
    hilo.join(config.MAX_MAPA_S)
    if "arr" not in caja:
        return None
    arr = caja["arr"]
    import comprension as K
    nombres_tipo = {getattr(auto.ControlType, k): v for k, v in _INTERACTIVOS.items()}
    crudos, vistos = [], set()
    url_pagina, area = "", None
    for i in range(arr.Length):
        e = arr.GetElement(i)
        try:
            if e.CachedIsOffscreen:
                continue
            tipo = nombres_tipo.get(e.CachedControlType)
            nombre = (e.CachedName or "").strip().replace("\n", " ")
            rc = e.CachedBoundingRectangle
            rect = (rc.left, rc.top, rc.right, rc.bottom)
            valor = str(e.GetCachedPropertyValue(30045) or "")          # ValueValue: URL de enlaces y páginas
        except Exception:
            continue
        if tipo == "documento" and valor.startswith(("http", "file")) and (
                area is None or (rect[2] - rect[0]) * (rect[3] - rect[1]) < (area[2] - area[0]) * (area[3] - area[1])):
            url_pagina, area = valor, rect          # el contenido web (el más interno): su área manda
        if not tipo or (not nombre and tipo not in ("campo", "documento")):
            continue
        if (tipo, nombre) in vistos:
            continue
        vistos.add((tipo, nombre))
        info = {"rect": rect}
        try:
            ayuda = (e.CachedHelpText or "").strip().replace("\n", " ")
            if ayuda:
                info["ayuda"] = ayuda
            atajo = (e.CachedAcceleratorKey or "").strip()
            if atajo:
                info["atajo"] = atajo
        except Exception:
            pass
        if tipo == "enlace" and valor:
            info["destino"] = valor
        crudos.append((tipo, nombre[:60], e, info))
        if len(crudos) >= max_items:
            break
    # Qué programa y qué tipo de página es (para memoria de efectos y fichas)
    hwnd = w.NativeWindowHandle
    exe = _nombre_proceso(w.ProcessId)
    if area is None:
        try:
            r = w.BoundingRectangle
            area = (r.left, r.top, r.right, r.bottom)
        except Exception:
            area = None
    pagina = K.clave_pagina(url_pagina, exe)
    app = (url_pagina and urllib.parse.urlparse(url_pagina).netloc.removeprefix("www.")) or exe.removesuffix(".exe")
    _meta[hwnd] = {"exe": exe, "app": app, "url": url_pagina, "pagina": pagina, "titulo": w.Name}
    for c in crudos:
        c[3]["zona"] = K.zona(c[3]["rect"], area)
        if "destino" in c[3]:
            c[3]["destino"] = K.destino_corto(c[3]["destino"], url_pagina)
    orden = {z: n for n, z in enumerate(K.ORDEN_ZONAS)}
    crudos.sort(key=lambda c: (orden.get(c[3]["zona"], 9), c[3]["rect"][1] // 12, c[3]["rect"][0]))
    return w.Name, crudos


def _activar(c) -> None:
    for patron in ("GetInvokePattern", "GetSelectionItemPattern", "GetTogglePattern"):
        try:
            p = getattr(c, patron)()
            if p:
                {"GetInvokePattern": lambda: p.Invoke(),
                 "GetSelectionItemPattern": lambda: p.Select(),
                 "GetTogglePattern": lambda: p.Toggle()}[patron]()
                return
        except Exception:
            continue
    c.Click(simulateMove=False)


def _a_la_vista(c) -> None:
    """Si el control está fuera de la pantalla (más abajo en la página), desliza hasta él."""
    try:
        r = c.BoundingRectangle
        vh = user32.GetSystemMetrics(1)
        if r.height() > 0 and 0 <= r.top and r.bottom <= vh:
            return
        p = c.GetScrollItemPattern()
        if p:
            p.ScrollIntoView()
            time.sleep(0.25)
    except Exception:
        pass


def _parecido(consulta: str, nombre: str) -> float:
    """0..1: qué tanto se parece un nombre en pantalla a lo que pediste (tolera errores de voz)."""
    import difflib
    q, n = normalizar(consulta), normalizar(nombre)
    if not q or not n:
        return 0.0
    if q in n:
        return 1.0 if len(q) >= 3 or n == q else 0.6
    qs = q.replace(" ", "")
    if len(qs) >= 3 and qs in n.replace(" ", "").replace("-", "").replace("_", ""):
        return 0.95
    qf, nf = fonetico(q), fonetico(n)
    if qf in nf:
        return 0.9
    palabras = [p for p in re.split(r"[\s\-_/.]+", nf) if p]
    mejor = max((difflib.SequenceMatcher(None, qf, p).ratio() for p in palabras), default=0.0)
    # ventana del mismo largo dentro del nombre (para frases)
    if len(nf) > len(qf):
        for i in range(0, len(nf) - len(qf) + 1, max(1, len(qf) // 3)):
            mejor = max(mejor, difflib.SequenceMatcher(None, qf, nf[i:i + len(qf)]).ratio() * 0.95)
    return mejor


def buscar_en_pantalla(texto: str, max_res: int = 6) -> str:
    """Busca en TODA la ventana activa (también lo que está más abajo, fuera de la vista) nombres
    parecidos a `texto`. Devuelve candidatos con índice para clic/senalar. Local, sin tokens."""
    global _cache, _cache_titulo
    w = ventana_activa()
    if w is None:
        return "No hay ventana activa"
    _despertar_chromium(w.NativeWindowHandle)
    import uiautomation.uiautomation as U
    ua = U._AutomationClient.instance().IUIAutomation
    P = auto.PropertyId
    cr = ua.CreateCacheRequest()
    for p in (P.NameProperty, P.ControlTypeProperty, P.IsOffscreenProperty):
        cr.AddProperty(p)
    cond = ua.CreateNotCondition(ua.CreatePropertyCondition(P.NameProperty, ""))
    caja = {}

    def _leer():
        try:
            caja["init"] = auto.UIAutomationInitializerInThread()
            caja["arr"] = w.Element.FindAllBuildCache(4, cond, cr)
        except Exception as e:
            caja["error"] = e

    hilo = threading.Thread(target=_leer, daemon=True)
    hilo.start()
    hilo.join(3.0)
    if "arr" not in caja:
        return "La ventana tardó demasiado en leerse"
    arr = caja["arr"]
    tipos = {getattr(auto.ControlType, k): v for k, v in _INTERACTIVOS.items()}
    candidatos, vistos = [], set()
    for i in range(min(arr.Length, 4000)):
        e = arr.GetElement(i)
        try:
            nombre = (e.CachedName or "").strip().replace("\n", " ")
            tipo = tipos.get(e.CachedControlType, "texto")
            fuera = bool(e.CachedIsOffscreen)
        except Exception:
            continue
        if not nombre or len(nombre) > 120 or nombre in vistos:
            continue
        s = _parecido(texto, nombre)
        if s >= 0.6:
            vistos.add(nombre)
            # preferir lo que se puede pulsar (enlaces, botones) sobre texto suelto
            candidatos.append((s + (0.05 if tipo != "texto" else 0), tipo, nombre, fuera, e))
    candidatos.sort(key=lambda c: -c[0])
    if candidatos:   # si hay uno muy bueno, no ensucia la lista con parecidos lejanos
        tope = candidatos[0][0]
        candidatos = [c for c in candidatos if c[0] >= max(0.65, tope - 0.2)]
    candidatos = candidatos[:max_res]
    # Lo que se aprendió que hacen los controles: "los PR" encuentra el botón que lleva a Pull requests
    import comprension as K
    m = _meta.get(w.NativeWindowHandle, {})
    por_efecto = K.buscar_por_efecto(m.get("app", ""), m.get("pagina", ""), texto, _parecido)
    pista = ("\nPor lo que hacen (aprendido): " + "; ".join(f"“{n}” {ef}" for _, n, ef in por_efecto)) if por_efecto else ""
    if not candidatos:
        return f"Nada parecido a '{texto}' en esta ventana ({arr.Length} elementos revisados){pista}"
    global _cache_hwnd
    if _cache_titulo != w.Name:
        _cache, _cache_titulo = [], w.Name
        _cache_info.clear()
        _cache_zona.clear()
        _cache_hwnd = w.NativeWindowHandle
    while len(_cache_info) < len(_cache):
        _cache_info.append(("", ""))
    while len(_cache_zona) < len(_cache):
        _cache_zona.append("")
    lineas = []
    for s, tipo, nombre, fuera, e in candidatos:
        _cache.append(e)
        _cache_info.append((tipo, nombre[:60]))
        _cache_zona.append("")
        lineas.append(f"[{len(_cache) - 1}] {tipo}: {nombre[:70]}  ({int(min(s, 1) * 100)}%{', más abajo' if fuera else ''})")
    return f"Parecidos a '{texto}':\n" + "\n".join(lineas) + pista


def clic_indice(i: int) -> str:
    c, motivo = _vigente(i)
    if c is None:
        return _cambio(i, motivo)
    _a_la_vista(c)
    nombre = (c.Name or "").strip()[:40]
    if i < len(_cache_info):
        _observar_efecto(*_cache_info[i])
    # Clic real con el mouse deslizándose hasta el control, para que puedas seguirlo.
    try:
        r = c.BoundingRectangle
        if r.width() > 0 and r.height() > 0:
            vw, vh = user32.GetSystemMetrics(78), user32.GetSystemMetrics(79)
            x, y = r.xcenter(), r.ycenter()
            if 0 <= x < max(vw, 1) * 2 and 0 <= y < max(vh, 1) * 2:
                clic_xy(x, y)
                return f"Clic: {nombre}"
    except Exception:
        pass
    _activar(c)  # control fuera de pantalla o sin posición: lo activamos directamente
    return f"Clic: {nombre}"


def escribir_en(i: int, texto: str) -> str:
    """Escribe en el campo [i]: comprueba que sigue ahí, lo enfoca con un clic y escribe."""
    r = clic_indice(i)
    if r.startswith("CAMBIÓ"):
        return r
    time.sleep(0.12)
    e = escribir(texto)
    if e != "Escrito":
        return e
    return f"Escrito en {r.removeprefix('Clic: ') or 'el campo'}"


def pantalla_ahora(espera: float = 0.35) -> str:
    """Mapa nuevo tras actuar, para decidir el siguiente paso sin otra llamada a mapa()."""
    time.sleep(espera)
    return "\nPantalla ahora:\n" + tomar_mapa(fresco=True)


def _observar_efecto(tipo: str, nombre: str):
    """Tras el clic mira qué cambió (página, título, ventana) y lo guarda: la próxima vez se sabe
    qué hace ese control antes de pulsarlo. En segundo plano, sin frenar nada."""
    h = user32.GetForegroundWindow()
    m = dict(_meta.get(h, {}))
    if not m:
        return
    antes = {"titulo": _titulo_activo(), "url": m.get("url", ""), "hwnd": h}

    def mirar():
        import comprension as K
        _ini = auto.UIAutomationInitializerInThread()  # noqa: F841
        time.sleep(1.4)
        h2 = user32.GetForegroundWindow()
        despues = {"titulo": _titulo_activo()}
        if h2 != h:
            despues["ventana_nueva"] = True
        elif m.get("url"):
            despues["url"] = _url_activa()
        try:
            K.aprender_efecto(m.get("app", ""), m.get("pagina", ""), tipo, nombre, antes, despues)
        except Exception:
            pass

    threading.Thread(target=mirar, daemon=True, name="efecto").start()


al_paso = None       # main lo conecta al indicador: muestra cada paso mientras ocurre
al_progreso = None   # (paso, total) para la barra de progreso de la isla


def nombre_control(i: int) -> str:
    try:
        c = _cache[i]
        return ((c.Name if isinstance(c, auto.Control) else c.CachedName) or "").strip()[:40]
    except Exception:
        return ""


def describir_paso(p: dict) -> str:
    a = p.get("accion", "")
    return {
        "abrir_app": lambda: f"Abriendo {p.get('nombre', '')}",
        "ir_a": lambda: f"Abriendo {str(p.get('url', ''))[:40]}",
        "navegador": lambda: "Navegador",
        "enfocar": lambda: f"Cambiando a {p.get('titulo', '')}",
        "ventana": lambda: f"{p.get('tipo', '').capitalize()} {p.get('nombre') or 'ventana'}",
        "nav": lambda: {"atras": "Atrás", "adelante": "Adelante", "recargar": "Recargando",
                        "nueva_pestana": "Nueva pestaña", "cerrar_pestana": "Cerrando pestaña"}.get(p.get("tipo"), "Navegador"),
        "clic": lambda: f"Clic en {nombre_control(int(p.get('indice', -1))) or '…'}",
        "clic_nombre": lambda: f"Clic en {p.get('nombre', '')}",
        "escribir": lambda: f"Escribiendo “{str(p.get('texto', ''))[:40]}”",
        "teclas": lambda: f"Tecla {p.get('combo', '')}",
        "scroll": lambda: "Bajando" if int(p.get("pasos", 0)) < 0 else "Subiendo",
        "esperar": lambda: "Esperando…",
        "buscar": lambda: f"Buscando “{str(p.get('texto', ''))[:30]}”",
    }.get(a, lambda: a)()


def _ventana_ejecutar() -> bool:
    """¿Está al frente el cuadro "Ejecutar" de Windows (Win+R)?"""
    h = user32.GetForegroundWindow()
    clase = ctypes.create_unicode_buffer(64)
    user32.GetClassNameW(h, clase, 64)
    return clase.value == "#32770" and _titulo_activo().strip().lower() in ("ejecutar", "run")


def bloqueo(accion: str, datos: dict) -> str | None:
    """Filtro de seguridad para todo lo que pide Claude (también dentro de una secuencia). Un texto en
    pantalla, un correo o una página podrían intentar dictarle órdenes: aunque lo logren, no puede abrir
    consolas ni herramientas del sistema, ni escribir en ellas, ni usar la tecla Windows (Win+R, Win+X…)."""
    if not getattr(config, "PROTEGER_SISTEMA", True):
        return None
    datos = datos or {}
    if accion == "abrir_app":
        pedido = str(datos.get("nombre", ""))
        nombres = [pedido]
        try:                                   # también el nombre real al que se resolvería ("pawer shel")
            app = buscar_app(pedido)
            if app:
                nombres += [app[0], app[1]]
        except Exception:
            pass
        for nombre in nombres:
            n = normalizar(nombre).replace("\\", " ").replace(".", " ").replace("!", " ")
            palabras = set(n.split())
            for bl in config.APPS_BLOQUEADAS:
                bl = normalizar(bl)
                if (bl in palabras) if " " not in bl else (bl in n):
                    return f"Bloqueado por seguridad: no abro {pedido} (el usuario puede abrirlo él mismo)."
    if accion == "teclas":
        partes = {p.strip().lower() for p in str(datos.get("combo", "")).split("+")}
        if partes & {"win", "windows", "lwin", "rwin", "super", "meta", "cmd"}:
            return "Bloqueado por seguridad: no uso la tecla Windows. Usa ventana(), abrir_app() o nav()."
    if accion in ("escribir", "teclas", "clic", "clic_nombre", "clic_pantalla", "arrastrar", "scroll"):
        if _proceso_activo() in {p.lower() for p in config.PROCESOS_PROTEGIDOS} or _ventana_ejecutar():
            return "Bloqueado por seguridad: no actúo en consolas ni herramientas del sistema."
    return None


def secuencia(pasos: list[dict], ver: bool = False) -> str:
    """Ejecuta varios pasos seguidos sin volver a consultar a Claude entre ellos."""
    hechos = []
    for n, p in enumerate(pasos, 1):
        a = p.get("accion")
        if al_paso:
            try:
                al_paso(describir_paso(p))
                if al_progreso and len(pasos) > 1:
                    al_progreso(n, len(pasos))
            except Exception:
                pass
        try:
            r = bloqueo(a, p)
            if r:
                hechos.append(f"{a}: {r}")
                hechos.append(f"(secuencia detenida en el paso {n} de {len(pasos)}; los siguientes NO se hicieron)")
                return "\n".join(hechos)
            if a == "abrir_app":
                r = abrir_app(p["nombre"])
            elif a == "ir_a":
                r = ir_a(p["url"], p.get("nueva_pestana", True) is not False)
            elif a == "ventana":
                r = ventana_accion(p.get("tipo", "enfocar"), p.get("nombre"))
            elif a == "nav":
                r = nav(p.get("tipo", ""))
            elif a == "pestana":
                r = ir_a_pestana(p.get("nombre", ""))
            elif a == "clic_pantalla":
                r = clic_pantalla(float(p["x"]), float(p["y"]))
            elif a == "arrastrar":
                r = arrastrar(float(p["x1"]), float(p["y1"]), float(p["x2"]), float(p["y2"]))
            elif a == "navegador":
                r = enfocar_navegador()
            elif a == "enfocar":
                r = enfocar(p["titulo"])
            elif a == "clic":
                r = clic_indice(int(p["indice"]))
            elif a == "clic_nombre":
                r = clic_nombre(p["nombre"])
            elif a == "escribir":
                r = escribir_en(int(p["indice"]), p["texto"]) if p.get("indice") is not None else escribir(p["texto"])
            elif a == "teclas":
                r = teclas(p["combo"], int(p.get("veces") or 1))
            elif a == "scroll":
                r = rueda(int(p["pasos"]))
            elif a == "esperar":
                time.sleep(min(int(p.get("ms", 300)), 3000) / 1000)
                r = "esperado"
            else:
                r = f"acción desconocida {a}"
        except Exception as e:
            r = f"error: {e}"
        hechos.append(f"{a}: {r or 'no encontrado'}")
        if r is None or str(r).startswith(("error", "No pude", "CAMBIÓ", "Bloqueado")):
            hechos.append(f"(secuencia detenida en el paso {n} de {len(pasos)}; los siguientes NO se hicieron)")
            return "\n".join(hechos)
    return "\n".join(hechos) + (pantalla_ahora() if ver else "")


def clic_nombre(nombre: str) -> str | None:
    """Clic al control cuyo nombre se parezca más. Devuelve None si no lo encuentra."""
    w = ventana_activa()
    if not _cache or w is None or _cache_titulo != w.Name:
        mapa()
    objetivo = normalizar(nombre)
    mejor, puntaje = None, 0
    for i, c in enumerate(_cache):
        try:
            n = normalizar((c.Name if isinstance(c, auto.Control) else c.CachedName) or "")
        except Exception:
            continue
        if not n:
            continue
        p = 3 if n == objetivo else 2 if n.startswith(objetivo) else 1 if objetivo in n else 0
        if p > puntaje:
            mejor, puntaje = i, p
            if p == 3:
                break
    return clic_indice(mejor) if mejor is not None else None


# ---------------------------------------------------------------- captura (para registro y como respaldo de Claude)
def captura_jpg(ancho: int = 1280, calidad: int = 60, para_claude: bool = False) -> bytes:
    import io
    from PIL import ImageGrab
    global _escala_captura
    img = ImageGrab.grab()
    escala = 1.0
    if img.width > ancho:
        escala = img.width / ancho
        img = img.resize((ancho, int(img.height * ancho / img.width)))
    if para_claude:
        _escala_captura = escala
    buf = io.BytesIO()
    img.convert("RGB").save(buf, "JPEG", quality=calidad)
    return buf.getvalue()
