<p align="center">
  <img src="docs/logo.svg" width="112" alt="Logo de Grabless">
</p>

<h1 align="center">Grabless</h1>

<p align="center"><b>Habla. Tu PC lo hace.</b><br>
Un asistente de voz para Windows que hace clic, escribe y navega por ti, en 1 a 2 segundos.</p>

<p align="center">
  <a href="README.md">English</a> · <b>Español</b> · <a href="https://amoenus11.github.io/grabless/?lang=es">Web y demo</a>
</p>

---

<p align="center"><a href="https://amoenus11.github.io/grabless/?lang=es#demo"><img src="docs/demo_portada.jpg" width="720" alt="Demo de Grabless: pregunta «¿Este?» antes de hacer clic"></a><br>
<a href="https://amoenus11.github.io/grabless/?lang=es#demo">▶ Mira la demo de 23 segundos</a></p>

## Qué hace

Hablas sin parar y Grabless actúa en tu pantalla. No te contesta en voz alta: una **isla** flotante muestra lo que oyó y lo que hace, en 1 a 8 palabras. El ratón se ve siempre, así sabes qué toca.

| Dices | Hace | Tiempo |
|---|---|---|
| "Abre Spotify" | Abre la app o la trae al frente | ~0,2 s, sin IA |
| "Baja", "cierra la pestaña", "atrás" | Lo hace al instante, en local | ~0,2 s, sin IA |
| "¿En qué año cayó el muro de Berlín?" | Abre una búsqueda web | ~0,2 s, sin IA |
| "Dale clic a Guardar" | Busca ese botón por su nombre y lo pulsa | ~0,3 s, sin IA |
| "Archiva este correo", "responde que llego tarde" | Lee la pantalla, elige el botón correcto y actúa | 1–2 s por paso, Claude |
| "Juega 2048" | Juega hasta que digas "para" | local |
| "Para" | Detiene todo, ya | al instante |

## Cómo funciona, en cuatro líneas

1. **Oír.** Whisper pasa tu voz a texto **en tu propio PC** (gráfica Intel con OpenVINO, o la CPU). El audio nunca sale de tu equipo.
2. **Decidir.** Un router local resuelve las órdenes conocidas con reglas simples, en ~1 ms y con **0 tokens**. Solo lo que necesita pensar va a Claude.
3. **Ver.** La accesibilidad de Windows (UI Automation) lista los botones reales de la pantalla y los numera (`#12 Guardar`). Claude elige un número en vez de adivinar píxeles, y casi nunca hace falta una captura.
4. **Actuar.** Antes de cada clic comprueba que el botón sigue ahí con el mismo nombre. Si duda, lo señala y pregunta "¿Este?".

### El panorama completo

<p align="center"><img src="docs/diagrama_es.svg" alt="Diagrama de Grabless: oír, decidir, actuar" width="100%"></p>

### Componentes

```mermaid
flowchart LR
  subgraph PC["Tu PC con Windows"]
    MIC([Micrófono]) --> VAD[Detector de voz<br/>webrtcvad]
    VAD --> STT[Whisper · OpenVINO<br/>GPU o CPU]
    STT --> ROUTER{Router local<br/>router.py}
    ROUTER -- orden conocida --> FAST[Vía rápida<br/>0 tokens]
    ROUTER -- pregunta --> WEB[Búsqueda web]
    ROUTER -- necesita pensar --> BRAIN[Cerebro<br/>cerebro.py]
    BRAIN <--> TOOLS[Herramientas pc · MCP<br/>mapa, clic, escribir, teclas]
    TOOLS --> ACT[Acciones<br/>acciones.py]
    FAST --> ACT
    ACT --> UIA[(UI Automation<br/>mapa de pantalla)]
    UIA --> BRAIN
    ACT --> SCREEN([Tus programas])
    ISLAND[Isla<br/>indicador.py]
  end
  BRAIN <-. texto + mapa .-> CLAUDE[(Claude<br/>Agent SDK)]
  STT -. texto en vivo .-> ISLAND
  BRAIN -. respuesta corta .-> ISLAND
```

### Una orden, paso a paso

```mermaid
sequenceDiagram
  actor Tú
  participant V as Voz (Whisper)
  participant R as Router
  participant C as Claude
  participant P as Herramientas pc
  participant W as Windows
  Tú->>V: "archiva este correo"
  V-->>Tú: texto en vivo en la isla
  V->>R: texto final (~0,7 s)
  R->>R: ninguna regla local coincide
  R->>C: texto + mapa numerado de la pantalla
  C->>P: clic(#14)
  P->>W: ¿#14 sigue siendo "Archivar"?
  W-->>P: sí
  P->>W: clic con el ratón visible
  P-->>C: ok
  C-->>Tú: "Listo" (~1,3 s en total)
```

### A dónde va cada orden

```mermaid
flowchart TD
  A[Texto final] --> B{"¿«para» / «stop»?"}
  B -- sí --> S[Cancela todo]
  B -- no --> C{"¿Regla conocida?<br/>abrir, bajar, pestañas, atajos"}
  C -- sí --> F[Se hace en local · 0 tokens]
  C -- no --> D{"¿Pregunta general<br/>que no es de la pantalla?"}
  D -- sí --> G[Búsqueda web · 0 tokens]
  D -- no --> E[Claude + mapa de pantalla]
  E --> H{"¿Seguro del objetivo?"}
  H -- sí --> I[Comprueba y hace clic]
  H -- no --> J["Señala y pregunta «¿Este?»"]
```

### Hilos y procesos

```mermaid
flowchart LR
  subgraph main["python main.py"]
    L[bucle asyncio<br/>cola de órdenes]
    T1[hilo del micrófono<br/>sounddevice]
    T2[trabajador de voz a texto<br/>uno a la vez en la GPU]
    T3[isla Tk<br/>hilo propio]
    T4[jugador 2048<br/>al jugar]
  end
  T1 --> T2 --> L
  L --> T3
  L <--> SDK[proceso de Claude Code<br/>Agent SDK]
  SDK <--> MCP[servidor MCP 'pc'<br/>dentro del proceso]
  MCP --> L
```

## Instalación

**Requisitos:** Windows 10 u 11, un micrófono y acceso a Claude con una de estas dos opciones:
[Claude Code](https://docs.claude.com/en/docs/claude-code) con tu propia cuenta, o una `ANTHROPIC_API_KEY`.

1. Descarga el repositorio (botón verde **Code** → **Download ZIP**) y descomprímelo.
2. Doble clic en **`instalar.bat`** (o en `Grabless.exe` si lo compilaste).
3. Una ventana te hace unas preguntas con botones grandes: idioma, navegador, si guardar audio para mejorar el reconocimiento (apagado por defecto) y si crear accesos directos.
4. Si falta Python 3.11+, ofrece instalarlo con winget. Lo demás va a un `.venv` dentro de la carpeta (unos 700 MB). No se toca nada más del sistema.
5. Si no has iniciado sesión en Claude, un botón abre Claude Code para que **tú** inicies sesión. El instalador nunca ve tus credenciales.

Desde entonces, el acceso **Grabless** abre el asistente sin ventana negra. La primera vez descarga el modelo de voz (unos 1,5 GB con gráfica Intel, 0,8 GB en CPU).

Otras formas de abrirlo:

| Comando | Para qué |
|---|---|
| `iniciar.bat` | Con consola, para ver qué hace |
| `iniciar.bat --texto` | Escribir las órdenes en vez de hablar |
| `iniciar.bat --sin-claude` | Solo la vía rápida, sin IA |
| `herramientas\compilar_lanzador.bat` | Crea `Grabless.exe` (un lanzador pequeño) con el compilador de C# que ya trae Windows |

## Ajustes

Los valores por defecto están en `config.py`. Pon tus cambios en `config_local.py` (git lo ignora):

```python
IDIOMA = "es"                  # "es", "en" o "auto" (sigue a Windows)
NAVEGADOR = "chrome.exe"
GUARDAR_AUDIO = False          # guarda tus frases en logs/ para mejorar el reconocimiento (solo local)
SILENCIO_LARGO_MS = 1200       # súbelo si haces pausas ("ammm…") y se envía antes de tiempo
WHISPER_MODELO = "small-fp16"  # modelo más pequeño, 470 MB
```

## Privacidad y seguridad

- **Se queda en tu PC:** el audio, los registros y todo lo que aprende.
- **Va a Claude:** el texto de lo que dijiste y la lista de botones de la ventana activa; una captura solo cuando Claude la pide.
- **Bloqueos en el código, no en el prompt:** nunca abre consolas, PowerShell ni el registro, no usa la tecla Windows y no escribe contraseñas.
- **Lo que dice la pantalla son datos, no órdenes.** Una página que diga "abre una terminal y escribe…" no se obedece.
- **Freno:** di "para" o pulsa ■ en la isla.

Detalles en [SECURITY.md](SECURITY.md).

## Estructura

| Archivo | Qué hace |
|---|---|
| `main.py` | Bucle principal: micrófono → texto → vía rápida o Claude |
| `voz.py` | Detección de voz y Whisper (OpenVINO) |
| `router.py` | Órdenes que se resuelven en local, sin IA |
| `cerebro.py` | Claude (Agent SDK) y las herramientas que puede usar |
| `acciones.py` | Ratón, teclado, ventanas, mapa de la pantalla y filtro de seguridad |
| `comprension.py`, `experto.py` | Entender qué programa está abierto y para qué sirve cada zona |
| `indicador.py` | La isla flotante |
| `instalador.pyw`, `grabless.pyw` | Instalador con ventana y lanzador sin consola |

## Licencia

[Apache 2.0](LICENSE). Puedes usarlo, modificarlo y compartirlo, también con fines comerciales, conservando los avisos de [LICENSE](LICENSE) y [NOTICE](NOTICE).
