"""Asistente de voz para Windows.

  python main.py              -> escucha el micrófono
  python main.py --texto      -> escribes las órdenes en la consola (para probar sin micrófono)
  python main.py --sin-claude -> solo comandos rápidos, sin conectar a Claude

Dos carriles en paralelo:
  rápido : órdenes conocidas, se ejecutan al instante (incluso mientras Claude trabaja)
  Claude : el resto, en fila; puedes seguir hablando mientras tanto. Di "para" para cortar todo.
Di "eso estuvo mal" o "bien hecho" para evaluar la orden anterior (queda en el registro).
"""
from __future__ import annotations

import argparse
import asyncio
import os
import re
import sys
import threading
import time
import traceback
import warnings

os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
os.environ.setdefault("HF_HUB_DISABLE_PROGRESS_BARS", "1")
warnings.filterwarnings("ignore")

import acciones as A  # noqa: E402  (fija el modo DPI antes de crear ventanas)
import config  # noqa: E402
import textos  # noqa: E402
import experto  # noqa: E402
import tokens  # noqa: E402
import router  # noqa: E402
from indicador import Indicador  # noqa: E402
from registro import Registro  # noqa: E402

VERDE, GRIS, AMARILLO, ROJO, FIN = "\033[92m", "\033[90m", "\033[93m", "\033[91m", "\033[0m"


def log(msg: str):
    print(textos.consola(msg), flush=True)


def quitar_activacion(texto: str) -> str | None:
    if not config.PALABRAS_ACTIVACION:
        return texto
    n = A.normalizar(texto)
    for p in config.PALABRAS_ACTIVACION:
        p = A.normalizar(p)
        if n.startswith(p):
            return texto[len(p):].lstrip(" ,.")
    return None


class Asistente:
    def __init__(self, usar_claude: bool):
        self.loop = asyncio.get_running_loop()
        self.fila: asyncio.Queue = asyncio.Queue()
        self.cerebro = None
        self.usar_claude = usar_claude
        self.registro = Registro()
        self.salir = asyncio.Event()     # botón ✕ del indicador
        self.jugador = None              # modo juego continuo (2048)
        self.indicador = Indicador()
        # Cada paso de una secuencia se muestra mientras ocurre, con el nombre real de lo que toca.
        A.al_paso = lambda s: self.indicador.mostrar(s, "trabajando", None)
        A.al_progreso = self.indicador.progreso
        A.señalador = self.indicador          # para "señalar y preguntar"
        import comprension
        comprension.al_aprender = lambda clave: log(f"{GRIS}   (aprendí la página {clave}){FIN}")
        A.iniciar_observador()                # lee la pantalla por adelantado, en segundo plano
        log(f"{GRIS}Registro de esta sesión: {self.registro.dir}{FIN}")

    async def iniciar(self):
        if self.usar_claude:
            from cerebro import Cerebro
            self.cerebro = Cerebro(self.indicador)
            self.indicador.mostrar("Conectando con Claude…", "info", None)
            seg = await self.cerebro.conectar()
            log(f"{GRIS}Claude ({config.MODELO_RAPIDO}) listo en {seg:.1f}s{FIN}")
            asyncio.create_task(self._carril_claude())

    # ----------------------------------------------------------- entrada de una orden
    async def orden(self, texto: str, ev, mapa_fut=None, forzar_claude: bool = False):
        texto = quitar_activacion(texto.strip())
        if not texto:
            ev["ruta"] = "ignorada"
            ev.cerrar()
            return
        # Jugando: "acelera" / "más lento" se aplican al instante, sin pasar por nada más.
        if self.jugador and self.jugador.activo:
            # Jugando, cualquier frase que EMPIECE con "para/detente/basta/deja…" detiene el juego.
            if re.match(r"^\W*(?:ya\W+)?(?:para|paralo|párale|parale|detente|det[eé]n|basta|alto|stop|deja|quieto|suficiente)\b",
                        A.normalizar(texto)):
                await self.detener()
                self.indicador.mostrar("Detenido", "listo")
                ev["ruta"], ev["respuesta"] = "parar", "Juego detenido"
                ev.cerrar()
                log(f"{VERDE}■ {texto}{FIN} → juego detenido")
                return
            v = router.velocidad(texto)
            if v:
                r = self.jugador.acelerar() if v == "acelerar" else self.jugador.frenar()
                ev["ruta"], ev["respuesta"] = "velocidad", r
                ev.cerrar()
                log(f"{VERDE}⚡ {texto}{FIN} → {r}")
                return
        t_ruta = time.perf_counter()
        corregido = router.corregir(texto)          # "Minimiza cloud" -> "Minimiza Claude"
        if corregido != texto:
            ev["texto_corregido"] = corregido
            texto = corregido
        tipo, fn = router.decidir(texto)
        ev.tiempo("router", time.perf_counter() - t_ruta)
        # Frase que quedó a medias tras la espera ("cierra la…"): no se adivina; Claude tiene el contexto.
        if forzar_claude and tipo in ("rapido", "ignorar", "respuesta"):
            tipo, fn = "claude", None
        # "Cierra la pestaña" justo después de hablar con Claude de OTRA pestaña: se resuelve con contexto.
        if tipo == "rapido" and self.cerebro and self.cerebro.ultima_hace() < 45 \
                and re.search(r"\b(cierra|cerrar|cierre)\b", A.normalizar(texto)):
            tipo, fn = "claude", None
            ev["por_contexto"] = True
        ev["ruta"] = tipo

        if tipo == "juego":
            if await self.empezar_juego(ev, texto):
                return
            tipo = ev["ruta"] = "claude"      # no hay 2048 a la vista: que Claude vea qué juego es

        # Algo señalado en pantalla esperando tu respuesta: "sí/dale/ese" hace el clic al instante;
        # cualquier otra cosa quita el recuadro (y, si trae instrucciones, va a Claude).
        if A.hay_señalado():
            if router.es_afirmativa(texto):
                r = await self.loop.run_in_executor(A.EJECUTOR, A.confirmar_señalado)
                if r:
                    ev["ruta"] = "confirmacion"
                    ev["respuesta"] = r
                    ev.tiempo("total_desde_fin_voz", time.perf_counter() - ev["_t_fin_voz"])
                    ev.cerrar()
                    self.indicador.mostrar(r, "listo")
                    log(f"{VERDE}✓ {texto}{FIN} → {r}  {GRIS}[{self._tiempos(ev)}]{FIN}")
                    return
            A.cancelar_señalado()

        if tipo == "respuesta":
            # "Sí", "confirmo": solo si Claude acaba de preguntar algo (hace menos de 60 s).
            if self.cerebro and self.cerebro.pregunto_hace() < 60:
                tipo = ev["ruta"] = "claude"
            else:
                tipo = ev["ruta"] = "ignorar"

        if tipo == "ignorar":
            ev.cerrar()
            self.indicador.mostrar("Escuchando…", "escucha", None)
            log(f"{GRIS}   (ignorado: una sola palabra, probablemente ruido o frase a medias){FIN}")
            return

        if tipo in ("evaluacion", "evaluacion+claude"):
            self.registro.evaluar(fn, texto)
            log(f"{GRIS}   evaluación de la orden anterior: {fn}{FIN}")
            if tipo == "evaluacion":
                ev.cerrar()
                self.indicador.mostrar("Anotado 👍" if fn == "bien" else "Anotado, lo reviso", "info")
                return
            tipo = "claude"      # además trae instrucciones: se las pasa a Claude

        if tipo == "parar":
            vaciadas = await self.detener()
            ev["respuesta"] = f"detenido ({vaciadas} canceladas)"
            ev.cerrar()
            return

        if tipo == "rapido" and self.cerebro and (self.cerebro.ocupado or not self.fila.empty()):
            # Respeta el orden: si Claude aún trabaja en algo anterior, esto va detrás.
            ev["en_fila_detras_de"] = self.fila.qsize() + 1
            log(f"{GRIS}   en fila (hay {ev['en_fila_detras_de']} antes){FIN}")
            await self.fila.put((texto, ev, ("rapido", fn)))
            return

        if tipo == "rapido":
            await self._rapido(texto, ev, fn)
            if ev.get("ruta") == "rapido":
                return

        if not self.cerebro:
            ev["respuesta"] = "no entendida (Claude apagado)"
            ev.cerrar()
            self.indicador.mostrar("No sé hacer eso sin Claude", "error")
            log(f"{AMARILLO}? {texto}{FIN} {GRIS}(no es un comando rápido y Claude está apagado){FIN}")
            return
        pendientes = self.fila.qsize() + (1 if self.cerebro.ocupado else 0)
        ev["en_fila_detras_de"] = pendientes
        if pendientes:
            log(f"{GRIS}   en fila (hay {pendientes} antes){FIN}")
        await self.fila.put((texto, ev, mapa_fut))

    async def _rapido(self, texto, ev, fn):
        if True:
            t = time.perf_counter()
            try:
                r = await self.loop.run_in_executor(A.EJECUTOR, fn)
            except Exception as e:
                r = None
                ev["error"] = f"{e}\n{traceback.format_exc(limit=3)}"
            ev.tiempo("accion", time.perf_counter() - t)
            ev.accion("rapido", texto, r, (time.perf_counter() - t) * 1000)
            if r is not None:
                total = time.perf_counter() - ev["_t_fin_voz"]
                ev.tiempo("total_desde_fin_voz", total)
                ev["respuesta"] = r
                ev.captura("despues", 0.5)
                ev.cerrar()
                self.indicador.mostrar(r, "listo")
                log(f"{VERDE}⚡ {texto}{FIN} → {r}  {GRIS}[{self._tiempos(ev)}]{FIN}")
                return
            ev["ruta"] = "rapido→claude"
            log(f"{GRIS}   (no lo resolví directo, se lo paso a Claude){FIN}")

    async def empezar_juego(self, ev, texto) -> bool:
        """Modo juego continuo (2048): mira el tablero, piensa cada jugada y sigue hasta que digas "para"."""
        import juego2048

        def preparar():
            t, _ = juego2048.leer_tablero()
            if t is None and A.ir_a_pestana("2048"):
                time.sleep(0.7)
                t, _ = juego2048.leer_tablero()
            return t is not None

        if self.jugador and self.jugador.activo:
            ev["ruta"], ev["respuesta"] = "juego", "Ya estoy jugando"
            ev.cerrar()
            return True
        if not await self.loop.run_in_executor(A.EJECUTOR, preparar):
            return False

        def vigente():
            return "2048" in A._titulo_activo()

        self.jugador = juego2048.Jugador(
            enviar_tecla=lambda d: A.teclas(d) if vigente() else None,
            avisar=lambda s: self.indicador.mostrar(s, "trabajando", None))
        ev["ruta"], ev["respuesta"] = "juego", "Jugando 2048"
        ev.tiempo("total_desde_fin_voz", time.perf_counter() - ev["_t_fin_voz"])
        ev.cerrar()
        log(f"{VERDE}🎮 {texto}{FIN} → jugando 2048 (di \"acelera\", \"más lento\" o \"para\")")

        def jugar():
            fin = self.jugador.jugar(vigente)
            self.indicador.mostrar(fin, "listo")
            log(f"{GRIS}   🎮 {fin}{FIN}")
        threading.Thread(target=jugar, daemon=True, name="jugador").start()
        return True

    async def detener(self) -> int:
        """Corta lo que esté haciendo y vacía la fila (voz "para", botón ■ o Ctrl+Alt+P)."""
        if self.jugador:
            self.jugador.detener()
        vaciadas = 0
        while not self.fila.empty():
            self.fila.get_nowait(); self.fila.task_done(); vaciadas += 1
        if self.cerebro:
            await self.cerebro.interrumpir()
        self.indicador.quitar_resaltado()
        self.indicador.mostrar("Detenido", "error")
        log(f"{ROJO}■ detenido{FIN} {GRIS}({vaciadas} órdenes canceladas){FIN}")
        return vaciadas

    def conectar_botones(self, oido=None):
        """Botones del indicador y atajos globales: llegan desde otros hilos."""
        def silenciar():
            nuevo = not self.indicador.silenciado
            if oido is not None:
                oido.silenciado = nuevo
            self.indicador.poner_silencio(nuevo)
            log(f"{GRIS}   micrófono {'silenciado' if nuevo else 'activo'}{FIN}")

        async def responder_boton(si: bool):
            if si:
                r = await self.loop.run_in_executor(A.EJECUTOR, A.confirmar_señalado)
                self.indicador.mostrar(r or "Ya no hay nada señalado", "listo" if r else "info")
                log(f"{VERDE}✓ (botón Sí){FIN} → {r}")
            else:
                A.cancelar_señalado()
                self.indicador.mostrar("Cancelado", "info")
                log(f"{GRIS}   (botón No: cancelado){FIN}")

        self.indicador.al_si = lambda: asyncio.run_coroutine_threadsafe(responder_boton(True), self.loop)
        self.indicador.al_no = lambda: asyncio.run_coroutine_threadsafe(responder_boton(False), self.loop)
        self.indicador.al_silenciar = silenciar
        self.indicador.al_detener = lambda: asyncio.run_coroutine_threadsafe(self.detener(), self.loop)
        self.indicador.al_salir = lambda: self.loop.call_soon_threadsafe(self.salir.set)

    @staticmethod
    def _tiempos(ev) -> str:
        t = ev["tiempos_ms"]
        partes = []
        for k, nombre in (("stt", "voz→texto"), ("primera_accion", "1.ª acción"), ("acciones_listas", "acciones listas"),
                          ("total_desde_fin_voz", "total")):
            if k in t:
                partes.append(f"{nombre} {t[k]} ms")
        return " · ".join(partes)

    async def _carril_claude(self):
        while True:
            texto, ev, mapa_fut = await self.fila.get()
            try:
                if isinstance(mapa_fut, tuple) and mapa_fut[0] == "rapido":
                    await self._rapido(texto, ev, mapa_fut[1])
                    if ev.get("ruta") == "rapido":
                        continue   # ya se cerró el evento; finally marca task_done
                # Mapa leído por adelantado (si sigue vigente) y recortado a lo relevante para la orden.
                mapa, mapa_s = await self.loop.run_in_executor(A.EJECUTOR, _mapa_medido, texto)
                ev.tiempo("mapa", mapa_s)
                ev["controles_en_mapa"] = mapa.count("\n")
                ev["mapa"] = mapa            # lo que Claude "vio": clave para entender sus errores
                ev["ventana"] = mapa.split("\n", 1)[0]
                ev.captura("antes")
                self.indicador.oir(texto, final=True)
                self.indicador.mostrar("Pensando…", "pensando", None)
                log(f"{AMARILLO}🧠 {texto}{FIN}")
                t_inicio = time.perf_counter()
                r = await self.cerebro.ejecutar(texto, mapa, ev)
                espera = t_inicio - ev["_t_fin_voz"]
                ev.tiempo("antes_de_claude", espera)
                ev.tiempo("primera_accion", (espera + r["primera_accion"]) if r["primera_accion"] else None)
                ev.tiempo("acciones_listas", (espera + r["acciones_listas"]) if r["acciones_listas"] else None)
                ev.tiempo("total_desde_fin_voz", time.perf_counter() - ev["_t_fin_voz"])
                ev["respuesta"] = r["respuesta"]
                ev["claude"] = {k: r.get(k) for k in ("respuesta_completa", "turnos", "es_error", "uso", "modelo", "costo_usd")}
                if r.get("tokens"):
                    ev["tokens"] = r["tokens"]
                for a in ev["acciones"]:
                    log(f"{GRIS}   ↳ {a['herramienta']} {str(a['entrada'])[:90]} → {a['resultado'][:60]} ({a['ms']} ms){FIN}")
                log(f"   {r['respuesta']}  {GRIS}[{self._tiempos(ev)}]{FIN}")
                if r.get("tokens"):
                    log(f"{GRIS}   {tokens.linea_orden(r['tokens'])}{FIN}")
                if r["respuesta"].strip() in ("—", "-", "–") and not ev["acciones"]:
                    ev["ruta"] = "ignorada"                       # no era para el asistente: no molesta
                    self.indicador.mostrar("", "listo", volver_en_s=0.1)
                elif A.hay_señalado() and r["respuesta"].rstrip().endswith("?"):
                    self.indicador.preguntar(r["respuesta"])     # isla con botones Sí / No
                else:
                    self.indicador.mostrar(r["respuesta"], "listo")
                ev.captura("despues", 0.4)
            except Exception as e:
                ev["error"] = f"{e}\n{traceback.format_exc(limit=4)}"
                self.indicador.mostrar("Error", "error")
                log(f"{ROJO}   error: {e}{FIN}")
            finally:
                ev.cerrar()
                self.fila.task_done()


def _mapa_medido(orden: str = ""):
    t = time.perf_counter()
    m = experto.encabezado() + A.tomar_mapa(orden)
    return m, time.perf_counter() - t


async def modo_voz(asistente: Asistente, stt_fut):
    from concurrent.futures import ThreadPoolExecutor

    import numpy as np

    from voz import Oido, parece_incompleta
    loop = asyncio.get_running_loop()
    stt, stt_vivo = await stt_fut
    hilo_stt = ThreadPoolExecutor(max_workers=1, thread_name_prefix="stt")   # la GPU se usa de a uno
    reg = asistente.registro
    ind = asistente.indicador
    estado = {"stt_ocupado": False, "pendiente": None, "temporizador": None, "hablando": False,
              "parciales": 0}

    # --- transcripción en vivo mientras hablas (se descarta si la GPU está ocupada) ---
    async def parcial(audio):
        if estado["stt_ocupado"]:
            return
        estado["stt_ocupado"] = True
        try:
            previo = estado["pendiente"]
            if previo is not None:      # lo que dijiste antes de la pausa + lo que vas diciendo
                audio = np.concatenate([previo["audio"], np.zeros(3200, np.float32), audio])
            texto = await loop.run_in_executor(hilo_stt, stt_vivo.transcribir, audio, A.pista_voz())
            if texto and estado["hablando"]:
                estado["parciales"] += 1
                ind.oir(texto, final=False)
                # Jugando: "para" se obedece apenas se oye, sin esperar a que termines la frase.
                j = asistente.jugador
                if j and j.activo and re.match(r"^\W*(?:ya\W+)?(?:para|paralo|detente|det[eé]n|basta|alto|stop|deja de)\b",
                                               A.normalizar(texto)):
                    j.detener()
                    ind.mostrar("Detenido", "listo")
                    log(f"{VERDE}■ (en vivo) {texto}{FIN} → juego detenido")
        finally:
            estado["stt_ocupado"] = False

    def al_empezar():
        # Si había una frase a medias esperando, no se ejecuta mientras sigas hablando:
        # se unirá con lo que digas.
        estado["hablando"] = True
        if estado["pendiente"] is None:
            ind.oir("", final=False)

    def al_fin():
        estado["hablando"] = False

    async def procesar(audio, t_fin):
        t = estado["temporizador"]
        if t:
            t.cancel()
        previo = estado["pendiente"]
        estado["pendiente"] = None
        unida = previo is not None
        if unida:
            audio = np.concatenate([previo["audio"], np.zeros(3200, np.float32), audio])
        while estado["stt_ocupado"]:                 # espera a que termine un parcial en curso
            await asyncio.sleep(0.01)
        estado["stt_ocupado"] = True
        t0 = time.perf_counter()
        try:
            # Texto definitivo: modelo completo + pista con tu vocabulario y lo que hay en pantalla.
            # Además va tu frase anterior: Whisper acierta más cuando sabe de qué venías hablando.
            pista = A.pista_voz() + (" " + experto.terminos_para_voz() + "." if experto.terminos_para_voz() else "") \
                + (" " + estado["anterior"] if estado.get("anterior") else "")
            texto = await loop.run_in_executor(hilo_stt, stt.transcribir, audio, pista)
        finally:
            estado["stt_ocupado"] = False
        t_stt = time.perf_counter() - t0
        if texto:
            # Nombres mal oídos -> el nombre parecido que SÍ está en pantalla ("Exel" -> "Excel").
            ajustado = await loop.run_in_executor(A.EJECUTOR, A.corregir_con_pantalla, texto)
            if ajustado != texto:
                log(f"{GRIS}   ✎ {texto} → {ajustado}{FIN}")
                texto = ajustado
            estado["anterior"] = texto[-80:]

        # "Para." nunca es una frase a medias: es la orden de parar (antes se quedaba esperando).
        if texto and parece_incompleta(texto) and router.decidir(texto)[0] != "parar":
            # Te quedaste pensando: se muestra y se espera a que sigas (o se ejecuta tras la espera).
            estado["pendiente"] = {"audio": audio, "texto": texto, "t_fin": t_fin}
            ind.oir(texto + " …", final=False)
            ind.mostrar("Te escucho…", "escucha", None)
            log(f"{GRIS}   … (a medias, esperando) {texto}{FIN}")
            estado["temporizador"] = loop.call_later(config.ESPERA_FRASE_INCOMPLETA_S,
                                                     lambda: asyncio.ensure_future(vencio_espera()))
            return
        # Frase larga que va a Claude: un instante más por si solo pausaste para pensar. Si retomas,
        # se une con lo que sigue y se envía todo junto (antes se mandaban las dos mitades por separado).
        margen = getattr(config, "MARGEN_FRASE_LARGA_S", 0)
        if (margen and texto and len(texto.split()) >= 5 and router.decidir(texto)[0] == "claude"):
            estado["pendiente"] = {"audio": audio, "texto": texto, "t_fin": t_fin, "margen": True}
            ind.oir(texto + " …", final=False)
            estado["temporizador"] = loop.call_later(margen, lambda: asyncio.ensure_future(vencio_espera()))
            return
        await ejecutar(audio, texto, t_fin, t_stt, unida)

    async def vencio_espera():
        p = estado["pendiente"]
        if p is None:
            return
        if estado["hablando"]:          # sigues hablando: vuelve a mirar en un momento
            estado["temporizador"] = loop.call_later(0.4, lambda: asyncio.ensure_future(vencio_espera()))
            return
        estado["pendiente"] = None
        await ejecutar(p["audio"], p["texto"], p["t_fin"], 0.0, False, espero=not p.get("margen"))

    async def ejecutar(audio, texto, t_fin, t_stt, unida, espero=False):
        ev = reg.nuevo("voz")
        ev["_t_fin_voz"] = t_fin if not espero else time.perf_counter()
        reg.guardar_audio(ev, audio)
        ev.tiempo("stt", t_stt)
        ev["texto"] = texto
        ev["unida_tras_pausa"] = unida
        ev["ejecutada_tras_espera"] = espero
        ev["parciales_mostrados"] = estado["parciales"]
        estado["parciales"] = 0
        if not texto:
            ev["ruta"] = "vacia"
            ev["texto_crudo"] = getattr(stt, "ultimo_crudo", "")   # lo que se descartó como ruido
            ev.cerrar()
            ind.oir("", final=True)
            ind.mostrar("Escuchando…", "escucha", None)
            return
        ind.oir(texto, final=True)
        log(f"{GRIS}💬 {texto}{' (unida tras pausa)' if unida else ''}{' (quedó a medias)' if espero else ''}{FIN}")
        await asistente.orden(texto, ev, forzar_claude=espero)

    def _lanzar(coro):
        fut = asyncio.run_coroutine_threadsafe(coro, loop)
        fut.add_done_callback(lambda f: f.exception() and log(f"{ROJO}error: {f.exception()}{FIN}"))

    oido = Oido(al_tener_frase=lambda audio, t_fin: _lanzar(procesar(audio, t_fin)),
                al_parcial=lambda audio: _lanzar(parcial(audio)),
                al_empezar=al_empezar, al_fin=al_fin)
    asistente.conectar_botones(oido)
    oido.iniciar()
    activ = f" Empieza tus órdenes con: {', '.join(config.PALABRAS_ACTIVACION)}." if config.PALABRAS_ACTIVACION else ""
    asistente.indicador.mostrar("Escuchando…", "escucha", None)
    log(f"{VERDE}🎙  Escuchando. \"para\" detiene; \"eso estuvo mal\" marca un error. "
        f"Ctrl+Alt+M silencia, Ctrl+Alt+P detiene, ✕ en la píldora cierra.{activ}{FIN}")
    await asistente.salir.wait()
    log(f"{GRIS}Cerrando desde la píldora…{FIN}")


async def modo_texto(asistente: Asistente):
    log(f"{VERDE}⌨  Escribe órdenes (Enter para enviar). 'salir' para terminar.{FIN}")
    asistente.conectar_botones()
    loop = asyncio.get_running_loop()
    while True:
        linea = await loop.run_in_executor(None, sys.stdin.readline)
        if not linea or linea.strip().lower() in ("salir", "exit", "quit"):
            break
        if linea.startswith("#espera"):   # para pruebas automáticas: "#espera 3"
            await asistente.fila.join()
            await asyncio.sleep(float(linea.split()[1]))
            continue
        ev = asistente.registro.nuevo("texto")
        ev["_t_fin_voz"] = time.perf_counter()
        ev["texto"] = linea.strip()
        await asistente.orden(linea, ev)
    if asistente.cerebro:
        await asistente.fila.join()


async def principal():
    p = argparse.ArgumentParser()
    p.add_argument("--texto", action="store_true")
    p.add_argument("--sin-claude", action="store_true")
    args = p.parse_args()
    loop = asyncio.get_running_loop()
    stt_fut = None
    if not args.texto:
        # Whisper carga en la gráfica MIENTRAS se conecta Claude.
        from voz import Transcriptor, dispositivo_whisper, modelo_vivo
        disp = dispositivo_whisper().replace("CPU-OV", "CPU")
        log(f"{GRIS}Cargando voz a texto en {disp} (la primera vez descarga el modelo)…{FIN}")

        def cargar_stt():
            # Con gráfica: el modelo completo para el texto definitivo y el turbo para el texto en vivo.
            # Si ambos son el mismo (CPU), se carga una sola vez.
            final = Transcriptor(config.WHISPER_MODELO)
            vivo = final if final.nombre == modelo_vivo() else Transcriptor(modelo_vivo())
            log(f"{GRIS}Voz: '{final.nombre}' + '{vivo.nombre}' (en vivo) en {disp}{FIN}")
            return final, vivo
        stt_fut = loop.run_in_executor(None, cargar_stt)
    asistente = Asistente(usar_claude=not args.sin_claude)
    await asistente.iniciar()
    try:
        await (modo_texto(asistente) if args.texto else modo_voz(asistente, stt_fut))
    finally:
        if asistente.cerebro:
            await asistente.cerebro.cerrar()


if __name__ == "__main__":
    try:
        asyncio.run(principal())
    except KeyboardInterrupt:
        log("\nAdiós.")
