"""Registro de cada orden para poder evaluar y corregir.

Por sesión crea  logs/AAAA-MM-DD_HHMMSS/  con:
  eventos.jsonl   una línea por orden: texto oído, carril, acciones con resultados, tiempos, respuesta, errores
  audio/N.wav     lo que dijiste (para comparar contra lo que entendió)
  capturas/N_antes.jpg, N_despues.jpg   la pantalla antes y después
Revísalo con:  python revisar.py
"""
from __future__ import annotations

import datetime as dt
import json
import os
import threading
import time
import wave

import numpy as np

import config

RAIZ = os.path.join(os.path.dirname(os.path.abspath(__file__)), "logs")


class Evento(dict):
    def __init__(self, registro: "Registro", id_: int, origen: str):
        super().__init__(id=id_, hora=dt.datetime.now().isoformat(timespec="milliseconds"), origen=origen,
                         texto="", ruta=None, acciones=[], respuesta="", error=None, tiempos_ms={}, capturas=[])
        self._reg = registro
        self._t0 = time.perf_counter()

    def tiempo(self, nombre: str, segundos: float | None):
        if segundos is not None:
            self["tiempos_ms"][nombre] = round(segundos * 1000)

    def accion(self, herramienta: str, entrada, resultado, ms: float):
        self["acciones"].append({"herramienta": herramienta, "entrada": entrada,
                                 "resultado": str(resultado)[:500], "ms": round(ms)})

    def captura(self, etiqueta: str, retraso: float = 0.0):
        self._reg.captura(self, etiqueta, retraso)

    def cerrar(self):
        if getattr(self, "_cerrado", False):
            return
        self._cerrado = True
        self._reg.escribir(self)


class Registro:
    def __init__(self):
        self.dir = os.path.join(RAIZ, dt.datetime.now().strftime("%Y-%m-%d_%H%M%S"))
        os.makedirs(os.path.join(self.dir, "audio"), exist_ok=True)
        os.makedirs(os.path.join(self.dir, "capturas"), exist_ok=True)
        self._lock = threading.Lock()
        self._n = 0
        self.ultimo_cerrado: int | None = None
        self.escribir_linea({"tipo": "inicio", "hora": dt.datetime.now().isoformat(timespec="seconds"),
                             "config": {k: getattr(config, k) for k in dir(config) if k.isupper()}})

    def nuevo(self, origen: str) -> Evento:
        with self._lock:
            self._n += 1
            return Evento(self, self._n, origen)

    def guardar_audio(self, ev: Evento, audio: np.ndarray):
        if not config.GUARDAR_AUDIO:
            return
        ruta = os.path.join(self.dir, "audio", f"{ev['id']}.wav")
        ev["audio"] = os.path.relpath(ruta, self.dir)
        ev["duracion_audio_ms"] = round(len(audio) / 16)
        pcm = (np.clip(audio, -1, 1) * 32767).astype(np.int16).tobytes()

        def _w():
            with wave.open(ruta, "wb") as f:
                f.setnchannels(1); f.setsampwidth(2); f.setframerate(16000); f.writeframes(pcm)
        threading.Thread(target=_w, daemon=True).start()

    def captura(self, ev: Evento, etiqueta: str, retraso: float = 0.0):
        if not config.GUARDAR_CAPTURAS:
            return
        nombre = f"{ev['id']}_{etiqueta}.jpg"
        ev["capturas"].append(f"capturas/{nombre}")

        def _c():
            try:
                if retraso:
                    time.sleep(retraso)
                import acciones
                with open(os.path.join(self.dir, "capturas", nombre), "wb") as f:
                    f.write(acciones.captura_jpg())
            except Exception:
                pass
        threading.Thread(target=_c, daemon=True).start()

    def escribir(self, ev: Evento):
        ev.tiempo("registro_total", time.perf_counter() - ev._t0)
        self.ultimo_cerrado = ev["id"]
        self.escribir_linea({"tipo": "orden", **{k: v for k, v in ev.items() if not k.startswith("_")}})

    def evaluar(self, veredicto: str, nota: str = ""):
        self.escribir_linea({"tipo": "evaluacion", "orden": self.ultimo_cerrado, "veredicto": veredicto,
                             "nota": nota, "hora": dt.datetime.now().isoformat(timespec="seconds")})

    def escribir_linea(self, obj: dict):
        with self._lock:
            with open(os.path.join(self.dir, "eventos.jsonl"), "a", encoding="utf-8") as f:
                f.write(json.dumps(obj, ensure_ascii=False, default=str) + "\n")
