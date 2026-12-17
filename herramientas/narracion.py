"""Genera las voces del vídeo demo (narrador y usuaria) con edge-tts, con el tiempo de cada palabra.

    python herramientas/narracion.py            (los dos idiomas)

Escribe herramientas/.voces/<es|en>/<clave>.mp3 y <clave>.json  ([{"t": s, "d": s, "w": "palabra"}…]).
Necesita internet: edge-tts envía SOLO el texto del guion al servicio de voz de Microsoft.
"""
from __future__ import annotations

import asyncio
import json
import os

import edge_tts

AQUI = os.path.dirname(os.path.abspath(__file__))
CARPETA = os.path.join(AQUI, ".voces")

VOCES = {
    "es": {"narrador": dict(voice="es-MX-JorgeNeural", rate="-6%", pitch="-6Hz"),
           "usuaria": dict(voice="es-PA-MargaritaNeural", rate="+4%")},
    "en": {"narrador": dict(voice="en-US-ChristopherNeural", rate="-6%", pitch="-4Hz"),
           "usuaria": dict(voice="en-US-JennyNeural", rate="+4%")},
}

# clave: (quién, texto español, texto inglés)
GUION = {
    "n1": ("narrador", "Sin teclado. Sin ratón. Solo tu voz.", "No keyboard. No mouse. Just your voice."),
    "n2": ("narrador", "Esto es Grabless.", "This is Grabless."),
    "u1": ("usuaria", "Abre el navegador.", "Open the browser."),
    "u2": ("usuaria", "Busca recetas de arroz con pollo.", "Search chicken and rice recipes."),
    "n3": ("narrador", "Ves cada paso, en vivo.", "You see every step, live."),
    "u3": ("usuaria", "Abre la receta… mmm… la fácil.", "Open the recipe… umm… the easy one."),
    "n4": ("narrador", "¿Duda? Te señala y pregunta.", "Not sure? It points, and asks."),
    "u4": ("usuaria", "Sí.", "Yes."),
    "n5": ("narrador", "Órdenes simples, en menos de un segundo. Sin gastar tokens.",
           "Simple commands, in under a second. Zero tokens."),
    "n6": ("narrador", "Y tu voz nunca sale de tu PC.", "And your voice never leaves your PC."),
    "n7": ("narrador", "Grabless. Habla. Tu PC lo hace.", "Grabless. Talk. Your PC does it."),
}


async def una(idioma, clave):
    quien, es, en = GUION[clave]
    texto = es if idioma == "es" else en
    com = edge_tts.Communicate(texto, boundary="WordBoundary", **VOCES[idioma][quien])
    audio, palabras = bytearray(), []
    async for trozo in com.stream():
        if trozo["type"] == "audio":
            audio += trozo["data"]
        elif trozo["type"] == "WordBoundary":
            palabras.append({"t": trozo["offset"] / 1e7, "d": trozo["duration"] / 1e7, "w": trozo["text"]})
    base = os.path.join(CARPETA, idioma, clave)
    with open(base + ".mp3", "wb") as f:
        f.write(audio)
    with open(base + ".json", "w", encoding="utf-8") as f:
        json.dump({"quien": quien, "texto": texto, "palabras": palabras}, f, ensure_ascii=False)


async def main():
    for idioma in ("es", "en"):
        os.makedirs(os.path.join(CARPETA, idioma), exist_ok=True)
        await asyncio.gather(*(una(idioma, k) for k in GUION))
    print("Voces en", CARPETA)


if __name__ == "__main__":
    asyncio.run(main())
