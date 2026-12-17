"""Oído: micrófono siempre abierto, detección de fin de frase (VAD) y transcripción local."""
from __future__ import annotations

import collections
import re
import queue
import threading
import time

import numpy as np
import sounddevice as sd
import webrtcvad

import config
import textos

TASA = 16000
FRAME_MS = 30
FRAME = TASA * FRAME_MS // 1000

# Frases que Whisper "alucina" con ruido o silencio (medido con tus audios: "Gracias.", "de", "y", "¡Suscríbete!").
_ALUCINACIONES = ("amara.org", "subtitulos", "subtítulos", "gracias por ver", "suscríbete", "suscribete",
                  "no te dejes de ver", "suscribe al canal", "cc por ", "antarctica films")
# Colas que Whisper pega AL FINAL de una frase real ("…más eficiente. Gracias por ver el video."): se cortan
# solo esas, sin tirar lo que sí dijiste.
_COLAS = re.compile(r"[\s.,!¡?¿…]*(?:(?:gracias por ver(?: el v[ií]deo)?|subt[ií]tulos(?: realizados)? por [^.!?]*|"
                    r"cc por [^.!?]*|¡?suscr[ií]bete[^.!?]*|amara\.org[^.!?]*)[\s.,!¡?…]*)+$", re.I)
_RUIDO_EXACTO = {"gracias", "de", "y", "a", "e", "o", "adios", "adiós", "bye", "mm", "eh", "ah", "uh", "ok", "okay"}


def quitar_colas(texto: str) -> str:
    """Quita la despedida inventada del final y deja la frase real."""
    limpio = _COLAS.sub("", texto).strip()
    return limpio if limpio != texto.strip() else texto.strip()


def es_ruido(texto: str) -> bool:
    t = texto.lower().strip(" .,!¡?¿…")
    if not t or t in _RUIDO_EXACTO or any(a in t for a in _ALUCINACIONES):
        return True
    palabras = t.replace(",", " ").split()
    # Bucle de repetición ("no, no, no, no…"): pocas palabras distintas en una frase larga.
    return len(palabras) >= 8 and len(set(palabras)) <= 2


_A_MEDIAS = {"y", "o", "que", "de", "del", "la", "el", "los", "las", "un", "una", "a", "al", "en", "con", "para",
             "por", "pero", "porque", "como", "cuando", "donde", "entonces", "luego", "despues", "también",
             "tambien", "este", "esta", "eh", "em", "mm", "ehh", "mi", "tu", "su", "se", "me", "le", "lo", "ni",
             "sobre", "hasta", "desde", "ahora", "bueno", "ok", "estoy", "estaba", "voy", "iba", "quiero",
             "queria", "necesito", "puedo", "puedes", "tengo", "es", "son", "sea", "seria",
             "muy", "tan", "cual", "cuales", "sus", "mis", "tus",
             "ammm", "amm", "am", "emm", "mmm", "ehm", "osea", "digamos", "pues",
             # inglés
             "and", "or", "the", "a", "an", "to", "of", "in", "on", "with", "for", "but", "so", "because",
             "um", "uh", "umm", "uhm", "i", "i'm", "my", "your", "is", "are", "was", "want", "need", "then", "like"}
_VERBOS_SOLOS = {"abre", "abrir", "busca", "buscar", "escribe", "escribir", "ve", "vete", "pon", "cierra", "haz",
                 "dale", "clic", "click", "entra", "metete", "minimiza", "maximiza", "selecciona", "necesito",
                 "quiero", "puedes", "podrias", "ahora", "open", "search", "type", "go", "click", "close", "press",
                 "write", "find", "please"}


def parece_incompleta(texto: str) -> bool:
    """¿Te quedaste pensando a mitad de frase? ("abre…", "busca el…", "y luego…")."""
    t = texto.strip().lower()
    if not t:
        return False
    if t.endswith(("...", "…", ",")):
        return True
    import unicodedata
    t = "".join(c for c in unicodedata.normalize("NFD", t) if unicodedata.category(c) != "Mn")
    palabras = [p.strip(".,;:!?¡¿") for p in t.split()]
    palabras = [p for p in palabras if p]
    if not palabras:
        return False
    if palabras[-1] in _A_MEDIAS:
        return True
    return len(palabras) <= 2 and all(p in _VERBOS_SOLOS | _A_MEDIAS for p in palabras)


class Oido:
    """Entrega frases completas (audio float32 + momento en que terminaste de hablar) y, mientras
    hablas, el audio acumulado cada PARCIAL_MS para transcribir en vivo."""

    def __init__(self, al_tener_frase, al_parcial=None, al_empezar=None, al_fin=None):
        self.al_tener_frase = al_tener_frase
        self.al_parcial = al_parcial
        self.al_empezar = al_empezar
        self.al_fin = al_fin
        self.vad = webrtcvad.Vad(config.AGRESIVIDAD_VAD)
        self._q: queue.Queue[bytes] = queue.Queue()
        self._stream = None

    silenciado = False     # con el micrófono silenciado no se escucha nada (se descarta el audio)

    def _callback(self, datos, frames, tiempo, estado):
        if not self.silenciado:
            self._q.put(bytes(datos))

    def iniciar(self):
        self._stream = sd.RawInputStream(samplerate=TASA, blocksize=FRAME, channels=1, dtype="int16",
                                         callback=self._callback)
        self._stream.start()
        threading.Thread(target=self._bucle, daemon=True, name="vad").start()

    def _bucle(self):
        silencio_corto = config.SILENCIO_MS // FRAME_MS
        silencio_largo = getattr(config, "SILENCIO_LARGO_MS", config.SILENCIO_MS) // FRAME_MS
        larga = int(getattr(config, "FRASE_LARGA_S", 99) * 1000) // FRAME_MS
        cada_parcial = max(1, config.PARCIAL_MS // FRAME_MS)
        previo = collections.deque(maxlen=10)          # 300 ms antes de que empieces a hablar
        ventana = collections.deque(maxlen=5)
        frase, hablando, silencio, con_voz = [], False, 0, 0
        while True:
            f = self._q.get()
            voz = self.vad.is_speech(f, TASA)
            if not hablando:
                previo.append(f)
                ventana.append(voz)
                if sum(ventana) >= 3:
                    hablando, frase, silencio, con_voz = True, list(previo), 0, sum(ventana)
                    if self.al_empezar:
                        self.al_empezar()
                continue
            frase.append(f)
            con_voz += voz
            silencio = 0 if voz else silencio + 1
            if self.al_parcial and len(frase) % cada_parcial == 0 and silencio < 3 \
                    and con_voz * FRAME_MS >= config.MIN_VOZ_MS:
                self.al_parcial(np.frombuffer(b"".join(frase), np.int16).astype(np.float32) / 32768.0)
            # Órdenes cortas ("baja") se cortan rápido; al dictar algo largo, las pausas para pensar no cortan.
            silencio_max = silencio_largo if con_voz >= larga else silencio_corto
            if silencio >= silencio_max or len(frase) * FRAME_MS > config.MAX_FRASE_S * 1000:
                fin = time.perf_counter()
                hablando = False
                ventana.clear()
                if self.al_fin:
                    self.al_fin()
                if con_voz * FRAME_MS >= config.MIN_VOZ_MS:
                    audio = np.frombuffer(b"".join(frase), np.int16).astype(np.float32) / 32768.0
                    self.al_tener_frase(audio, fin)


_dispositivo = None


def dispositivo_whisper() -> str:
    """"AUTO" usa la gráfica Intel si OpenVINO la ve; si no, la CPU (también con OpenVINO, sin más descargas).
    "CPU" a secas usa faster-whisper, si está instalado."""
    global _dispositivo
    if _dispositivo:
        return _dispositivo
    d = str(config.WHISPER_DISPOSITIVO).upper()
    if d == "AUTO":
        try:
            import openvino as ov
            d = "GPU" if any(x.startswith("GPU") for x in ov.Core().available_devices) else "CPU-OV"
        except Exception:
            d = "CPU-OV"
    elif d == "CPU":
        try:
            import faster_whisper  # noqa: F401
        except ImportError:
            d = "CPU-OV"
    _dispositivo = d
    return d


def modelo_vivo() -> str:
    m = config.WHISPER_MODELO_VIVO
    return "large-v3-turbo-int8" if m == "auto" else m


class Transcriptor:
    """Whisper acelerado con OpenVINO en la gráfica Intel Arc / NPU, o faster-whisper en CPU.
    La pista es solo de NOMBRES (apps, sitios, pestañas), nunca órdenes completas: con "Abre el bloc de
    notas…" como pista, el ruido salía como "Abre." (medido)."""

    def __init__(self, modelo: str | None = None):
        dispositivo = dispositivo_whisper()
        modelo = modelo or config.WHISPER_MODELO
        if modelo == "auto":
            modelo = "large-v3-int8" if dispositivo == "GPU" else "large-v3-turbo-int8"
        self.nombre = modelo
        if dispositivo in ("GPU", "NPU", "CPU-OV"):
            dispositivo = "CPU" if dispositivo == "CPU-OV" else dispositivo
            import os
            import openvino_genai as og
            from huggingface_hub import snapshot_download
            os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
            repo = f"OpenVINO/whisper-{modelo}-ov"
            ruta = os.path.join(os.path.dirname(__file__), "modelos", repo.split("/")[1])
            if not os.path.exists(os.path.join(ruta, "openvino_encoder_model.xml")):   # los convertidos aquí no se bajan
                ruta = snapshot_download(repo, local_dir=ruta)
            # La caché guarda el modelo ya compilado para la GPU: los siguientes arranques son mucho más rápidos.
            cache = os.path.join(os.path.dirname(__file__), "modelos", "cache_gpu")
            os.makedirs(cache, exist_ok=True)
            try:
                self._ov = og.WhisperPipeline(ruta, dispositivo, CACHE_DIR=cache)
            except Exception:
                self._ov = og.WhisperPipeline(ruta, dispositivo)
            self._cfg = self._ov.get_generation_config()
            self._cfg.language = f"<|{textos.idioma()}|>"
            self._cfg.task = "transcribe"
            self._cfg.return_timestamps = False
            self._cfg.max_new_tokens = 80     # corta los bucles de repetición
        else:
            from faster_whisper import WhisperModel
            self._ov = None
            self.modelo = WhisperModel(modelo.split("-int")[0].split("-fp")[0], device="cpu", compute_type="int8",
                                       cpu_threads=config.WHISPER_HILOS)
        # Calentar: la primera transcripción siempre es más lenta.
        self.transcribir(np.zeros(TASA // 2, np.float32))

    def transcribir(self, audio: np.ndarray, pista: str | None = None) -> str:
        if self._ov is not None:
            try:
                self._cfg.initial_prompt = pista or None
            except Exception:
                pass
            texto = str(self._ov.generate(audio.tolist(), self._cfg)).strip()
        else:
            segmentos, _ = self.modelo.transcribe(
                audio, language=textos.idioma(), beam_size=1, best_of=1, temperature=0.0,
                without_timestamps=True, condition_on_previous_text=False, vad_filter=False,
            )
            texto = " ".join(s.text.strip() for s in segmentos if s.no_speech_prob < 0.6).strip()
        self.ultimo_crudo = texto
        texto = quitar_colas(texto)
        if pista and _repite_pista(texto, pista):
            return ""
        return "" if es_ruido(texto) else texto


def _repite_pista(texto: str, pista: str) -> bool:
    """Con ruido, Whisper a veces devuelve la pista misma: eso no es algo que dijiste."""
    t = [p.strip(".,!?¡¿").lower() for p in texto.split()]
    p = [x.strip(".,!?¡¿").lower() for x in pista.split()]
    if len(t) < 4:
        return False
    return any(t == p[i:i + len(t)] for i in range(len(p) - len(t) + 1))
