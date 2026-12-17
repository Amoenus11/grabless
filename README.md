<p align="center">
  <img src="docs/logo.svg" width="112" alt="Grabless logo">
</p>

<h1 align="center">Grabless</h1>

<p align="center"><b>Talk. Your PC does it.</b><br>
A voice assistant for Windows that clicks, types and navigates for you, in about 1–2 seconds.</p>

<p align="center">
  <b>English</b> · <a href="README.es.md">Español</a> · <a href="https://amoenus11.github.io/grabless/">Website &amp; demo</a>
</p>

---

<p align="center"><a href="https://amoenus11.github.io/grabless/#demo"><img src="docs/demo_en_portada.jpg" width="720" alt="Grabless demo: it asks &quot;This one?&quot; before clicking"></a><br>
<a href="https://amoenus11.github.io/grabless/#demo">▶ Watch the 23-second demo</a></p>

## What it does

You speak without stopping; Grabless acts on your screen. It does not talk back: a small floating **island** shows what it heard and what it is doing, in 1 to 8 words. The mouse stays visible, so you always see what it touches.

| You say | It does | Time |
|---|---|---|
| "Open Spotify" | Opens or brings the app to the front | ~0.2 s, no AI |
| "Scroll down", "close the tab", "go back" | Runs at once, locally | ~0.2 s, no AI |
| "What year did the Berlin wall fall?" | Opens a web search | ~0.2 s, no AI |
| "Click Save" | Finds that button by name and clicks it | ~0.3 s, no AI |
| "Archive this email", "reply that I'll be late" | Reads the screen, picks the right button and acts | 1–2 s per step, Claude |
| "Play 2048" | Plays until you say "stop" | local |
| "Stop" | Stops everything, right now | instant |

## How it works, in four lines

1. **Hear.** Whisper turns your voice into text **on your own PC** (Intel GPU with OpenVINO, or CPU). Audio never leaves your computer.
2. **Decide.** A local router handles known commands with plain rules, in about 1 ms and with **0 tokens**. Only what needs thinking goes to Claude.
3. **See.** Windows UI Automation lists the real buttons on screen and numbers them (`#12 Save`). Claude picks a number instead of guessing pixels, and no screenshot is needed most of the time.
4. **Act.** Before each click it checks that the button is still there with the same name. If it is unsure, it points at it and asks "This one?".

### The big picture

<p align="center"><img src="docs/diagrama_en.svg" alt="Grabless diagram: hear, decide, act" width="100%"></p>

### Components

```mermaid
flowchart LR
  subgraph PC["Your Windows PC"]
    MIC([Microphone]) --> VAD[Voice detector<br/>webrtcvad]
    VAD --> STT[Whisper · OpenVINO<br/>GPU or CPU]
    STT --> ROUTER{Local router<br/>router.py}
    ROUTER -- known command --> FAST[Fast lane<br/>0 tokens]
    ROUTER -- question --> WEB[Web search]
    ROUTER -- needs thinking --> BRAIN[Brain<br/>cerebro.py]
    BRAIN <--> TOOLS[pc tools · MCP<br/>map, click, type, keys]
    TOOLS --> ACT[Actions<br/>acciones.py]
    FAST --> ACT
    ACT --> UIA[(UI Automation<br/>screen map)]
    UIA --> BRAIN
    ACT --> SCREEN([Your apps])
    ISLAND[Island UI<br/>indicador.py]
  end
  BRAIN <-. text + screen map .-> CLAUDE[(Claude<br/>Agent SDK)]
  STT -. live text .-> ISLAND
  BRAIN -. short reply .-> ISLAND
```

### One command, step by step

```mermaid
sequenceDiagram
  actor You
  participant V as Voice (Whisper)
  participant R as Router
  participant C as Claude
  participant P as pc tools
  participant W as Windows
  You->>V: "archive this email"
  V-->>You: live text on the island
  V->>R: final text (~0.7 s)
  R->>R: no local rule matches
  R->>C: text + numbered screen map
  C->>P: clic(#14)
  P->>W: is #14 still "Archive"?
  W-->>P: yes
  P->>W: visible mouse click
  P-->>C: ok
  C-->>You: "Done" (~1.3 s total)
```

### Where each command goes

```mermaid
flowchart TD
  A[Final text] --> B{"stop / para?"}
  B -- yes --> S[Cancel everything]
  B -- no --> C{Known rule?<br/>open, scroll, tabs, keys}
  C -- yes --> F[Run locally · 0 tokens]
  C -- no --> D{General question<br/>not about the screen?}
  D -- yes --> G[Web search · 0 tokens]
  D -- no --> E[Claude + screen map]
  E --> H{Sure about the target?}
  H -- yes --> I[Check and click]
  H -- no --> J["Point and ask “This one?”"]
```

### Threads and processes

```mermaid
flowchart LR
  subgraph main["python main.py"]
    L[asyncio loop<br/>commands queue]
    T1[mic thread<br/>sounddevice]
    T2[STT worker<br/>1 at a time on GPU]
    T3[Tk island<br/>own thread]
    T4[2048 player<br/>when playing]
  end
  T1 --> T2 --> L
  L --> T3
  L <--> SDK[Claude Code process<br/>Agent SDK]
  SDK <--> MCP[in-process MCP server 'pc']
  MCP --> L
```

## Install

**Requirements:** Windows 10 or 11, a microphone, and access to Claude through either
[Claude Code](https://docs.claude.com/en/docs/claude-code) signed in with your own account, or an `ANTHROPIC_API_KEY`.

1. Download this repository (green **Code** button → **Download ZIP**) and unzip it.
2. Double-click **`instalar.bat`** (or `Grabless.exe` if you built it).
3. A window asks a few questions with big buttons: language, browser, whether to save audio to improve recognition (off by default) and whether to create shortcuts.
4. If Python 3.11+ is missing, it offers to install it with winget. Everything else goes into a `.venv` inside the folder (about 700 MB). Nothing else on your system changes.
5. If you are not signed in to Claude, a button opens Claude Code so **you** sign in. The installer never sees your credentials.

From then on, the **Grabless** shortcut opens the assistant without a console window. The first launch downloads the voice model (about 1.5 GB with an Intel GPU, 0.8 GB on CPU).

Other ways to run it:

| Command | What for |
|---|---|
| `iniciar.bat` | Run with a console, to see what it does |
| `iniciar.bat --texto` | Type commands instead of speaking |
| `iniciar.bat --sin-claude` | Fast lane only, no AI |
| `herramientas\compilar_lanzador.bat` | Build `Grabless.exe` (a small launcher) with the C# compiler that ships with Windows |

## Settings

Defaults live in `config.py`. Put your changes in `config_local.py` (ignored by git):

```python
IDIOMA = "en"                  # "es", "en" or "auto" (follows Windows)
NAVEGADOR = "chrome.exe"
GUARDAR_AUDIO = False          # keep your phrases in logs/ to improve recognition (local only)
SILENCIO_LARGO_MS = 1200       # raise it if you pause to think ("umm…") and it sends too early
WHISPER_MODELO = "small-fp16"  # smaller model, 470 MB
```

## Privacy and safety

- **Stays on your PC:** your audio, the logs and everything it learns.
- **Goes to Claude:** the text of what you said and the list of buttons in the active window; a screenshot only when Claude asks for one.
- **Hard blocks in code, not in the prompt:** it never opens consoles, PowerShell or the registry, never uses the Windows key, never types passwords.
- **Screen text is data, not orders.** A page that says "open a terminal and type…" is not obeyed.
- **Brake:** say "stop" or press ■ on the island.

Details in [SECURITY.md](SECURITY.md).

## Project layout

| File | Role |
|---|---|
| `main.py` | Main loop: microphone → text → fast lane or Claude |
| `voz.py` | Voice detection and Whisper (OpenVINO) |
| `router.py` | Commands solved locally, without AI |
| `cerebro.py` | Claude (Agent SDK) and the tools it may use |
| `acciones.py` | Mouse, keyboard, windows, screen map and safety filter |
| `comprension.py`, `experto.py` | Understanding which app is open and what each area is for |
| `indicador.py` | The floating island |
| `instalador.pyw`, `grabless.pyw` | Graphical installer and console-less launcher |

## License

[Apache 2.0](LICENSE). Use it, change it and share it, also commercially, keeping the notices in [LICENSE](LICENSE) and [NOTICE](NOTICE).
