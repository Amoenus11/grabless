"""Instalador con ventana de Grabless. Solo usa la biblioteca estándar de Python (tkinter), así funciona
antes de instalar nada. Pregunta con botones, instala las dependencias en .venv, escribe config_local.py
y crea los accesos directos. Nunca pide ni toca contraseñas: el inicio de sesión de Claude lo hace el usuario."""
import locale
import os
import queue
import subprocess
import sys
import threading
import tkinter as tk
import tkinter.font as tkfont
import winreg
from tkinter import ttk

RAIZ = os.path.dirname(os.path.abspath(__file__))
VENV = os.path.join(RAIZ, ".venv")
PY_VENV = os.path.join(VENV, "Scripts", "python.exe")
SIN_VENTANA = 0x08000000   # CREATE_NO_WINDOW

EN = not (locale.getlocale()[0] or "").lower().startswith(("es", "spanish"))
T = {
    "titulo": ("Instalar Grabless", "Install Grabless"),
    "hola": ("Habla. Tu PC lo hace.", "Talk. Your PC does it."),
    "intro": ("Unas pocas preguntas y listo. Todo se puede cambiar después en config_local.py.",
              "A few questions and you're done. Everything can be changed later in config_local.py."),
    "idioma": ("¿En qué idioma vas a hablar?", "Which language will you speak?"),
    "auto": ("Detectar solo", "Detect automatically"),
    "navegador": ("Tu navegador principal", "Your main browser"),
    "mejoras": ("Guardar audio y capturas de mis órdenes en esta PC para mejorar el reconocimiento",
                "Save audio and screenshots of my commands on this PC to improve recognition"),
    "mejoras2": ("(se quedan en la carpeta logs; nunca se envían a ningún lado)",
                 "(they stay in the logs folder; never sent anywhere)"),
    "accesos": ("Crear accesos en el Escritorio y en el menú Inicio", "Create Desktop and Start menu shortcuts"),
    "instalar": ("Instalar", "Install"),
    "instalando": ("Instalando… (unos minutos la primera vez)", "Installing… (a few minutes the first time)"),
    "listo": ("¡Listo! Grabless está instalado.", "Done! Grabless is installed."),
    "fallo": ("La instalación falló. Revisa el detalle de abajo.", "Installation failed. See the details below."),
    "abrir": ("Abrir Grabless", "Open Grabless"),
    "cerrar": ("Cerrar", "Close"),
    "claude_ok": ("Claude: sesión encontrada ✓", "Claude: signed in ✓"),
    "claude_no": ("Claude: falta iniciar sesión. Pulsa el botón y sigue los pasos en la ventana que se abre.",
                  "Claude: not signed in yet. Press the button and follow the steps in the window that opens."),
    "login": ("Iniciar sesión en Claude", "Sign in to Claude"),
    "voz": ("La primera vez que abras Grabless descargará el modelo de voz (0,8–1,5 GB).",
            "The first time you open Grabless it will download the voice model (0.8–1.5 GB)."),
    "disp": ("Voz en: ", "Voice on: "),
}


def tr(k):
    return T[k][1 if EN else 0]


NAVEGADORES = [("Vivaldi", "vivaldi.exe"), ("Google Chrome", "chrome.exe"), ("Microsoft Edge", "msedge.exe"),
               ("Firefox", "firefox.exe"), ("Brave", "brave.exe"), ("Opera", "opera.exe")]


def navegadores_instalados():
    """Busca en 'App Paths' del registro, que es donde Windows anota los .exe instalados."""
    hay = []
    for nombre, exe in NAVEGADORES:
        for raiz in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
            try:
                with winreg.OpenKey(raiz, rf"Software\Microsoft\Windows\CurrentVersion\App Paths\{exe}"):
                    hay.append((nombre, exe))
                    break
            except OSError:
                pass
    return hay or [("Microsoft Edge", "msedge.exe")]


def navegador_predeterminado():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\Shell\Associations"
                            r"\UrlAssociations\http\UserChoice") as k:
            progid = winreg.QueryValueEx(k, "ProgId")[0].lower()
    except OSError:
        return None
    for clave, exe in (("vivaldi", "vivaldi.exe"), ("chrome", "chrome.exe"), ("msedge", "msedge.exe"),
                       ("firefox", "firefox.exe"), ("brave", "brave.exe"), ("opera", "opera.exe")):
        if clave in progid:
            return exe
    return None


def sesion_claude():
    if os.environ.get("ANTHROPIC_API_KEY"):
        return True
    return os.path.exists(os.path.join(os.path.expanduser("~"), ".claude", ".credentials.json"))


def claude_exe():
    """El SDK trae su propio claude.exe; si no, el que esté en el PATH."""
    p = os.path.join(VENV, "Lib", "site-packages", "claude_agent_sdk", "_bundled", "claude.exe")
    return p if os.path.exists(p) else "claude"


def escribir_config(idioma, navegador, guardar, dispositivo):
    ruta = os.path.join(RAIZ, "config_local.py")
    lineas = []
    if os.path.exists(ruta):   # conserva lo que ya hubiera, cambia solo lo que se preguntó
        claves = ("IDIOMA", "NAVEGADOR", "SIN_TECLADO", "GUARDAR_AUDIO", "GUARDAR_CAPTURAS", "WHISPER_DISPOSITIVO")
        lineas = [l for l in open(ruta, encoding="utf-8").read().splitlines()
                  if not l.split("=")[0].strip() in claves]
    lineas += [f'IDIOMA = "{idioma}"',
               f'NAVEGADOR = "{navegador}"',
               f'SIN_TECLADO = {{"{navegador}"}}' if navegador == "vivaldi.exe" else "SIN_TECLADO = set()",
               f"GUARDAR_AUDIO = {guardar}",
               f"GUARDAR_CAPTURAS = {guardar}",
               f'WHISPER_DISPOSITIVO = "{dispositivo}"']
    if not lineas[0].startswith("#"):
        lineas.insert(0, "# Ajustes de esta PC (los escribió el instalador; no se publican).")
    open(ruta, "w", encoding="utf-8").write("\n".join(lineas) + "\n")


def crear_accesos():
    exe = os.path.join(RAIZ, "Grabless.exe")
    if os.path.exists(exe):
        destino, args, icono = exe, "", exe
    else:
        destino = os.path.join(VENV, "Scripts", "pythonw.exe")
        args, icono = f'"{os.path.join(RAIZ, "grabless.pyw")}"', os.path.join(RAIZ, "docs", "grabless.ico")
        if not os.path.exists(icono):
            icono = destino
    ps = ("$s=New-Object -ComObject WScript.Shell;"
          "foreach($d in @([Environment]::GetFolderPath('Desktop'),"
          "[Environment]::GetFolderPath('Programs'))){"
          "$l=$s.CreateShortcut((Join-Path $d 'Grabless.lnk'));"
          f"$l.TargetPath='{destino}';$l.Arguments='{args}';$l.WorkingDirectory='{RAIZ}';"
          f"$l.IconLocation='{icono}';$l.Description='Grabless';$l.Save()}}")
    subprocess.run(["powershell", "-NoProfile", "-Command", ps], creationflags=SIN_VENTANA, check=True)


FONDO, TARJETA, TARJETA_SOBRE, TEXTO, TENUE, ACENTO, OSCURO = (
    "#0f1115", "#181c24", "#20252f", "#e8eaf0", "#9aa1ad", "#3ddc97", "#0b0d10")


def redondo(c, x1, y1, x2, y2, r, **kw):
    """Rectángulo de esquinas redondas en un Canvas (Tk no trae uno)."""
    r = min(r, (x2 - x1) / 2, (y2 - y1) / 2)
    pts = [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2, x2 - r, y2,
           x1 + r, y2, x1, y2, x1, y2 - r, x1, y1 + r, x1, y1]
    return c.create_polygon(pts, smooth=True, splinesteps=24, **kw)


class Boton(tk.Canvas):
    """Botón redondo grande; se pulsa en cualquier parte."""
    def __init__(self, padre, texto, comando, k, principal=True):
        self.k, self.principal, self.comando, self.activo = k, principal, comando, True
        self.fuente = tkfont.Font(family="Segoe UI Semibold", size=11)
        super().__init__(padre, height=int(44 * k), bg=padre["bg"], highlightthickness=0, bd=0, cursor="hand2")
        self.texto, self.sobre = texto, False
        self.bind("<Enter>", lambda e: self._sobre(True))
        self.bind("<Leave>", lambda e: self._sobre(False))
        self.bind("<Button-1>", lambda e: self.activo and self.comando())
        self.pintar()

    def _sobre(self, v):
        self.sobre = v
        self.pintar()

    def configure(self, text=None, state=None, command=None, **kw):
        if text is not None:
            self.texto = text
        if state is not None:
            self.activo = state != "disabled"
            super().configure(cursor="hand2" if self.activo else "arrow")
        if command is not None:
            self.comando = command
        if kw:
            super().configure(**kw)
        self.pintar()

    def pintar(self):
        k = self.k
        w = self.fuente.measure(self.texto) + int(48 * k)
        super().configure(width=w)
        self.delete("all")
        if self.principal:
            fondo = "#2a2f38" if not self.activo else ("#5be6ab" if self.sobre else ACENTO)
            color = TENUE if not self.activo else OSCURO
        else:
            fondo, color = (TARJETA_SOBRE if self.sobre else TARJETA), TEXTO
        redondo(self, 1, 1, w - 1, 44 * k - 1, 22 * k, fill=fondo, outline=fondo)
        self.create_text(w / 2, 22 * k, text=self.texto, font=self.fuente, fill=color)


class Instalador:
    def __init__(self):
        self.r = r = tk.Tk()
        r.title(tr("titulo"))
        r.configure(bg=FONDO)
        r.resizable(False, True)
        self.k = k = r.winfo_fpixels("1i") / 96    # escala de Windows (125 %, 150 %…)
        self.ancho = int(560 * k)
        est = ttk.Style(r)
        est.theme_use("clam")
        est.configure("Horizontal.TProgressbar", background=ACENTO, troughcolor=TARJETA, borderwidth=0,
                      lightcolor=ACENTO, darkcolor=ACENTO, thickness=int(6 * k))
        self.f_titulo = tkfont.Font(family="Segoe UI Semibold", size=20)
        self.f_preg = tkfont.Font(family="Segoe UI Semibold", size=11)
        self.f_normal = tkfont.Font(family="Segoe UI", size=10)
        self.f_nota = tkfont.Font(family="Segoe UI", size=9)

        m = tk.Frame(r, bg=FONDO, padx=int(30 * k), pady=int(24 * k))
        m.pack(fill="both", expand=True)
        cab = tk.Frame(m, bg=FONDO)
        cab.pack(fill="x")
        self.logo(cab).pack(side="left", padx=(0, int(14 * k)))
        t = tk.Frame(cab, bg=FONDO)
        t.pack(side="left")
        tk.Label(t, text="Grabless", font=self.f_titulo, bg=FONDO, fg=TEXTO).pack(anchor="w")
        tk.Label(t, text=tr("hola"), font=self.f_normal, bg=FONDO, fg=TENUE).pack(anchor="w")
        tk.Label(m, text=tr("intro"), font=self.f_nota, bg=FONDO, fg=TENUE, wraplength=self.ancho,
                 justify="left").pack(anchor="w", pady=(int(14 * k), int(18 * k)))

        self.opciones = op = tk.Frame(m, bg=FONDO)
        op.pack(fill="x")
        self.idioma = tk.StringVar(value="en" if EN else "es")
        self.pregunta(op, tr("idioma"))
        self.fichas(op, self.idioma, (("Español", "es"), ("English", "en"), (tr("auto"), "auto")))

        navs = navegadores_instalados()
        pred = navegador_predeterminado()
        self.navegador = tk.StringVar(value=pred if pred in [e for _, e in navs] else navs[0][1])
        self.pregunta(op, tr("navegador"))
        self.fichas(op, self.navegador, navs)

        self.guardar = tk.BooleanVar(value=False)
        self.interruptor(op, self.guardar, tr("mejoras"), tr("mejoras2"))
        self.accesos = tk.BooleanVar(value=True)
        self.interruptor(op, self.accesos, tr("accesos"))

        self.estado = tk.Label(m, text="", font=self.f_preg, bg=FONDO, fg=TEXTO, wraplength=self.ancho,
                               justify="left")
        self.estado.pack(anchor="w", pady=(int(10 * k), 0))
        self.barra = ttk.Progressbar(m, mode="indeterminate")
        self.claude = tk.Label(m, text="", font=self.f_nota, bg=FONDO, fg=TENUE, wraplength=self.ancho,
                               justify="left")
        self.detalle = tk.Text(m, height=6, width=10, bg=TARJETA, fg=TENUE, relief="flat", font=("Consolas", 8),
                               wrap="word", state="disabled", padx=8, pady=6, highlightthickness=0)

        self.botones = tk.Frame(m, bg=FONDO)
        self.botones.pack(side="bottom", fill="x", pady=(int(16 * k), 0))
        self.b_principal = Boton(self.botones, tr("instalar"), self.instalar, k)
        self.b_principal.pack(side="right")
        self.b_login = Boton(self.botones, tr("login"), self.login, k, principal=False)

        self.cola = queue.Queue()
        self.dispositivo = "AUTO"
        r.after(100, self.leer_cola)

    def logo(self, padre):
        k, n = self.k, int(52 * self.k)
        c = tk.Canvas(padre, width=n, height=n, bg=FONDO, highlightthickness=0)
        u = n / 100
        # El logo de Grabless (herramientas/logo.py): isla negra con G, barras de voz y punto verde.
        redondo(c, 0, 0, n, n, 24 * u, fill="#ffffff", outline="#ffffff")
        redondo(c, 10 * u, 32 * u, 90 * u, 68 * u, 18 * u, fill="#111111", outline="#111111")
        g = max(2, 4.5 * u)
        c.create_arc(22.5 * u, 41.5 * u, 39.5 * u, 58.5 * u, start=40, extent=310, style="arc", outline="#fff", width=g)
        c.create_line(39.4 * u, 51.5 * u, 32 * u, 51.5 * u, fill="#fff", width=g, capstyle="round")
        for x, y, h in ((47, 45, 10), (55, 41, 18), (63, 44, 12)):
            c.create_line((x + 2.25) * u, (y + 2.25) * u, (x + 2.25) * u, (y + h - 2.25) * u, fill="#58a6ff",
                          width=g, capstyle="round")
        c.create_oval(72.5 * u, 44.5 * u, 83.5 * u, 55.5 * u, fill="#3fb950", outline="")
        return c

    def pregunta(self, padre, texto):
        tk.Label(padre, text=texto, font=self.f_preg, bg=FONDO, fg=TEXTO).pack(anchor="w")

    # --- opciones como fichas grandes: toda la ficha se pulsa y se ve clara la elegida ---
    def fichas(self, padre, var, opciones):
        k = self.k
        f = tk.Frame(padre, bg=FONDO)
        f.pack(anchor="w", pady=(int(8 * k), int(18 * k)))
        lista = []

        def pintar():
            for c, txt, val in lista:
                c.delete("all")
                elegida, sobre = var.get() == val, getattr(c, "sobre", False)
                fondo = ACENTO if elegida else (TARJETA_SOBRE if sobre else TARJETA)
                etiqueta = ("✓  " if elegida else "") + txt
                w = self.f_normal.measure(etiqueta) + int(36 * k)
                c.configure(width=w)
                redondo(c, 1, 1, w - 1, 40 * k - 1, 20 * k, fill=fondo, outline=fondo)
                c.create_text(w / 2, 20 * k, text=etiqueta, font=self.f_normal, fill=OSCURO if elegida else TEXTO)

        for txt, val in opciones:
            c = tk.Canvas(f, height=int(40 * k), bg=FONDO, highlightthickness=0, cursor="hand2")
            c.pack(side="left", padx=(0, int(8 * k)))
            c.bind("<Button-1>", lambda e, v=val: (var.set(v), pintar()))
            c.bind("<Enter>", lambda e, c=c: (setattr(c, "sobre", True), pintar()))
            c.bind("<Leave>", lambda e, c=c: (setattr(c, "sobre", False), pintar()))
            lista.append((c, txt, val))
        pintar()

    # --- interruptor: una tarjeta entera que se pulsa en cualquier parte ---
    def interruptor(self, padre, var, texto, nota=None):
        k = self.k
        tarjeta = tk.Frame(padre, bg=TARJETA, padx=int(16 * k), pady=int(12 * k), cursor="hand2")
        tarjeta.pack(fill="x", pady=(0, int(10 * k)))
        sw = tk.Canvas(tarjeta, width=int(46 * k), height=int(26 * k), bg=TARJETA, highlightthickness=0)
        sw.pack(side="right", padx=(int(12 * k), 0))
        txt = tk.Frame(tarjeta, bg=TARJETA)
        txt.pack(side="left", fill="x", expand=True)
        partes = [tk.Label(txt, text=texto, font=self.f_normal, bg=TARJETA, fg=TEXTO,
                           wraplength=int(440 * k), justify="left")]
        partes[0].pack(anchor="w")
        if nota:
            partes.append(tk.Label(txt, text=nota, font=self.f_nota, bg=TARJETA, fg=TENUE,
                                   wraplength=int(440 * k), justify="left"))
            partes[1].pack(anchor="w", pady=(int(2 * k), 0))

        def pintar(sobre=False):
            fondo = TARJETA_SOBRE if sobre else TARJETA
            for w in [tarjeta, txt, sw] + partes:
                w.configure(bg=fondo)
            sw.delete("all")
            on = var.get()
            pista = ACENTO if on else "#3a404c"
            redondo(sw, 1, 1, 46 * k - 1, 26 * k - 1, 13 * k, fill=pista, outline=pista)
            x = (33 if on else 13) * k
            sw.create_oval(x - 9 * k, 4 * k, x + 9 * k, 22 * k, fill="#fff", outline="")

        for w in [tarjeta, txt, sw] + partes:
            w.configure(cursor="hand2")
            w.bind("<Button-1>", lambda e: (var.set(not var.get()), pintar(True)))
            w.bind("<Enter>", lambda e: pintar(True))
            w.bind("<Leave>", lambda e: pintar(False))
        pintar()

    # --- instalación en segundo plano, mostrando el avance ---
    def escribir(self, s):
        self.detalle.configure(state="normal")
        self.detalle.insert("end", s)
        self.detalle.see("end")
        self.detalle.configure(state="disabled")

    def leer_cola(self):
        try:
            while True:
                tipo, dato = self.cola.get_nowait()
                if tipo == "linea":
                    self.escribir(dato)
                elif tipo == "fin":
                    self.terminar(dato)
        except queue.Empty:
            pass
        self.r.after(100, self.leer_cola)

    def correr(self, args):
        self.cola.put(("linea", "> " + " ".join(os.path.basename(a) if os.sep in a else a for a in args) + "\n"))
        p = subprocess.Popen(args, cwd=RAIZ, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                             encoding="utf-8", errors="replace", creationflags=SIN_VENTANA)
        for linea in p.stdout:
            self.cola.put(("linea", linea))
        if p.wait() != 0:
            raise RuntimeError(f"código {p.returncode}")

    def instalar(self):
        self.b_principal.configure(state="disabled")
        self.opciones.pack_forget()   # ya respondió: queda solo el avance, la ventana no crece
        self.estado.configure(text=tr("instalando"))
        self.barra.pack(fill="x", pady=(int(8 * self.k), int(8 * self.k)))
        self.barra.start(12)
        self.detalle.pack(fill="both", expand=True)
        threading.Thread(target=self._instalar, daemon=True).start()

    def _instalar(self):
        try:
            py = os.path.join(os.path.dirname(sys.executable), "python.exe")
            if not os.path.exists(PY_VENV):
                self.correr([py, "-m", "venv", VENV])
            self.correr([PY_VENV, "-m", "pip", "install", "--disable-pip-version-check", "-q", "--upgrade", "pip"])
            self.correr([PY_VENV, "-m", "pip", "install", "--disable-pip-version-check", "-r", "requirements.txt"])
            # Qué aparato tiene la PC para la voz: gráfica (GPU), NPU o procesador.
            r = subprocess.run([PY_VENV, "-c", "import openvino as o;print(' '.join(o.Core().available_devices))"],
                               capture_output=True, text=True, creationflags=SIN_VENTANA)
            aparatos = r.stdout.split()
            self.dispositivo = "GPU" if any(a.startswith("GPU") for a in aparatos) else "CPU"
            self.cola.put(("linea", tr("disp") + self.dispositivo + f"  ({' '.join(aparatos)})\n"))
            escribir_config(self.idioma.get(), self.navegador.get(), self.guardar.get(), self.dispositivo)
            if self.accesos.get():
                crear_accesos()
            self.cola.put(("fin", None))
        except Exception as e:
            self.cola.put(("fin", e))

    def terminar(self, error):
        self.barra.stop()
        self.barra.pack_forget()
        if error:
            self.estado.configure(text=tr("fallo"))
            self.escribir(f"\n{error}\n")
            self.b_principal.configure(state="normal")
            return
        self.estado.configure(text=tr("listo") + "  " + tr("disp") + self.dispositivo)
        self.claude.pack(anchor="w", pady=(int(6 * self.k), 0), before=self.detalle)
        self.actualizar_claude()
        tk.Label(self.claude.master, text=tr("voz"), font=self.f_nota, bg=FONDO, fg=TENUE, wraplength=self.ancho,
                 justify="left").pack(anchor="w", pady=(0, int(8 * self.k)), before=self.detalle)
        self.b_principal.configure(text=tr("abrir"), state="normal", command=self.abrir)

    def actualizar_claude(self):
        ok = sesion_claude()
        self.claude.configure(text=tr("claude_ok") if ok else tr("claude_no"))
        if ok:
            self.b_login.pack_forget()
        else:
            self.b_login.pack(side="right", padx=(0, int(10 * self.k)))
            self.r.after(3000, self.actualizar_claude)   # se actualiza solo cuando termine de iniciar sesión

    def login(self):
        # Abre la consola de Claude Code; el usuario inicia sesión ahí (/login). Este programa no ve la clave.
        subprocess.Popen(["cmd", "/c", "start", "Claude", claude_exe()], cwd=RAIZ)

    def abrir(self):
        pyw = os.path.join(VENV, "Scripts", "pythonw.exe")
        subprocess.Popen([pyw, os.path.join(RAIZ, "grabless.pyw")], cwd=RAIZ)
        self.r.destroy()


try:   # nítido en pantallas con escala (125 %, 150 %…)
    import ctypes
    ctypes.windll.shcore.SetProcessDpiAwareness(1)
except Exception:
    pass

if __name__ == "__main__":
    Instalador().r.mainloop()
