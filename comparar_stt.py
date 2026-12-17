"""Compara modelos de Whisper (OpenVINO, gráfica Intel) sobre los audios reales de una sesión.

  python comparar_stt.py [sesion] [--ids 1,2,3] [--modelos small-fp16,large-v3-turbo-int8]
Muestra, por audio: lo que se entendió en vivo y lo que entiende cada modelo, y el tiempo medio.
"""
import argparse
import glob
import json
import os
import statistics
import time
import warnings
import wave

os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
os.environ.setdefault("HF_HUB_DISABLE_PROGRESS_BARS", "1")
warnings.filterwarnings("ignore")

import numpy as np  # noqa: E402
import openvino_genai as og  # noqa: E402
from huggingface_hub import snapshot_download  # noqa: E402

AQUI = os.path.dirname(os.path.abspath(__file__))
PISTA_VIEJA = "Abre el bloc de notas. Escribe hola. Clic en guardar. Presiona enter."


def cargar(repo):
    ruta = os.path.join(AQUI, "modelos", f"whisper-{repo}-ov")
    if not os.path.exists(os.path.join(ruta, "openvino_encoder_model.xml")):
        ruta = snapshot_download(f"OpenVINO/whisper-{repo}-ov", local_dir=ruta)
    p = og.WhisperPipeline(ruta, "GPU")
    cfg = p.get_generation_config()
    cfg.language, cfg.task, cfg.return_timestamps = "<|es|>", "transcribe", False
    cfg.max_new_tokens = 80
    return p, cfg


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("sesion", nargs="?")
    ap.add_argument("--ids")
    ap.add_argument("--modelos", default="small-fp16,medium-int8,large-v3-turbo-int8")
    ap.add_argument("--pista", action="store_true", help="probar también con la pista vieja")
    a = ap.parse_args()
    ses = os.path.join(AQUI, "logs", a.sesion) if a.sesion else sorted(glob.glob(os.path.join(AQUI, "logs", "*")))[-1]
    ordenes = [json.loads(l) for l in open(os.path.join(ses, "eventos.jsonl"), encoding="utf-8")]
    ordenes = [o for o in ordenes if o.get("tipo") == "orden" and o.get("audio")]
    if a.ids:
        ids = {int(x) for x in a.ids.split(",")}
        ordenes = [o for o in ordenes if o["id"] in ids]
    audios = {}
    for o in ordenes:
        with wave.open(os.path.join(ses, o["audio"])) as w:
            audios[o["id"]] = (np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768).tolist()

    resultados = {o["id"]: {"en vivo": o.get("texto", "")} for o in ordenes}
    tiempos = {}
    for repo in a.modelos.split(","):
        t = time.perf_counter()
        p, cfg = cargar(repo)
        print(f"cargado {repo} en {time.perf_counter() - t:.1f}s", flush=True)
        p.generate(audios[ordenes[0]["id"]], cfg)
        variantes = [(repo, None)] + ([(repo + "+pista", PISTA_VIEJA)] if a.pista else [])
        for nombre, pista in variantes:
            try:
                cfg.initial_prompt = pista
            except Exception:
                pass
            ts = []
            for o in ordenes:
                t = time.perf_counter()
                resultados[o["id"]][nombre] = str(p.generate(audios[o["id"]], cfg)).strip()
                ts.append((time.perf_counter() - t) * 1000)
            tiempos[nombre] = (statistics.median(ts), max(ts))
        del p

    for i, r in resultados.items():
        print(f"\n#{i}")
        for k, v in r.items():
            print(f"   {k:28} {v[:110]!r}")
    print("\nTiempo por audio (ms):")
    for k, (med, mx) in tiempos.items():
        print(f"   {k:28} mediana {med:.0f}   máx {mx:.0f}")


if __name__ == "__main__":
    main()
