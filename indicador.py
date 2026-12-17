"""Indicador: isla superior que se expande (opción B del canvas) + Sí/No al señalar (opción D).

  En reposo:   ( ● Escuchando   🎙 )                       cápsula pequeña arriba al centro
  Oyendo:      barras de voz + “texto en vivo” (las palabras que se corrigen se resaltan en verde)
  Trabajando:  “lo que dijiste” · Paso 2 de 3 · Clic en Promociones · barra de progreso · [Silenciar] [Detener] [✕]
  Pregunta:    “¿Esta, Promociones?”  [Sí] [No]

- No roba el foco del teclado; sí recibe clics. Al pasar el mouse por encima se expande (botones a mano).
- Atajos globales: Ctrl+Alt+M silenciar/activar · Ctrl+Alt+P detener.
- resaltar(x, y, w, h): recuadro verde en pantalla para señalar (no recibe clics).
"""
from __future__ import annotations

import ctypes
import textos
import queue
import threading

import config

C = {"fondo": "#0d0e10", "borde": "#3c4043", "texto": "#e8eaed", "gris": "#9aa0a6", "ambar": "#fbbc04",
     "verde": "#81c995", "rojo": "#f28b82", "azul": "#8ab4f8", "boton": "#2a2d31", "boton_hover": "#35383c",
     "rojo_fondo": "#3b1f1e", "verde_fondo": "#1f3a28", "pista": "#2c3038"}
C["violeta"] = "#c58af9"
COLOR_TIPO = {"escucha": C["verde"], "trabajando": C["azul"], "pensando": C["violeta"], "listo": C["verde"], "error": C["rojo"],
              "info": C["azul"], "pregunta": C["verde"], "silencio": C["gris"], "oido": C["azul"]}
user32 = ctypes.windll.user32


def _estilo_ventana(widget, atravesar_clics: bool, redondear: bool = True):
    hwnd = user32.GetParent(widget.winfo_id()) or widget.winfo_id()
    estilo = user32.GetWindowLongW(hwnd, -20)
    estilo |= 0x08000000 | 0x00000080        # NOACTIVATE | TOOLWINDOW: nunca roba el foco
    if atravesar_clics:
        estilo |= 0x00000020 | 0x00080000   # TRANSPARENT | LAYERED
    user32.SetWindowLongW(hwnd, -20, estilo)
    # Sin el redondeo ni el marco de Windows 11: dibujaban un borde gris alrededor de la isla.
    # La forma redondeada la da el recorte de la ventana (SetWindowRgn).
    try:
        dwm = ctypes.windll.dwmapi
        no_redondear = ctypes.c_int(1)                       # DWMWCP_DONOTROUND
        dwm.DwmSetWindowAttribute(hwnd, 33, ctypes.byref(no_redondear), 4)
        sin_borde = ctypes.c_uint(0xFFFFFFFE)                # DWMWA_COLOR_NONE
        dwm.DwmSetWindowAttribute(hwnd, 34, ctypes.byref(sin_borde), 4)
    except Exception:
        pass


class Indicador:
    def __init__(self):
        self._q: queue.Queue = queue.Queue()
        self._listo = threading.Event()
        self.al_silenciar = None     # main conecta estas
        self.al_detener = None
        self.al_salir = None
        self.al_si = None
        self.al_no = None
        self.silenciado = False
        if config.MOSTRAR_INDICADOR:
            threading.Thread(target=self._hilo, daemon=True, name="indicador").start()
            self._listo.wait(3)
        threading.Thread(target=self._atajos, daemon=True, name="atajos").start()

    # ---------------------------------------------------------------- API (desde cualquier hilo)
    def mostrar(self, texto: str, tipo: str = "info", volver_en_s: float | None = 4.0):
        self._q.put(("estado", textos.ui(texto), tipo, volver_en_s))

    def oir(self, texto: str, final: bool):
        self._q.put(("oido", texto, final, None))

    def progreso(self, paso: int, total: int):
        self._q.put(("progreso", paso, total, None))

    def poner_consumo(self, texto: str):
        self._q.put(("consumo", texto, None, None))

    def preguntar(self, texto: str):
        self._q.put(("pregunta", textos.ui(texto), None, None))

    def resaltar(self, x: int, y: int, w: int, h: int):
        self._q.put(("resaltar", (x, y, w, h), None, None))

    def quitar_resaltado(self):
        self._q.put(("resaltar", None, None, None))
        self._q.put(("pregunta", None, None, None))

    _rect = (0, 0, 0, 0)          # dónde está la isla ahora (x, y, ancho, alto) en píxeles reales
    mouse_ocupado_hasta = 0.0     # time.monotonic(): mientras el asistente mueve el mouse, no se abre al pasar

    def tapa(self, x: int, y: int, margen: int = 12) -> bool:
        """¿La isla está encima de ese punto de la pantalla?"""
        rx, ry, rw, rh = self._rect
        return rw > 0 and rx - margen <= x <= rx + rw + margen and ry - margen <= y <= ry + rh + margen

    _hwnd = 0
    _apartada_hasta = 0.0

    def apartar(self, segundos: float = 0.9):
        """Se esconde un momento para que un clic del asistente llegue a lo que hay debajo.
        Se oculta con la llamada directa de Windows (inmediata); vuelve sola después."""
        import time as _t
        if not self._hwnd:
            return
        self._apartada_hasta = _t.monotonic() + segundos     # primero la marca: así nada la vuelve a mostrar
        user32.ShowWindow(self._hwnd, 0)                     # SW_HIDE

        def volver():
            _t.sleep(segundos)
            if _t.monotonic() >= self._apartada_hasta - 0.01:
                user32.ShowWindow(self._hwnd, 4)             # SW_SHOWNOACTIVATE: sin robar el foco
        threading.Thread(target=volver, daemon=True).start()

    def poner_silencio(self, activo: bool):
        self.silenciado = activo
        self._q.put(("silencio", activo, None, None))

    # ---------------------------------------------------------------- atajos globales
    def _atajos(self):
        import ctypes.wintypes as W
        MOD = 0x0001 | 0x0002 | 0x4000      # Alt + Ctrl, sin repetición
        ok = user32.RegisterHotKey(None, 1, MOD, ord("M")) | user32.RegisterHotKey(None, 2, MOD, ord("P"))
        if not ok:
            return
        msg = W.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) != 0:
            if msg.message == 0x0312:
                if msg.wParam == 1 and self.al_silenciar:
                    self.al_silenciar()
                elif msg.wParam == 2 and self.al_detener:
                    self.al_detener()

    # ---------------------------------------------------------------- ventana
    def _hilo(self):
        import tkinter as tk
        r = tk.Tk()
        r.title(config.TITULO_INDICADOR)
        r.overrideredirect(True)
        r.attributes("-topmost", True)
        r.attributes("-alpha", 1.0)          # opaca: el texto de atrás no se trasluce
        r.configure(bg=C["fondo"])
        sw = r.winfo_screenwidth()
        ANCHO = 420                      # expandida (como en el diseño B)
        PAD_X, PAD_Y = 16, 10
        INTERIOR = ANCHO - 2 * PAD_X
        from PIL import Image, ImageDraw, ImageTk

        def redondeado(w, h, radio, relleno, borde=None, fondo_afuera=C["fondo"]):
            """Rectángulo redondeado suave (dibujado al triple y reducido: bordes sin dientes)."""
            k = 3
            img = Image.new("RGB", (w * k, h * k), fondo_afuera)
            d = ImageDraw.Draw(img)
            d.rounded_rectangle((0, 0, w * k - 1, h * k - 1), radius=radio * k, fill=relleno,
                                outline=borde, width=k if borde else 0)
            return ImageTk.PhotoImage(img.resize((w, h), Image.LANCZOS))

        def mezclar(c1, c2, t):
            a = [int(c1[i:i + 2], 16) for i in (1, 3, 5)]
            b = [int(c2[i:i + 2], 16) for i in (1, 3, 5)]
            return "#%02x%02x%02x" % tuple(int(x + (y - x) * t) for x, y in zip(a, b))

        def con_halo(w, h, radio, color, nivel):
            """Isla 3 · Halo: el borde brilla en el color del estado; nivel 0..11 = pulso."""
            clave = ("halo", w, h, radio, color, nivel)
            if clave in refs:
                return refs[clave]
            k = 3
            v = nivel / 11
            img = Image.new("RGB", (w * k, h * k), C["fondo"])
            d = ImageDraw.Draw(img)
            d.rounded_rectangle((0, 0, w * k - 1, h * k - 1), radius=radio * k, fill=C["fondo"])
            # brillo interior: anillos que se desvanecen hacia dentro
            for i, fuerza in enumerate((0.85, 0.45, 0.22, 0.1)):
                t = (0.35 + 0.65 * v) * fuerza
                col = mezclar(C["fondo"], color, t)
                ins = i * 2 * k
                d.rounded_rectangle((ins, ins, w * k - 1 - ins, h * k - 1 - ins),
                                    radius=max(1, (radio - i * 2) * k), outline=col, width=2 * k)
            refs[clave] = ImageTk.PhotoImage(img.resize((w, h), Image.LANCZOS))
            return refs[clave]

        lienzo_fondo = tk.Canvas(r, bg=C["fondo"], highlightthickness=0, borderwidth=0)
        lienzo_fondo.pack(fill="both", expand=True)
        imagen_fondo = lienzo_fondo.create_image(0, 0, anchor="nw")
        caja = tk.Frame(lienzo_fondo, bg=C["fondo"])
        lienzo_fondo.create_window(PAD_X, PAD_Y, window=caja, anchor="nw")
        refs = {}                        # tkinter borra las imágenes sin una referencia viva

        # --- cápsula (siempre visible)
        capsula = tk.Frame(caja, bg=C["fondo"])
        capsula.pack(fill="x")
        # Señal de estado animada (diseño "Reposo"): respira en reposo, se apaga lento silenciado,
        # barras cuando te oye y un anillo que gira cuando está actuando.
        punto = tk.Canvas(capsula, width=18, height=18, bg=C["fondo"], highlightthickness=0)
        punto.pack(side="left", padx=(0, 8))
        circulo = punto.create_oval(5, 5, 13, 13, fill=C["verde"], outline="")
        estado = tk.Label(capsula, text=textos.ui("Escuchando"), bg=C["fondo"], fg=C["texto"], font=("Segoe UI Semibold", 13))
        import tkinter.font as tkfont
        fuente_estado = tkfont.Font(family="Segoe UI Semibold", size=13)
        estado.configure(wraplength=INTERIOR - 46, justify="left", anchor="w")   # hasta 2 líneas, nunca cortada
        estado.pack(side="left")
        # Micrófono dibujado (no emoji): tamaño fijo, mismo estilo que el resto; tachado en rojo si está silenciado.
        mic = tk.Canvas(capsula, width=16, height=18, bg=C["fondo"], highlightthickness=0, cursor="hand2")
        mic.pack(side="right", padx=(12, 0))

        def dibujar_mic(silenciado: bool):
            mic.delete("all")
            col = C["gris"]
            mic.create_line(8, 3, 8, 9, fill=col, width=6, capstyle="round")            # cápsula
            mic.create_arc(3, 3, 13, 13, start=180, extent=180, style="arc", outline=col, width=1.6)
            mic.create_line(8, 13, 8, 16, fill=col, width=1.6)
            if silenciado:
                mic.create_line(2, 2, 14, 16, fill=col, width=1.8, capstyle="round")

        dibujar_mic(False)
        pasos_c = tk.Canvas(capsula, width=1, height=10, bg=C["fondo"], highlightthickness=0)
        mic.bind("<Button-1>", lambda _e: self.al_silenciar and self.al_silenciar())

        # --- zona expandida
        zona = tk.Frame(caja, bg=C["fondo"])
        separador = tk.Frame(zona, width=INTERIOR, height=0, bg=C["fondo"])   # fija el ancho de la isla abierta
        ondas = tk.Canvas(zona, width=INTERIOR, height=22, bg=C["fondo"], highlightthickness=0)
        oido = tk.Text(zona, width=1, height=1, bg=C["fondo"], fg=C["texto"], font=("Segoe UI", 10), wrap="word",
                       relief="flat", borderwidth=0, highlightthickness=0, cursor="arrow")
        oido.tag_configure("vivo", foreground=C["gris"], font=("Segoe UI", 10, "italic"))
        oido.tag_configure("final", foreground=C["gris"])
        oido.tag_configure("corregido", foreground=C["verde"])
        paso = tk.Label(zona, text="", bg=C["fondo"], fg=C["gris"], font=("Segoe UI", 10),
                        justify="left", anchor="w")
        # Barra de progreso redondeada (pista + relleno), como en el diseño.
        barra = tk.Canvas(zona, width=INTERIOR, height=6, bg=C["fondo"], highlightthickness=0)
        refs["pista"] = redondeado(INTERIOR, 6, 3, C["pista"])
        barra.create_image(0, 0, anchor="nw", image=refs["pista"])
        relleno = barra.create_image(0, 0, anchor="nw")
        barra.progreso = 0.0
        botones = tk.Frame(zona, bg=C["fondo"])
        consumo = tk.Label(zona, text="", bg=C["fondo"], fg=C["gris"], font=("Segoe UI", 9), anchor="w")
        sino = tk.Frame(zona, bg=C["fondo"])

        def boton(padre, texto, fg, bg, bg_hover, borde, accion, ancho, alto=40):
            """Botón con forma de píldora redondeada; cambia de tono al pasar el mouse."""
            normal = redondeado(ancho, alto, 12, bg, borde)
            encima = redondeado(ancho, alto, 12, bg_hover, borde)
            refs[f"b{len(refs)}"], refs[f"b{len(refs) + 1}"] = normal, encima
            b = tk.Label(padre, image=normal, text=textos.boton(texto), compound="center", bg=C["fondo"], fg=fg,
                         font=("Segoe UI Semibold", 10), cursor="hand2", borderwidth=0, highlightthickness=0,
                         padx=0, pady=0)      # sin relleno extra: si no, la fila se ensancha y empuja el micrófono
            b.bind("<Button-1>", lambda _e: accion())
            b.bind("<Enter>", lambda _e: b.config(image=encima))
            b.bind("<Leave>", lambda _e: b.config(image=normal))
            return b

        ANCHO_B = (INTERIOR - 40 - 12) // 2
        b_sil = boton(botones, "Silenciar", C["texto"], C["boton"], C["boton_hover"], C["borde"],
                      lambda: self.al_silenciar and self.al_silenciar(), ANCHO_B)
        b_sil.pack(side="left", padx=(0, 6))
        boton(botones, "Detener", C["rojo"], C["rojo_fondo"], "#4a2624", "#5c2b29",
              lambda: self.al_detener and self.al_detener(), ANCHO_B).pack(side="left", padx=(0, 6))
        boton(botones, "✕", C["gris"], C["boton"], C["boton_hover"], C["borde"],
              lambda: self.al_salir and self.al_salir(), 40).pack(side="left")
        ANCHO_SN = (INTERIOR - 8) // 2
        boton(sino, "Sí", C["verde"], C["verde_fondo"], "#26472f", "#2d5a3a",
              lambda: self.al_si and self.al_si(), ANCHO_SN).pack(side="left", padx=(0, 8))
        boton(sino, "No", C["texto"], C["boton"], C["boton_hover"], C["borde"],
              lambda: self.al_no and self.al_no(), ANCHO_SN).pack(side="left")

        est = {"expandida": False, "hover": False, "oyendo": False, "palabras": [], "pregunta": False,
               "trabajando": False, "fase": 0, "vuelta": None}

        def colocar():
            """Tamaño según el contenido, fondo redondeado con borde suave y la ventana recortada a esa forma."""
            r.update_idletasks()
            if est["expandida"]:
                w = ANCHO
            else:
                w = max(caja.winfo_reqwidth() + 2 * PAD_X, 170)
            h = caja.winfo_reqheight() + 2 * PAD_Y
            if est["hover"] and est["expandida"]:
                h = max(h, refs.get("alto_quieto", 0))
                refs["alto_quieto"] = h
            else:
                refs["alto_quieto"] = 0
            radio = min(h // 2, 24) if not est["expandida"] else 22      # cápsula completa en reposo
            refs["medidas"] = (w, h, radio)
            if est.get("halo"):
                lienzo_fondo.itemconfig(imagen_fondo, image=con_halo(w, h, radio, est["halo"], est.get("nivel", 6)))
                refs["fondo_clave"] = None
            else:
                clave = (w, h, radio)
                if refs.get("fondo_clave") != clave:
                    refs["fondo"] = redondeado(w, h, radio, C["fondo"])     # sin contorno: solo la forma
                    refs["fondo_clave"] = clave
                    lienzo_fondo.itemconfig(imagen_fondo, image=refs["fondo"])
            lienzo_fondo.configure(width=w, height=h)
            r.geometry(f"{w}x{h}+{(sw - w) // 2}+{8}")
            if not est.get("apartada"):
                self._rect = ((sw - w) // 2, 8, w, h)
            r.update_idletasks()
            hwnd = user32.GetParent(r.winfo_id()) or r.winfo_id()
            region = ctypes.windll.gdi32.CreateRoundRectRgn(0, 0, w + 1, h + 1, radio * 2, radio * 2)
            user32.SetWindowRgn(hwnd, region, True)

        def mostrar_zona():
            # Con el puntero encima la isla queda QUIETA: nada desaparece ni se mueve (solo cambia el
            # texto), así los botones no se escapan mientras el juego o Claude actualizan el estado.
            quieta = est["hover"]
            if not quieta:
                est["fijos"] = set()
            expandir = quieta or est["oyendo"] or est["trabajando"] or est["pregunta"] \
                or bool(oido.get("1.0", "end").strip())
            est["expandida"] = expandir
            if not expandir:
                for wdg in (separador, ondas, oido, paso, barra, botones, sino, consumo):
                    wdg.pack_forget()
                zona.pack_forget()
                colocar()
                return
            ver = {separador}
            if est["oyendo"]:
                ver.add(ondas)
            if oido.get("1.0", "end").strip():
                ver.add(oido)
                ajustar_alto()
            if paso.cget("text"):
                ver.add(paso)

            if est["pregunta"]:
                ver.add(sino)
            if quieta or est["trabajando"] or self.silenciado:
                ver.add(botones)
            if quieta and consumo.cget("text"):
                ver.add(consumo)          # tokens de la sesión: al pasar el mouse
            if quieta:
                ver |= est.setdefault("fijos", set())
                if not oido.get("1.0", "end").strip():
                    ver.discard(oido)      # vacío no ocupa lugar (dejaba un hueco grande sobre los botones)
                est["fijos"] = set(ver)
            if ver == est.get("visibles") and zona.winfo_ismapped():
                colocar()
                return
            est["visibles"] = set(ver)
            for wdg in (separador, ondas, oido, paso, barra, botones, sino, consumo):
                wdg.pack_forget()
            zona.pack(fill="x", pady=(8, 2))
            orden = [(separador, dict(fill="x")), (ondas, dict(fill="x", pady=(0, 6))), (oido, dict(fill="x")),
                     (paso, dict(fill="x", pady=(6, 0))), (barra, dict(fill="x", pady=(6, 0))),
                     (sino, dict(fill="x", pady=(10, 0))), (botones, dict(fill="x", pady=(10, 0))),
                     (consumo, dict(fill="x", pady=(8, 0)))]
            for wdg, opciones in orden:
                if wdg in ver:
                    wdg.pack(**opciones)
            colocar()

        def ajustar_alto():
            oido.update_idletasks()
            lineas = int(oido.count("1.0", "end", "displaylines")[0]) if oido.count("1.0", "end", "displaylines") else 1
            oido.configure(height=max(1, min(lineas, 4)))

        # --- texto oído: en vivo resalta en verde las palabras que cambiaron respecto al parcial anterior
        def poner_oido(texto, final):
            nuevas = texto.split()
            viejas = est["palabras"]
            # Solo es "corrección" si la frase nueva es casi la misma que la anterior (no otra frase).
            comunes = sum(1 for a, b in zip(viejas, nuevas) if a == b)
            if not viejas or comunes < len(viejas) * 0.5:
                viejas = []
            oido.configure(state="normal")
            oido.delete("1.0", "end")
            if texto:
                oido.insert("end", "“", "final" if final else "vivo")
                for i, p in enumerate(nuevas):
                    cambio = i < len(viejas) and viejas[i] != p and i < len(nuevas) - 1
                    oido.insert("end", p + (" " if i < len(nuevas) - 1 else ""),
                                "corregido" if cambio else ("final" if final else "vivo"))
                oido.insert("end", "”", "final" if final else "vivo")
            oido.configure(state="disabled")
            est["palabras"] = [] if final else nuevas
            est["oyendo"] = bool(texto) and not final
            if final and texto:
                def quitar(t=texto):
                    if not est["oyendo"] and oido.get("1.0", "end").strip().strip("“”") == t.strip():
                        oido.configure(state="normal"); oido.delete("1.0", "end"); oido.configure(state="disabled")
                        mostrar_zona()
                r.after(1200, quitar)
            mostrar_zona()

        def animar_ondas():
            ondas.delete("all")
            if est["oyendo"]:
                import math
                est["fase"] += 1
                for i in range(28):
                    h = 4 + 8 * abs(math.sin((i + est["fase"]) * 0.45)) * (0.6 + 0.4 * math.sin(i * 1.3))
                    x = 4 + i * 13
                    ondas.create_line(x + 2, 11 - h + 2, x + 2, 11 + h - 2, fill=C["azul"], width=4,
                                      capstyle="round")
            r.after(70, animar_ondas)

        def animar_punto():
            import math, time as _t
            t = _t.monotonic()
            punto.delete("anim")
            tipo = est.get("tipo", "escucha")
            if est.get("halo") and not est["oyendo"]:
                nivel = round(5.5 + 5.5 * math.sin(t * math.pi))           # ciclo de 2 s, como el diseño
                if nivel != est.get("nivel") and refs.get("medidas"):
                    est["nivel"] = nivel
                    w, h, radio = refs["medidas"]
                    lienzo_fondo.itemconfig(imagen_fondo, image=con_halo(w, h, radio, est["halo"], nivel))
                if int(punto.cget("width")) != 1:
                    punto.configure(width=1)
                    punto.pack_configure(padx=0)
                punto.itemconfig(circulo, state="hidden")
                r.after(50, animar_punto)
                return
            if int(punto.cget("width")) != 18:
                punto.configure(width=18)
                punto.pack_configure(padx=(0, 8))
            if est["oyendo"]:                                   # te oye: tres barras verdes
                punto.itemconfig(circulo, state="hidden")
                for i in range(3):
                    h = 3 + 4 * abs(math.sin(t * 7 + i * 1.1))
                    x = 4 + i * 5
                    punto.create_line(x, 9 - h, x, 9 + h, fill=C["verde"], width=3, capstyle="round", tags="anim")
            elif tipo == "trabajando":                         # actuando: anillo que gira
                punto.itemconfig(circulo, state="hidden")
                punto.create_oval(2, 2, 16, 16, outline=C["pista"], width=2, tags="anim")
                punto.create_arc(2, 2, 16, 16, start=-(t * 360) % 360, extent=100, style="arc",
                                 outline=COLOR_TIPO["trabajando"], width=2, tags="anim")
            elif tipo == "silencio":                           # silenciado: gris que se apaga y vuelve, lento
                v = 0.5 + 0.5 * math.sin(t * 2 * math.pi / 3.2)
                punto.itemconfig(circulo, state="normal", fill=mezclar(C["gris"], C["fondo"], 0.15 + 0.55 * v))
                punto.coords(circulo, 5, 5, 13, 13)
            elif tipo == "escucha":                            # reposo: respira cada 4 s con un halo suave
                v = 0.5 + 0.5 * math.sin(t * 2 * math.pi / 4)
                rad = 3.2 + 1.3 * v
                halo = 4.5 + 4 * v
                punto.create_oval(9 - halo, 9 - halo, 9 + halo, 9 + halo,
                                  fill=mezclar(C["verde"], C["fondo"], 0.88 - 0.1 * v), outline="", tags="anim")
                punto.tag_raise(circulo)
                punto.itemconfig(circulo, state="normal", fill=C["verde"])
                punto.coords(circulo, 9 - rad, 9 - rad, 9 + rad, 9 + rad)
            else:
                punto.itemconfig(circulo, state="normal", fill=COLOR_TIPO.get(tipo, C["gris"]))
                punto.coords(circulo, 5, 5, 13, 13)
            r.after(50, animar_punto)

        def poner_estado(texto, tipo):
            est["tipo"] = tipo
            # Texto de la cápsula siempre acotado: nunca empuja el micrófono fuera de la isla.
            # La respuesta del asistente es lo principal: letra grande; se recorta por ancho real.
            # Corto: letra grande. Largo: letra algo menor y hasta 3 líneas; si aun así no cabe, se corta
            # en una palabra entera (nunca "Administrad…").
            cabe = INTERIOR - 46
            if fuente_estado.measure(texto) <= cabe:
                fuente_estado.configure(size=13)
            else:
                fuente_estado.configure(size=11)
                limite = 3 * cabe - 60
                if fuente_estado.measure(texto) > limite:
                    palabras = texto.split()
                    while len(palabras) > 1 and fuente_estado.measure(" ".join(palabras) + "…") > limite:
                        palabras.pop()
                    texto = " ".join(palabras).rstrip(",;:") + "…"
            estado.config(font=fuente_estado, text=texto,
                          fg=C["texto"] if tipo in ("escucha", "listo") else COLOR_TIPO.get(tipo, C["texto"]))
            punto.itemconfig(circulo, fill=COLOR_TIPO.get(tipo, C["gris"]))
            activo = tipo in ("trabajando", "pensando")
            est["trabajando"] = activo
            nuevo_halo = COLOR_TIPO[tipo] if activo else None
            if nuevo_halo != est.get("halo"):
                est["halo"] = nuevo_halo
                refs["fondo_clave"] = None
            paso.config(text=contexto() if activo else "")
            if activo:
                estado.config(fg=C["texto"])
            else:
                barra.progreso = 0.0
                dibujar_pasos(0, 0)
            mostrar_zona()

        def contexto():
            """'en Vivaldi · github.com': el programa (y la página) que está entendiendo."""
            try:
                import acciones as A
                m = A._meta.get(user32.GetForegroundWindow()) or {}
                prog = (m.get("exe") or "").removesuffix(".exe")
                prog = {"msedge": "Edge", "winword": "Word", "excel": "Excel"}.get(prog, prog.capitalize())
                sitio = m.get("app", "") if m.get("url") else ""
                return " · ".join(x for x in ((f"in {prog}" if textos.es_ingles() else f"en {prog}") if prog else "", sitio) if x)
            except Exception:
                return ""

        def dibujar_pasos(n, total):
            """Puntos = pasos: hechos en verde, el actual alargado, los que faltan apagados."""
            pasos_c.delete("all")
            if not total or total < 2:
                if pasos_c.winfo_ismapped():
                    pasos_c.pack_forget()
                return
            x = 0
            for i in range(1, total + 1):
                ancho = 20 if i == n else 8
                col = C["verde"] if i <= n else "#2a303c"
                pasos_c.create_line(x + 4, 5, x + ancho - 4, 5, fill=col, width=8, capstyle="round")
                x += ancho + 5
            pasos_c.configure(width=x - 5)
            if not pasos_c.winfo_ismapped():
                pasos_c.pack(side="right", padx=(10, 0))   # queda a la izquierda del micrófono

        def poner_progreso(n, total):
            if total and total > 1:
                barra.progreso = n / total
                dibujar_pasos(n, total)
            mostrar_zona()

        def reposo():
            est["palabras"] = []
            est["pregunta"] = False
            oido.configure(state="normal"); oido.delete("1.0", "end"); oido.configure(state="disabled")
            if self.silenciado:
                poner_estado(textos.ui("Silenciado"), "silencio")
            else:
                poner_estado(textos.ui("Escuchando"), "escucha")

        # --- recuadro para señalar
        marco = tk.Toplevel(r)
        marco.title(config.TITULO_INDICADOR)
        marco.overrideredirect(True)
        marco.attributes("-topmost", True)
        marco.configure(bg="#ff00ff")
        marco.attributes("-transparentcolor", "#ff00ff")
        lienzo = tk.Canvas(marco, bg="#ff00ff", highlightthickness=0)
        lienzo.pack(fill="both", expand=True)
        # El estilo (no activar, clics atraviesan) se pone UNA vez antes de mostrarlo. Antes se ponía
        # después de mostrarlo: al aparecer robaba el foco y Windows cerraba el menú que se señalaba.
        marco.geometry("1x1+-50+-50")
        marco.update_idletasks()
        _estilo_ventana(marco, atravesar_clics=True, redondear=False)
        hwnd_marco = user32.GetParent(marco.winfo_id()) or marco.winfo_id()
        user32.ShowWindow(hwnd_marco, 0)

        def resaltar(rect):
            if rect is None:
                user32.ShowWindow(hwnd_marco, 0)                       # SW_HIDE
                return
            x, y, w, h = rect
            m = 6
            lienzo.configure(width=w + 2 * m, height=h + 2 * m)
            lienzo.delete("all")
            lienzo.create_rectangle(3, 3, w + 2 * m - 3, h + 2 * m - 3, outline=C["verde"], width=4)
            # El tamaño se fija con Tk (si no, Tk lo devolvía a 1x1 fuera de pantalla y no se veía nada);
            # se muestra sin activar (no roba el foco ni cierra el menú señalado) y encima de todo.
            marco.geometry(f"{w + 2 * m}x{h + 2 * m}+{x - m}+{y - m}")
            marco.update_idletasks()
            user32.ShowWindow(hwnd_marco, 4)                               # SW_SHOWNOACTIVATE
            user32.SetWindowPos(hwnd_marco, -1, 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010)   # TOPMOST, sin mover
            lienzo.update_idletasks()

        # --- pasar el mouse: se expande para tener los botones a mano
        def entrar(_e):
            # Solo se abre si el puntero se queda encima (tú), no si el asistente pasa moviendo el mouse.
            def confirmar():
                import time as _t
                x, y = r.winfo_pointerxy()
                dentro = (r.winfo_rootx() <= x < r.winfo_rootx() + r.winfo_width()
                          and r.winfo_rooty() <= y < r.winfo_rooty() + r.winfo_height())
                if dentro and _t.monotonic() > self.mouse_ocupado_hasta and not est.get("apartada"):
                    est["hover"] = True
                    mostrar_zona()
            r.after(350, confirmar)

        def salir(_e):
            x, y = r.winfo_pointerxy()
            if not (r.winfo_rootx() <= x < r.winfo_rootx() + r.winfo_width()
                    and r.winfo_rooty() <= y < r.winfo_rooty() + r.winfo_height()):
                est["hover"] = False
                mostrar_zona()

        r.bind("<Enter>", entrar)
        r.bind("<Leave>", salir)

        colocar()
        r.update()
        _estilo_ventana(r, atravesar_clics=False)
        self._hwnd = user32.GetParent(r.winfo_id()) or r.winfo_id()
        self._listo.set()

        def revisar():
            try:
                while True:
                    clase, dato, extra, volver = self._q.get_nowait()
                    if clase == "oido":
                        poner_oido(dato, extra)
                    elif clase == "consumo":
                        consumo.config(text="🪙 " + dato)
                    elif clase == "progreso":
                        poner_progreso(dato, extra)
                    elif clase == "resaltar":
                        resaltar(dato)
                    elif clase == "pregunta":
                        est["pregunta"] = bool(dato)
                        if dato:
                            poner_estado(dato, "pregunta")
                        mostrar_zona()
                    elif clase == "silencio":
                        dibujar_mic(bool(dato))
                        b_sil.config(text=textos.boton("Activar" if dato else "Silenciar"))
                        reposo()
                    else:
                        poner_estado(dato, extra)
                        if est["vuelta"]:
                            r.after_cancel(est["vuelta"])
                            est["vuelta"] = None
                        if volver:
                            est["vuelta"] = r.after(int(volver * 1000), reposo)
            except queue.Empty:
                pass
            import time as _t
            # Reafirmar "siempre encima" vuelve a mostrar la ventana: no mientras está apartada para un clic.
            # Cada 0,5 s y sin activar (SWP_NOACTIVATE|NOMOVE|NOSIZE): así no le quita el foco ni cierra
            # los menús abiertos del programa que estás usando.
            est["tope"] = est.get("tope", 0) + 1
            if _t.monotonic() >= self._apartada_hasta and est["tope"] % 16 == 0:
                hw = user32.GetParent(r.winfo_id()) or r.winfo_id()
                user32.SetWindowPos(hw, -1, 0, 0, 0, 0, 0x0010 | 0x0001 | 0x0002)
            r.after(30, revisar)

        r.after(30, revisar)
        r.after(70, animar_ondas)
        r.after(50, animar_punto)
        r.mainloop()
