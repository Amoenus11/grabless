"""Ajustes del asistente. Cambia aquí sin tocar el resto del código."""

# --- Voz -------------------------------------------------------------------
# Modelo de Whisper (repositorio OpenVINO/whisper-<MODELO>-ov). Medido con 25 audios reales en la GPU:
#   "large-v3-turbo-int8": mediana 213 ms, máx 345 ms, el que mejor entendió  <- usado
#   "small-fp16": 166 / 460 ms, se equivoca mucho ("Abre el balde" por "Abre Vivaldi")
#   "medium-int8": 337 / 923 ms
# Compara otros con:  python comparar_stt.py
#
# Segunda medición (12 audios mal entendidos):
#   turbo: ~1/12 bien, 214 ms · turbo + pista: ~4/12, 216 ms · large-v3 + pista: ~9/12, 476 ms  <- final
# El texto DEFINITIVO usa large-v3 con una pista de vocabulario; el texto EN VIVO usa turbo (rápido).
# "auto": con gráfica Intel (Arc/Iris) usa large-v3 (1,5 GB) para el texto final; sin ella, turbo (0,8 GB) en CPU.
# El modelo se descarga solo la primera vez en modelos/. Opciones: "base-fp16" (150 MB, rápido pero entiende
# peor), "small-fp16" (470 MB), "large-v3-turbo-int8" (790 MB), "large-v3-int8" (1,5 GB).
WHISPER_MODELO = "auto"
WHISPER_MODELO_VIVO = "auto"
WHISPER_DISPOSITIVO = "AUTO"     # "AUTO", "GPU", "NPU" o "CPU"
# Palabras que dices seguido y el reconocedor confundía. Se suman los nombres que hay en pantalla.
PISTA_BASE = "GitHub, YouTube, Gmail, Vivaldi, Claude, Edge, Word, pestaña, ventana, ve a, baja, sube, ciérrala, zoom, acercar, alejar, lienzo, pantalla completa, menú."
WHISPER_HILOS = 6            # solo para CPU
IDIOMA = "auto"             # "es", "en" o "auto" (idioma de Windows): voz, isla, consola y respuestas

# Cuánto silencio (ms) indica que terminaste de hablar. Con 300 ms te cortaba mientras pensabas.
SILENCIO_MS = 700
# En frases largas (más de FRASE_LARGA_S de voz) se pausa para pensar ("ammm…"): se espera más silencio.
SILENCIO_LARGO_MS = 1200
FRASE_LARGA_S = 1.8
# Tras una frase larga que va a Claude, margen extra por si retomas; si vuelves a hablar, se une todo.
MARGEN_FRASE_LARGA_S = 1.0
# Si la frase queda "a medias" ("abre…", "busca el…", "y luego…"), espera hasta esto por si sigues.
ESPERA_FRASE_INCOMPLETA_S = 2.0
PARCIAL_MS = 500             # cada cuánto se transcribe en vivo mientras hablas
AGRESIVIDAD_VAD = 3          # 0-3: 3 ignora más ruido de fondo (abanico)
MIN_VOZ_MS = 350             # ignora sonidos más cortos que esto
MAX_FRASE_S = 20

# Palabra de activación opcional. Vacía = obedece todo lo que oiga.
# Ejemplo: ["oye pc", "computadora"] -> solo actúa si la frase empieza así.
PALABRAS_ACTIVACION: list[str] = []

# --- Claude ----------------------------------------------------------------
# En tus registros Sonnet respondió antes que Haiku (1,1 s vs 1,6 s a la primera acción) y entiende
# mucho mejor los programas: queda para todo.
MODELO_RAPIDO = "sonnet"
# Órdenes que piden entender el programa (buscar, revisar, configurar, frases largas) van a un modelo
# más capaz. "" = siempre el rápido.
MODELO_EXPERTO = "sonnet"      # usa tu suscripción a través de Claude Code
# Fichas: la primera vez que te quedas en una página/programa, Claude escribe (en segundo plano, una sola vez)
# para qué sirve, qué hay en cada zona y cómo se hacen las tareas comunes. Quedan en conocimiento/fichas/.
FICHAS_AUTOMATICAS = True
FICHA_TRAS_S = 4             # segundos en la página antes de aprenderla (no gasta en páginas de paso)
MODELO_FICHAS = "sonnet"
MAX_TURNOS_POR_ORDEN = 12
REINICIAR_CADA = 8           # órdenes antes de limpiar la conversación (en segundo plano): el contexto no crece y gasta menos
MAX_PALABRAS_RESPUESTA = 8

# --- Pantalla, mouse y navegador --------------------------------------------
MAX_CONTROLES = 200          # controles que se leen de la ventana activa
MAX_CONTROLES_PROMPT = 70    # cuántos llegan a Claude: primero los que coinciden con tu orden (menos tokens)
RELEER_PANTALLA_S = 2.5      # la lectura anticipada se refresca cada tanto aunque no cambies de ventana
MOUSE_MS = 220               # cuánto tarda el mouse en deslizarse hasta el objetivo (para que lo sigas)
PAUSA_ANTES_CLIC_MS = 60     # pequeña pausa sobre el objetivo antes del clic
NAVEGADOR = "vivaldi.exe"    # navegador preferido
# Navegadores que ignoran las teclas simuladas (comprobado en tu PC): se manejan con clics, abriendo
# direcciones por línea de comandos y escribiendo directamente en los campos.
SIN_TECLADO = {"vivaldi.exe"}
MAX_MAPA_S = 1.5             # si leer una ventana tarda más (Word llegó a 8,6 s), se corta

# --- Indicador en pantalla --------------------------------------------------
MOSTRAR_INDICADOR = True
TITULO_INDICADOR = "Asistente"

# --- Registro para evaluar ---------------------------------------------------
GUARDAR_AUDIO = False        # guarda cada frase (wav) en logs/ para revisar qué entendió (solo local)
GUARDAR_CAPTURAS = False     # captura de pantalla antes/después de cada orden en logs/ (solo local)

# --- Protección del sistema ---------------------------------------------------
# Lo que Claude NO puede hacer aunque se lo pida un texto en pantalla (inyección de instrucciones):
# abrir consolas o herramientas de sistema, escribir o pulsar teclas en ellas, ni usar la tecla Windows.
PROTEGER_SISTEMA = True
APPS_BLOQUEADAS = ["cmd", "simbolo del sistema", "command prompt", "powershell", "pwsh", "terminal",
                   "regedit", "editor del registro", "registry", "wsl", "bash", "ubuntu", "git bash", "mmc",
                   "gpedit", "directiva", "msconfig", "servicios", "services", "programador de tareas",
                   "task scheduler", "ejecutar", "run", "administracion de equipos", "computer management"]
PROCESOS_PROTEGIDOS = ["cmd.exe", "powershell.exe", "pwsh.exe", "windowsterminal.exe", "openconsole.exe",
                       "conhost.exe", "wsl.exe", "bash.exe", "mintty.exe", "regedit.exe", "mmc.exe",
                       "wt.exe", "taskmgr.exe"]

# Ajustes propios que no se suben al repositorio (config_local.py está en .gitignore).
try:
    from config_local import *  # noqa: F401,F403
except ImportError:
    pass
