"""Router instantáneo: reconoce órdenes comunes y las ejecuta sin pasar por Claude.

decidir(texto) devuelve:
  ("parar", None)          -> detener todo
  ("rapido", funcion)      -> ejecutar ya (funcion() devuelve str, o None si falló y hay que pasarla a Claude)
  ("claude", None)         -> mandar a Claude
"""
from __future__ import annotations

import re

import acciones as A
import ingles
import textos

_ART = r"(?:el|la|los|las|un|una|mi)?\s*"

# Solo si la frase ENTERA es la orden de parar ("para jugar" no detiene nada: "para" es preposición).
_STOP = r"(?:para|paralo|parale|paren|detente|deten(?:te)?|detenlo|cancela(?:lo)?|alto|stop|basta|quieto)"
# "para", "para, para", "ya para ya", "deja de jugar", "detén el juego"
PARAR = re.compile(rf"^(?:ya |no |oye )?(?:{_STOP}|deja de \w+|det[eé]n (?:el|la) \w+)"
                   rf"(?:[ ,]+(?:{_STOP}|ya|todo|por favor|eso|ahi|ahora|de jugar|el juego|ya mismo))*$")

# Nombres que el reconocedor oye mal con tu voz (sacados de tus registros). Se corrigen antes de decidir.
CORRECCIONES = [
    (r"\b(?:asume|as[ií]|as\.?)\s*(?:out|aut|sum)\b|\bte asumo\b|\bas de aser sum\b", "zoom out"),
    (r"\b(?:asume|as[ií]|as\.?)\s*(?:in|ing)\b", "zoom in"),
    (r"\b(?:cloud|claud|clau|klaud|load|loud|tlaut|laut|lout|laud|lod|clod)\b", "Claude"),
    # "ve a …" mal oído (de tus registros: "Verga YouTube", "vea el 2048", "B a GitHub", "B.A. GitHub")
    (r"^(?:verga|vea|bea|b\.?\s?a\.?|be a|vé a)\s+", "ve a "),
    (r"^(?:baha|bahá|bajá|vaja|vaha)$", "baja"),
    (r"\b(?:malay|mala[iy]|mal hay|mal ay|mal a[ií])\b", "mal ahí"),
    (r"\b(?:te hop|te hopa|dhab|gith hop|guitjab|git hab|gitjab|github)\b", "GitHub"),
    (r"\b(?:bivaldi|bibaldi|abibaldi|avivaldi|pombivaldi|bimaldi|ivaldi|valdi)\b", "Vivaldi"),
    (r"\bcierra h\b", "cierra Edge"), (r"\bminimiza h\b", "minimiza Edge"), (r"\bmaximiza h\b", "maximiza Edge"),
    (r"\bmaximis\b", "maximiza"), (r"\bminimisa\b", "minimiza"), (r"\bminimizad\b", "minimiza"),
]


def corregir(texto: str) -> str:
    texto = texto.strip().lstrip("¿¡").strip()
    for patron, cambio in CORRECCIONES:
        if patron.endswith("$") or patron.startswith("^"):
            base = texto.rstrip(".!?")
            nuevo = re.sub(patron, cambio, base, flags=re.IGNORECASE)
            if nuevo != base:
                texto = nuevo
            continue
        texto = re.sub(patron, cambio, texto, flags=re.IGNORECASE)
    return texto


# Palabras sueltas que SÍ son órdenes.
SUELTAS = {"abajo": ("scroll", -3), "baja": ("scroll", -3), "arriba": ("scroll", 3), "sube": ("scroll", 3)}
RESPUESTAS = {"si", "confirmo", "confirma", "dale", "hazlo", "claro", "correcto", "exacto", "ese", "esa", "eso",
              "ok", "okay", "perfecto", "no", "cancela"}
AFIRMATIVAS = RESPUESTAS - {"no", "cancela"}


def es_afirmativa(texto: str) -> bool:
    if textos.es_ingles():
        texto = ingles.a_espanol(texto)
    t = A.normalizar(_quitar_puntuacion(texto)).replace(",", " ").split()
    return bool(t) and len(t) <= 3 and t[0] in AFIRMATIVAS and "no" not in t

ATAJOS = {
    r"copia(?:lo|r)?": "ctrl+c", r"pega(?:lo|r)?": "ctrl+v", r"corta(?:lo|r)?": "ctrl+x",
    r"desha(?:z|cer)": "ctrl+z", r"reha(?:z|cer)": "ctrl+y", r"guarda(?:lo|r)?": "ctrl+s",
    r"selecciona(?:r)? todo": "ctrl+a",
    r"sube (?:el )?volumen": "volup", r"baja (?:el )?volumen": "voldown",
    r"silencia(?:r)?|quita (?:el )?sonido|mute": "mute",
    r"pausa|reproduce|play": "playpause", r"siguiente canci[oó]n": "next", r"canci[oó]n anterior": "prev",
    r"escritorio|muestra (?:el )?escritorio": "win+d", r"cambia(?:r)? de ventana": "alt+tab",
}

NOMBRES_TECLA = {
    "enter": "enter", "intro": "enter", "entrar": "enter", "escape": "esc", "tab": "tab", "tabulador": "tab",
    "borrar": "backspace", "retroceso": "backspace", "suprimir": "delete", "espacio": "space",
    "arriba": "up", "abajo": "down", "izquierda": "left", "derecha": "right", "inicio": "home", "fin": "end",
    "control": "ctrl", "ctrl": "ctrl", "esc": "esc", "space": "space", "backspace": "backspace", "delete": "delete",
    "up": "up", "down": "down", "left": "left", "right": "right", "home": "home", "end": "end", "mayusculas": "shift", "mayúsculas": "shift", "shift": "shift", "alt": "alt", "windows": "win",
}


def _quitar_puntuacion(s: str) -> str:
    return s.strip().strip(".!?¡¿,;:").strip()


def _a_combo(frase: str) -> str | None:
    """'control más s' -> 'ctrl+s';  'enter' -> 'enter'."""
    partes = re.split(r"\s*(?:\+|m[aá]s|y)\s*", frase.strip())
    combo = []
    for p in partes:
        p = p.strip()
        if not p:
            continue
        if p in NOMBRES_TECLA:
            combo.append(NOMBRES_TECLA[p])
        elif re.fullmatch(r"f\d{1,2}|[a-z0-9]", p):
            combo.append(p)
        else:
            return None
    return "+".join(combo) or None


_INTERROGATIVO = re.compile(r"^(?:pero |y )?(?:que|cual|cuales|cuanto|cuanta|cuantos|cuantas|como|quien|quienes|"
                            r"cuando|donde|por que|para que|es cierto|sabes si|existe|hay algun[oa]?)\b")
# Si menciona algo de la pantalla, la pregunta es sobre lo que ves: esa sí va a Claude.
_DE_PANTALLA = re.compile(r"\b(?:esto|esta|este|estos|estas|eso|esa|ese|aqui|aca|ahi|pantalla|pagina|ventana|pestana|"
                          r"correo|correos|archivo|boton|carpeta|documento|seleccion|dice|sale|veo|ves|abierto|abierta|"
                          r"tengo|mi|mis|hago|hacer|cierro|abro|pongo|activo|desactivo)\b")
_ORDEN = re.compile(r"^(?:abre|abrir|abres|cierra|cerrar|cierras|busca|buscar|buscas|ve|vas|pon|pones|haz|haces|minimiza|"
                    r"maximiza|escribe|escribes|selecciona|baja|bajas|sube|subes|copia|pega|guarda|juega|clic|dale|das|"
                    r"entra|muestra|muestras|reproduce|pausa|silencia|activa|presiona|lee|lees)\b")


def _pregunta_general(crudo: str, original: str, t: str) -> str | None:
    """"¿Qué modelos de voz sacó Nvidia?" → texto a buscar. None si es una orden o es sobre la pantalla."""
    t = re.sub(r"^(?:pero|y|oye)\s+", "", t)
    if len(t.split()) < 3 or _ORDEN.match(t) or _DE_PANTALLA.search(t):
        return None
    if not (_INTERROGATIVO.match(t) or crudo.strip().endswith("?")):
        return None
    q = re.sub(r"^(?:pero|y|oye)[\s,]+", "", original.strip(), flags=re.I)
    return q.strip(" ¿?¡!.,") or None


def decidir(texto_original: str):
    if textos.es_ingles():
        texto_original = ingles.a_espanol(texto_original)
    original = _quitar_puntuacion(corregir(texto_original))
    # Muletillas al inicio ("Ok, ahora, puedes buscar…") no cambian la orden.
    muletillas = r"^(?:por favor|oye|ahora|y|ok|okay|bueno|listo|vale|puedes|podrias|me puedes)[\s,]+"
    for _ in range(4):
        original = re.sub(muletillas, "", original, flags=re.IGNORECASE)
    t = A.normalizar(original)

    if PARAR.match(t) or PARAR.match(re.sub(r"[.!?¡¿;:]+", ",", t).strip(" ,")):
        return "parar", None

    # Tu evaluación de la orden anterior: queda marcada en el registro.
    if re.fullmatch(r"(?:ok |no )?(?:eso )?(?:estuvo |esta |salio )?(?:mal|mala)(?: hecho| ahi)?(?: \w+)?|eso no(?: era)?(?: asi)?|error|te equivocaste|no era eso|no me entendiste", t):
        return "evaluacion", "mal"
    if re.fullmatch(r"(?:ok |muy )?(?:eso )?(?:estuvo |esta |salio )?bien(?: hecho)?|perfecto|excelente|buen trabajo|asi es", t):
        return "evaluacion", "bien"
    # Corrección con instrucciones ("ok, te equivocaste, tenías que abrir el segundo"): se marca y va a Claude.
    if re.search(r"\b(te equivocaste|mala? ahi|no me entendiste|no era eso|eso no era|eso esta mal|lo hiciste mal)\b", t):
        return "evaluacion+claude", "mal"

    # Pregunta general (no sobre la pantalla): se busca en el navegador sin pasar por Claude (0 tokens).
    q = _pregunta_general(texto_original, original, t)
    if q:
        return decidir(f"busca {q} en google")

    # "En el navegador, …": trae el navegador y procesa el resto de la frase.
    m = re.match(r"^(?:en|desde) (?:el )?(?:navegador|browser|vivaldi|chrome|internet)[\s,]+(.+)$", original, re.IGNORECASE)
    if m:
        tipo, fn = decidir(m.group(1))
        if tipo == "rapido":
            return "rapido", lambda: fn() if A.enfocar_navegador() else None
        if tipo == "claude":
            return "claude", None
        return tipo, fn
    if re.fullmatch(r"(?:ve al|abre el|abre|muestra el|pasa al) navegador", t):
        return "rapido", lambda: A.enfocar("navegador")

    # Escribir: conserva mayúsculas y acentos del texto original.
    m = re.match(r"^(?:escribe|escribir|teclea)(?:\s+que)?\s+(.+)$", original, re.IGNORECASE)
    if m:
        texto = m.group(1)
        # "escribe hola mundo y presiona enter" / "… y dale enter" / "… y busca" -> texto + Enter
        fin = re.search(r"[\s,]+(?:y\s+)?(?:presiona|pulsa|dale|da|oprime)?\s*(?:a\s+)?(?:enter|intro|entrar)$|[\s,]+y\s+(?:busca|buscalo|envia|envialo|enviar)$",
                        texto, re.IGNORECASE)
        if fin:
            texto = texto[:fin.start()].strip()
            return "rapido", lambda: (A.escribir(texto), A.teclas("enter"))[1] and "Escrito y Enter"
        return "rapido", lambda: A.escribir(texto)

    # Teclas: "presiona enter", "pulsa control más s"
    m = re.match(r"^(?:presiona|pulsa|oprime|aprieta|dale)(?: (?:la )?tecla)?\s+(.+)$", t)
    if m:
        combo = _a_combo(m.group(1))
        if combo:
            return "rapido", lambda: A.teclas(combo)

    for patron, combo in ATAJOS.items():
        if re.fullmatch(patron, t):
            return "rapido", lambda c=combo: A.teclas(c)

    # --- Navegador (con clics si el navegador no acepta teclas, como Vivaldi) ---
    if re.fullmatch(r"(?:abre|abro|abrir|pon|crea)?\s*(?:otra|una nueva|una|nueva)? ?ventana(?: nueva)?(?: del navegador| de vivaldi)?", t) \
            and "ventana" in t:
        return "rapido", A.nueva_ventana
    m = re.fullmatch(r"(?:ve|vete|pasa|cambia|cambiate|regresa|vuelve)\s+(?:a|al)\s+(?:la\s+)?pestana\s+(?:de\s+|del\s+)?(.+)", t)
    if m:
        nombre = m.group(1)
        return "rapido", lambda: A.ir_a_pestana(nombre)
    NAV = {
        r"(?:abre |pon |crea )?(?:otra|una nueva|nueva|una) pestana(?: nueva)?": "nueva_pestana",
        r"(?:ve |vete |regresa |vuelve )?(?:para )?(?:atras|hacia atras|pagina anterior)|regresa|vuelve": "atras",
        r"(?:ve )?(?:para )?(?:adelante|hacia adelante|pagina siguiente)": "adelante",
        r"cierra(?:r)? (?:la |esta |esa )?pestana": "cerrar_pestana",
        r"recarga(?:r)?(?: la pagina)?|actualiza(?:r)? (?:la )?pagina": "recargar",
        r"(?:vuelve a abrir|reabre|abre de nuevo|recupera)(?: la)?(?: pestana)?(?: que (?:cerraste|se cerro|cerre))?": "reabrir_pestana",
    }
    for patron, accion in NAV.items():
        if re.fullmatch(patron, t):
            return "rapido", lambda a=accion: A.nav(a)
    # Quita "en vivaldi / en el navegador" del final: "busca gmail en vivaldi".
    t_sin_nav = re.sub(r"\s+en (?:el )?(?:navegador|vivaldi|edge|chrome|internet)$", "", t)
    orig_sin_nav = re.sub(r"\s+en (?:el )?(?:navegador|vivaldi|bivaldi|edge|chrome|internet)$", "", original, flags=re.IGNORECASE)
    # "abre mi correo", "abre youtube", "ve a gmail", "busca google" -> sitio conocido
    m = re.fullmatch(rf"(?:abre|abrir|abreme|ve a|vete a|entra a|entra en|metete a|metete en|busca|pon)\s+{_ART}(?:pagina de |sitio de )?(.+?)(?: en (?:otra|una nueva|nueva) pestana)?", t_sin_nav)
    if m and A.normalizar(m.group(1)) in A.SITIOS:
        sitio = m.group(1)
        return "rapido", lambda: A.abrir_sitio(sitio, nueva_pestana=True)
    # "busca recetas de pasta" -> búsqueda en Google en una pestaña nueva
    m = re.match(r"^(?:busca|buscar|googlea|buscame)(?: en google)?\s+(.+)$", orig_sin_nav, re.IGNORECASE)
    en_pagina = re.search(r"\b(archivo|carpeta|documento|correo|correos|mensaje|email|aplicacion|app|uno|una|alguno|"
                          r"alguna|algo|que diga|que se llame|llamado|repositorio|repo|repositorios|aqui|esta pagina|"
                          r"esta pestana|en la pagina|en la lista|en esta|en este|parecido)\b", t)
    explicito = re.search(r"\ben (?:google|internet|la web)\b", t)
    if m and (explicito or not en_pagina):
        consulta = re.sub(r"\s+en google$", "", m.group(1), flags=re.IGNORECASE)
        return "rapido", lambda: A.buscar_web(consulta)

    # --- Ventanas (sin teclado) ---  "minimiza", "maximiza vivaldi", "cierra edge", "pon vivaldi en pantalla grande"
    VENT = {"minimiza": "minimizar", "oculta": "minimizar", "esconde": "minimizar",
            "maximiza": "maximizar", "agranda": "maximizar", "restaura": "restaurar", "cierra": "cerrar"}
    m = re.fullmatch(r"(minimiza|oculta|esconde|maximiza|agranda|restaura|cierra)(?:r|la|lo|las|los)?(?:\s+(?:la |el )?(?:ventana|app|aplicacion)?(?: de)?\s*(.*))?", t)
    if m and not re.search(r"\bpestana\b", t):
        accion, nombre = VENT[m.group(1)], (m.group(2) or "").strip()
        nombre = re.sub(r"^(?:la|el|los|las|lo|esa|ese|esta|este|eso|esto)\b\s*", "", nombre).strip()
        # "cierra la…" a medias o "cierra esa": no se adivina qué ventana -> Claude con el contexto.
        if accion == "cerrar" and not nombre:
            return "claude", None
        if len(nombre.split()) <= 3 and nombre not in ("todo", "todas") and (not nombre or len(nombre) >= 3):
            return "rapido", lambda: A.ventana_accion(accion, nombre or None)
    m = re.fullmatch(r"pon(?:er)?\s+(.+?)\s+en (?:pantalla )?(?:completa|grande|maxima)", t)
    if m:
        nombre = m.group(1)
        return "rapido", lambda: A.ventana_accion("maximizar", nombre)
    if re.fullmatch(r"pantalla (?:completa|grande)", t):
        return "rapido", lambda: A.ventana_accion("maximizar")

    m = re.fullmatch(r"(?:baja|bajar|desplazate hacia abajo|scroll abajo|mas abajo)(?: mas| un poco)?(?: (\d+))?", t)
    if m:
        return "rapido", lambda: A.rueda(-3 * int(m.group(1) or 1))
    m = re.fullmatch(r"(?:sube|subir|desplazate hacia arriba|scroll arriba|mas arriba)(?: mas| un poco)?(?: (\d+))?", t)
    if m:
        return "rapido", lambda: A.rueda(3 * int(m.group(1) or 1))

    # Abrir apps: "abre el bloc de notas"
    m = re.fullmatch(rf"(?:abre|abrir|abreme|inicia|lanza|ejecuta)\s+{_ART}(?:app |aplicacion |programa )?(.+)", t)
    if m and len(m.group(1).split()) <= 4:
        app = m.group(1)
        return "rapido", lambda: A.abrir_app(app)

    # Ir a una ventana ya abierta. Si no existe, la orden pasa a Claude.
    m = re.fullmatch(rf"(?:ve a|vete a|cambia a|muestra(?:me)?|pasa a|trae)\s+{_ART}(.+)", t)
    if m and len(m.group(1).split()) <= 4:
        titulo = m.group(1)
        return "rapido", lambda: A.ventana_accion("enfocar", titulo)

    # Clic por nombre: "clic en guardar", "dale clic a aceptar", "pulsa el botón enviar"
    m = re.fullmatch(rf"(?:haz |dale |da )?(?:clic|click|clik)\s+(?:en|al|a|sobre)\s+{_ART}(?:boton |opcion |pestana |enlace )?(.+)", t) \
        or re.fullmatch(rf"(?:pulsa|presiona|toca)\s+{_ART}(?:boton|opcion|pestana|enlace)\s+(.+)", t)
    if m:
        nombre = m.group(1)
        return "rapido", lambda: A.clic_nombre(nombre)

    # Una sola palabra que no es un comando conocido ("Abre.", "Ok.", "Hola."): casi siempre ruido o
    # una frase a medias. No se le manda a Claude.
    # Jugar: "juega", "sigue jugando", "ponte a jugar 2048" -> modo juego continuo (main decide si hay 2048).
    if re.fullmatch(r"(?:ponte a |vamos a |sigue |seguir |empieza a |a )?(?:juega|jugar|jugando|juegalo|juegue)(?: (?:el |al |con |conmigo|ese|este|2048|juego|el juego|ese juego|este juego|tu|solo|sigue))*", t):
        return "juego", None

    palabras = t.replace(",", " ").split()
    # Pronombres que dependen de la conversación ("ciérrala", "ábrela", "esa"): los resuelve Claude.
    if len(palabras) <= 3 and re.search(r"(?:cierr|abr|minimiz|maximiz|borr|quit|mueve|pon)(?:ala|alo|elo|ela|alas|alos)\b", t):
        return "claude", None
    if len(palabras) == 1 and palabras[0] in SUELTAS:
        _, pasos = SUELTAS[palabras[0]]
        return "rapido", lambda: A.rueda(pasos)
    if len(palabras) <= 3 and palabras and palabras[0] in RESPUESTAS:
        return "respuesta", None          # "sí", "confirmo": main decide si Claude esperaba respuesta
    # Una sola palabra: se ignora SOLO si es ruido típico o un verbo suelto sin objeto ("Abre.").
    # Las demás ("Ciérrala", "Sigue", "Continúa") son órdenes y van a Claude.
    # Interjecciones de ruido de cualquier largo: "psss", "shhhh", "mmmm", "chsss", "ps ps".
    if palabras and len(palabras) <= 3 and all(re.fullmatch(r"(?:p|c)?[shm]{2,}|p+s+t*|h+m+", w) for w in palabras):
        return "ignorar", None
    if len(palabras) <= 1 and (not palabras or palabras[0] in IGNORABLES or len(palabras[0]) <= 2):
        return "ignorar", None
    return "claude", None


IGNORABLES = {"abre", "abrir", "busca", "buscar", "escribe", "pon", "haz", "ve", "ok", "okay", "hola", "bueno",
              "gracias", "bye", "adios", "eh", "mm", "este", "esta", "aguaron", "cuch", "a", "y", "o",
              "shh", "sh", "shhh", "chs", "chist", "pss", "ssh", "hmm", "mmm", "ah", "oh", "uh", "um"}
VELOCIDAD = {
    "acelerar": r"(?:acelera(?:r)?|mas rapido|rapido|dale mas rapido|aumenta la velocidad|mas velocidad|apurate)(?: un poco| mas)*",
    "frenar": r"(?:mas lento|despacio|mas despacio|frena|baja la velocidad|lento|tranquilo)(?: un poco| mas)*",
}


def velocidad(texto: str) -> str | None:
    """Mientras juega, cualquier frase corta que pida más o menos velocidad cuenta
    ("lo más rápido que puedas", "más más más", "más rápido, más rápido", "un poco más lento")."""
    if textos.es_ingles():
        texto = ingles.a_espanol(texto)
    t = A.normalizar(_quitar_puntuacion(texto)).replace(",", " ")
    t = re.sub(r"\s+", " ", t).strip()
    if len(t.split()) > 8:
        return None
    if re.search(r"\b(lento|despacio|frena|tranquilo|calma)\b", t):
        return "frenar"
    if re.search(r"\b(rapido|acelera\w*|apura\w*|velocidad|veloz|turbo)\b", t) or re.fullmatch(r"(?:mas\s*)+", t):
        return "acelerar"
    return None
