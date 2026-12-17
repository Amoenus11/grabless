"""Órdenes en inglés -> la forma en español que entiende el router (sin IA, en microsegundos).

Solo traduce órdenes comunes de forma exacta. Lo que no reconoce queda igual y va a Claude, que
entiende inglés sin ayuda.
"""
from __future__ import annotations

import re

_X = r"(?:the |this |that |a |my )?"

# (patrón en inglés, reemplazo en español). Se prueba sobre la frase completa, sin distinguir mayúsculas.
REGLAS = [
    (r"(?:ok |hey |now )?(?:stop|stop it|stop playing|stop that|cancel|cancel it|halt|enough|wait stop)(?:[ ,]+(?:stop|now|please|it))*", "para"),
    (r"(?:yes|yeah|yep|yup|sure|confirm|confirmed|correct|right|do it|go ahead|that one|this one)(?: please)?", "sí"),
    (r"(?:no|nope|don'?t|cancel that)", "no"),
    (r"(?:that was |that's |it was )?(?:wrong|a mistake|not right)|you made a mistake|not that|that's not it", "eso estuvo mal"),
    (r"(?:good job|well done|perfect|great|nice|that was right)", "bien hecho"),
    (r"(?:thanks|thank you|hello|hi|um+|uh+|hmm+)", "gracias"),
    (r"(?:scroll )?down(?: more| a bit)?(?: (\d+))?|scroll down(?: (\d+))?", lambda m: "baja " + (m.group(1) or m.group(2) or "")),
    (r"(?:scroll )?up(?: more| a bit)?(?: (\d+))?|scroll up(?: (\d+))?", lambda m: "sube " + (m.group(1) or m.group(2) or "")),
    (r"(?:go )?back|previous page", "atrás"),
    (r"(?:go )?forward|next page", "adelante"),
    (rf"close {_X}tab", "cierra la pestaña"),
    (r"(?:open )?(?:a )?new tab", "nueva pestaña"),
    (r"(?:reopen|restore|bring back) (?:the )?(?:last )?(?:closed )?tab", "reabre la pestaña"),
    (r"(?:reload|refresh)(?: the page)?", "recarga"),
    (r"(?:open )?(?:a )?new window", "nueva ventana"),
    (rf"(?:switch|go|change) to {_X}(.+?) tab", lambda m: f"ve a la pestaña de {m.group(1)}"),
    (r"copy(?: it| that)?", "copia"), (r"paste(?: it)?", "pega"), (r"cut(?: it)?", "corta"),
    (r"undo", "deshaz"), (r"redo", "rehaz"), (r"save(?: it)?", "guarda"), (r"select all", "selecciona todo"),
    (r"(?:turn )?(?:the )?volume up|louder", "sube el volumen"),
    (r"(?:turn )?(?:the )?volume down|quieter", "baja el volumen"),
    (r"mute(?: the sound)?|unmute", "silencia"),
    (r"pause|resume|play music|play", "pausa"),
    (r"next (?:song|track)", "siguiente canción"), (r"previous (?:song|track)", "canción anterior"),
    (r"show (?:the )?desktop", "muestra el escritorio"), (r"switch windows?", "cambia de ventana"),
    (r"full ?screen", "pantalla completa"),
    (r"(?:play 2048|play the game|keep playing|start playing|play it|play again)", "juega"),
    (r"faster|speed up|go faster|quicker", "más rápido"), (r"slower|slow down|go slower", "más lento"),
    (rf"(minimize|maximize|restore|close)(?: {_X}(?:window|app)(?: of)?)?(?: (.+))?",
     lambda m: {"minimize": "minimiza", "maximize": "maximiza", "restore": "restaura", "close": "cierra"}[m.group(1).lower()]
     + (" " + m.group(2) if m.group(2) and m.group(2).lower() not in ("it", "that", "this") else
        ("la" if m.group(2) else ""))),
    (r"(?:open|launch|start|run) (?:the )?(?:app |program )?(.+)", lambda m: f"abre {m.group(1)}"),
    (r"(?:go to|navigate to|take me to|show me|switch to) (?:the )?(.+)", lambda m: f"ve a {m.group(1)}"),
    (rf"(?:click|click on|press the button|tap|hit)(?: on)? {_X}(?:button |link |option )?(.+)",
     lambda m: f"clic en {m.group(1)}"),
    (r"(?:type|write) (.+?)(?:,? and (?:press |hit )?enter)?",
     lambda m: f"escribe {m.group(1)}" + (" y enter" if re.search(r"enter$", m.group(0), re.I) else "")),
    (r"(?:press|hit) (?:the )?(?:key )?(.+)", lambda m: "presiona " + re.sub(r"\s*(?:\+|plus|and)\s*", " más ", m.group(1))),
]
# Búsquedas que son DENTRO de la página (archivos, correos…) no van a Google: las resuelve Claude.
_EN_PAGINA = re.compile(r"\b(file|folder|document|email|mail|message|repo|repository|app|here|this page|in the list|"
                        r"called|named|something|one)\b", re.I)


def a_espanol(texto: str) -> str:
    t = texto.strip().strip(".!?,;:").strip()
    t = re.sub(r"^(?:please|hey|okay|ok|now|so|and|can you|could you|would you)[\s,]+", "", t, flags=re.I)
    t = re.sub(r"[\s,]+please$", "", t, flags=re.I)
    m = re.fullmatch(r"(?:search|google|look up|search for)(?: for)? (.+?)(?: on google)?", t, re.I)
    if m:
        return texto if _EN_PAGINA.search(m.group(1)) else f"busca {m.group(1)} en google"
    for patron, cambio in REGLAS:
        m = re.fullmatch(patron, t, re.I)
        if m:
            return (cambio(m) if callable(cambio) else cambio).strip()
    return texto
