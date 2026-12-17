"""Idioma de la interfaz y traducción de los textos que ve el usuario (español / inglés).

El idioma sale de config.IDIOMA: "es", "en" o "auto" (el idioma de Windows; si no es español, inglés).
El código interno trabaja en español; aquí se traduce en un solo lugar lo que llega a la isla
(textos.ui) y a la consola (textos.consola), y las órdenes en inglés se pasan a la forma española
que entiende el router (ingles.py).
"""
from __future__ import annotations

import ctypes
import re

import config

_idioma: str | None = None


def idioma() -> str:
    global _idioma
    if _idioma is None:
        pedido = str(getattr(config, "IDIOMA", "auto")).lower()
        if pedido in ("es", "en"):
            _idioma = pedido
        else:
            try:
                lang = ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF   # idioma primario
                _idioma = "es" if lang == 0x0A else "en"
            except Exception:
                _idioma = "en"
    return _idioma


def es_ingles() -> bool:
    return idioma() == "en"


# --- Isla: frases completas o comienzos de frase (el resto, como nombres de botones, se conserva) -------
_UI = [
    (r"Escuchando…?", lambda m: "Listening" + ("…" if m.group(0).endswith("…") else "")),
    (r"Te escucho…", "Listening…"),
    (r"Silenciado", "Muted"),
    (r"Pensando…", "Thinking…"),
    (r"Detenido", "Stopped"),
    (r"Cancelado", "Cancelled"),
    (r"Error", "Error"),
    (r"Conectando con Claude…", "Connecting to Claude…"),
    (r"Anotado 👍", "Noted 👍"),
    (r"Anotado, lo reviso", "Noted, I'll review it"),
    (r"No sé hacer eso sin Claude", "I can't do that without Claude"),
    (r"Ya no hay nada señalado", "Nothing is pointed at anymore"),
    (r"Mirando la ventana…", "Reading the window…"),
    (r"Mirando la pantalla…", "Looking at the screen…"),
    (r"Esperando…", "Waiting…"),
    (r"Navegador", "Browser"),
    (r"En el navegador", "In the browser"),
    (r"Atrás", "Back"), (r"Adelante", "Forward"), (r"Recargando", "Reloading"),
    (r"Nueva pestaña", "New tab"), (r"Cerrando pestaña", "Closing tab"),
    (r"Ventana nueva", "New window"), (r"Minimizada", "Minimized"),
    (r"Bajando", "Scrolling down"), (r"Subiendo", "Scrolling up"),
    (r"Hecho|Listo", "Done"), (r"Arrastrado", "Dragged"),
    (r"Escrito y Enter", "Typed + Enter"), (r"Escrito", "Typed"),
    (r"No hay ventana activa", "No active window"),
    (r"No veo el tablero de 2048", "I can't see the 2048 board"),
    (r"No tengo pestañas cerradas.*", "No closed tabs to reopen"),
    (r"La ventana tardó demasiado.*", "The window took too long"),
    (r"El tablero no responde.*", "The board isn't responding"),
    (r"Bloqueado por seguridad: es un campo de contraseña.*", "Blocked: password field, type it yourself"),
    (r"Bloqueado por seguridad.*", "Blocked for safety"),
    (r"No pude.*", "Couldn't do that"),
    (r"Pausé.*", "Paused"),
]
_UI_PREFIJOS = [
    ("Abriendo ", "Opening "), ("Abrí ", "Opened "), ("Reabrí ", "Reopened "), ("Cerré ", "Closed "),
    ("Minimicé ", "Minimized "), ("Maximicé ", "Maximized "), ("Restauré ", "Restored "),
    ("Cambiando a ", "Switching to "), ("Clic en ", "Click on "), ("Clic: ", "Clicked "),
    ("Escribiendo ", "Typing "), ("Escrito en ", "Typed in "), ("Tecla ", "Key "),
    ("Buscando ", "Searching "), ("Señalado ", "Pointed at "), ("Fin del juego: ", "Game over: "),
    ("Más rápido", "Faster"), ("Más lento", "Slower"), ("Nada parecido a ", "Nothing like "),
    ("Parecidos a ", "Similar to "), ("Paso ", "Step "), ("Jugando", "Playing"),
    ("Minimizar ", "Minimize "), ("Maximizar ", "Maximize "), ("Restaurar ", "Restore "),
    ("Cerrar ", "Close "), ("Enfocar ", "Focus "), ("En ", "In "),
]
_UI_PALABRAS = [(r"\bpuntos\b", "points"), (r"\bmovimientos\b", "moves"), (r"\bventana\b", "window"),
                (r"\b(\d+) de (\d+)\b", r"\1 of \2")]

BOTONES = {"Silenciar": "Mute", "Activar": "Unmute", "Detener": "Stop", "Sí": "Yes", "No": "No"}


def ui(texto: str | None) -> str | None:
    """Traduce un texto de la isla. Las respuestas de Claude ya vienen en el idioma correcto."""
    if not texto or not es_ingles():
        return texto
    for patron, cambio in _UI:
        m = re.fullmatch(patron, texto)
        if m:
            return cambio(m) if callable(cambio) else cambio
    for es, en in _UI_PREFIJOS:
        if texto.startswith(es):
            texto = en + texto[len(es):]
            break
    for patron, cambio in _UI_PALABRAS:
        texto = re.sub(patron, cambio, texto)
    return texto


def boton(texto: str) -> str:
    return BOTONES.get(texto, texto) if es_ingles() else texto


# --- Consola: fragmentos -------------------------------------------------------------------------------
_CONSOLA = [
    ("Registro de esta sesión:", "Session log:"),
    ("Cargando voz a texto en", "Loading speech-to-text on"),
    ("(la primera vez descarga el modelo)", "(downloads the model the first time)"),
    ("listo en", "ready in"), ("Voz:", "Speech:"), ("(en vivo)", "(live)"),
    ('Escuchando. "para" detiene; "eso estuvo mal" marca un error. ',
     'Listening. "stop" stops; "that was wrong" flags an error. '),
    ("Ctrl+Alt+M silencia, Ctrl+Alt+P detiene, ✕ en la píldora cierra.",
     "Ctrl+Alt+M mutes, Ctrl+Alt+P stops, ✕ on the pill closes."),
    ("Escribe órdenes (Enter para enviar). 'salir' para terminar.", "Type commands (Enter to send). 'exit' to quit."),
    ("Cerrando desde la píldora…", "Closing from the pill…"),
    ("(ignorado: una sola palabra, probablemente ruido o frase a medias)",
     "(ignored: a single word, probably noise or an unfinished sentence)"),
    ("evaluación de la orden anterior:", "rating of the previous order:"),
    ("(no es un comando rápido y Claude está apagado)", "(not a quick command and Claude is off)"),
    ("(no lo resolví directo, se lo paso a Claude)", "(not a quick command, sending it to Claude)"),
    ("(aprendí la página", "(learned the page"), ("(a medias, esperando)", "(unfinished, waiting)"),
    ("(unida tras pausa)", "(joined after a pause)"), ("(quedó a medias)", "(left unfinished)"),
    ("juego detenido", "game stopped"), ("jugando 2048 (di", "playing 2048 (say"),
    ('"acelera", "más lento" o "para"', '"faster", "slower" or "stop"'),
    ("órdenes canceladas", "orders cancelled"), ("■ detenido", "■ stopped"),
    ("micrófono silenciado", "mic muted"), ("micrófono activo", "mic on"),
    ("(botón Sí)", "(Yes button)"), ("(botón No: cancelado)", "(No button: cancelled)"),
    ("en fila (hay", "queued ("), (" antes)", " ahead)"), ("Adiós.", "Bye."),
]


def consola(msg: str) -> str:
    if not es_ingles():
        return msg
    for es, en in _CONSOLA:
        msg = msg.replace(es, en)
    return msg


PISTA_EN = ("GitHub, YouTube, Gmail, Claude, Chrome, Edge, Word, Excel, tab, window, go to, scroll down, "
            "scroll up, close it, zoom in, zoom out, full screen, menu.")
