"""Dibuja el diagrama "oír, decidir, actuar" en docs/diagrama_es.svg y docs/diagrama_en.svg.

    python herramientas/diagrama.py
"""
import os
from xml.sax.saxutils import escape

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

T = {
    "es": dict(
        oir="1 · OÍR", decidir="2 · DECIDIR", actuar="3 · ACTUAR",
        mic="Micrófono", mic2="hablas sin parar",
        vad="Detector de voz", vad2="corta cada frase · ignora el ruido",
        stt="Whisper en tu PC", stt2="GPU Intel u otra CPU · sin internet",
        stt3="turbo → texto en vivo", stt4="large-v3 → texto final",
        corrige="se corrige mientras hablas",
        isla="La isla", isla2="lo que oyó · respuesta corta", isla3="pasos y estado", isla4="silenciar · parar · salir",
        frase="frase",
        router="Router local", router2="reglas en Python · ~1 ms · 0 tokens", router3="corrige palabras mal oídas",
        router4="«para» lo detiene todo",
        conocida="orden conocida",
        rapida="Vía rápida", rapida2="abrir, bajar, pestañas, atajos,", rapida3="clic por nombre, búsquedas web",
        rapida4="0 tokens · ~0,2 s",
        pensar="necesita pensar",
        claude="Claude (Agent SDK)", claude2="tu cuenta de Claude o una API key", claude3="sin terminal ni archivos",
        claude4="solo aquí se gastan tokens",
        pantalla="Tus programas", pantalla2="navegador, apps, juegos", pantalla3="ves el ratón moverse",
        acc="Acciones en Windows", acc2="UI Automation: botones reales", acc3="ratón visible · teclado · atajos",
        acc4="comprueba antes de cada clic", acc5="bloqueos de seguridad en código",
        clic="clic / teclas", directo="directo",
        herr="Herramientas «pc» (MCP)", herr2="mapa · clic · escribir · teclas", herr3="buscar · señalar y preguntar",
        pide="pide", ejecuta="ejecuta",
        comp="ENTENDER LA PANTALLA · sin tokens", mapa="Mapa de pantalla", mapa2="cada botón con número",
        mapa3="y su zona: barra, panel,", mapa4="centro, diálogo",
        mem="Memoria de efectos", mem2="aprende qué hace cada clic", mem3="«Pull requests → /pulls»",
        mem4="lo sabe antes de pulsar",
        ficha="Ficha de cada página", ficha2="para qué sirve y su jerga", ficha3="una vez por tipo de página",
        ficha4="luego se reusa gratis",
        contexto="contexto para decidir", aprende="aprende",
        reg="Registros (opcionales)", reg2="ruta, tiempo y tokens", reg3="solo en tu PC", reg4="«revisa» → mejoras",
        pie="Lo oscuro es la única vía que usa la nube (Claude). Todo lo demás corre en tu PC.",
    ),
    "en": dict(
        oir="1 · HEAR", decidir="2 · DECIDE", actuar="3 · ACT",
        mic="Microphone", mic2="you talk without stopping",
        vad="Voice detector", vad2="splits phrases · ignores noise",
        stt="Whisper on your PC", stt2="Intel GPU or CPU · offline",
        stt3="turbo → live text", stt4="large-v3 → final text",
        corrige="fixes itself as you speak",
        isla="The island", isla2="what it heard · short reply", isla3="steps and status", isla4="mute · stop · quit",
        frase="phrase",
        router="Local router", router2="Python rules · ~1 ms · 0 tokens", router3="fixes misheard words",
        router4="“stop” halts everything",
        conocida="known command",
        rapida="Fast lane", rapida2="open, scroll, tabs, shortcuts,", rapida3="click by name, web search",
        rapida4="0 tokens · ~0.2 s",
        pensar="needs thinking",
        claude="Claude (Agent SDK)", claude2="your Claude account or an API key", claude3="no terminal, no files",
        claude4="the only place tokens are spent",
        pantalla="Your apps", pantalla2="browser, apps, games", pantalla3="you see the mouse move",
        acc="Windows actions", acc2="UI Automation: real buttons", acc3="visible mouse · keyboard · shortcuts",
        acc4="checks before every click", acc5="safety blocks in code",
        clic="click / keys", directo="direct",
        herr="“pc” tools (MCP)", herr2="map · click · type · keys", herr3="search · point and ask",
        pide="asks", ejecuta="runs",
        comp="UNDERSTANDING THE SCREEN · no tokens", mapa="Screen map", mapa2="every button numbered",
        mapa3="with its area: toolbar, panel,", mapa4="content, dialog",
        mem="Effect memory", mem2="learns what each click does", mem3="“Pull requests → /pulls”",
        mem4="knows before clicking",
        ficha="Page card", ficha2="what it is for, its jargon", ficha3="once per kind of page",
        ficha4="then reused for free",
        contexto="context to decide", aprende="learns",
        reg="Logs (optional)", reg2="route, time and tokens", reg3="only on your PC", reg4="“review” → fixes",
        pie="The dark path is the only one that uses the cloud (Claude). Everything else runs on your PC.",
    ),
}

PLANTILLA = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 830" role="img" aria-label="{oir} {decidir} {actuar}">
<defs>
<marker id="a" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0 0L10 5L0 10z" fill="#3d4450"/></marker>
<marker id="n" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0 0L10 5L0 10z" fill="#e8743b"/></marker>
</defs>
<rect width="1200" height="830" rx="28" fill="#ffffff"/>
<g font-family="Segoe UI, Inter, system-ui, sans-serif" fill="#1d2129">
<text x="50" y="48" font-size="15" font-weight="700" fill="#2f81f7">{oir}</text>
<text x="420" y="48" font-size="15" font-weight="700" fill="#2f81f7">{decidir}</text>
<text x="860" y="48" font-size="15" font-weight="700" fill="#2f81f7">{actuar}</text>
<line x1="370" y1="30" x2="370" y2="560" stroke="#e3e6eb"/>
<line x1="800" y1="30" x2="800" y2="560" stroke="#e3e6eb"/>

<rect x="50" y="70" width="270" height="60" rx="14" fill="#f6f8fa" stroke="#d6dbe1"/>
<text x="185" y="97" text-anchor="middle" font-size="15" font-weight="600">{mic}</text>
<text x="185" y="116" text-anchor="middle" font-size="12" fill="#5b6472">{mic2}</text>
<line x1="185" y1="130" x2="185" y2="164" stroke="#3d4450" marker-end="url(#a)"/>
<rect x="50" y="166" width="270" height="60" rx="14" fill="#f6f8fa" stroke="#d6dbe1"/>
<text x="185" y="193" text-anchor="middle" font-size="15" font-weight="600">{vad}</text>
<text x="185" y="212" text-anchor="middle" font-size="12" fill="#5b6472">{vad2}</text>
<line x1="185" y1="226" x2="185" y2="260" stroke="#3d4450" marker-end="url(#a)"/>
<rect x="50" y="262" width="270" height="104" rx="14" fill="#eef5ff" stroke="#58a6ff" stroke-width="2"/>
<text x="185" y="290" text-anchor="middle" font-size="15" font-weight="600">{stt}</text>
<text x="185" y="310" text-anchor="middle" font-size="12" fill="#5b6472">{stt2}</text>
<text x="185" y="334" text-anchor="middle" font-size="12">{stt3}</text>
<text x="185" y="352" text-anchor="middle" font-size="12">{stt4}</text>
<line x1="185" y1="366" x2="185" y2="420" stroke="#3d4450" stroke-dasharray="4 4" marker-end="url(#a)"/>
<text x="195" y="398" font-size="12" fill="#5b6472">{corrige}</text>
<rect x="50" y="422" width="270" height="110" rx="40" fill="#111111"/>
<circle cx="86" cy="452" r="6" fill="#3fb950"/>
<text x="185" y="457" text-anchor="middle" font-size="15" font-weight="600" fill="#ffffff">{isla}</text>
<text x="185" y="479" text-anchor="middle" font-size="12" fill="#c9d1d9">{isla2}</text>
<text x="185" y="497" text-anchor="middle" font-size="12" fill="#c9d1d9">{isla3}</text>
<text x="185" y="517" text-anchor="middle" font-size="12" fill="#58a6ff">{isla4}</text>

<line x1="320" y1="314" x2="418" y2="314" stroke="#3d4450" stroke-width="2" marker-end="url(#a)"/>
<text x="330" y="304" font-size="12" fill="#5b6472">{frase}</text>

<rect x="420" y="262" width="320" height="104" rx="14" fill="#ffffff" stroke="#3d4450" stroke-width="2"/>
<text x="580" y="292" text-anchor="middle" font-size="15" font-weight="600">{router}</text>
<text x="580" y="314" text-anchor="middle" font-size="12" fill="#5b6472">{router2}</text>
<text x="580" y="334" text-anchor="middle" font-size="12" fill="#5b6472">{router3}</text>
<text x="580" y="352" text-anchor="middle" font-size="12" fill="#5b6472">{router4}</text>

<line x1="580" y1="262" x2="580" y2="182" stroke="#3d4450" stroke-width="2" marker-end="url(#a)"/>
<text x="590" y="228" font-size="12" fill="#5b6472">{conocida}</text>
<rect x="420" y="80" width="320" height="100" rx="14" fill="#e9f8ee" stroke="#3fb950" stroke-width="2"/>
<text x="580" y="110" text-anchor="middle" font-size="15" font-weight="600" fill="#116329">{rapida}</text>
<text x="580" y="132" text-anchor="middle" font-size="12" fill="#116329">{rapida2}</text>
<text x="580" y="150" text-anchor="middle" font-size="12" fill="#116329">{rapida3}</text>
<text x="580" y="168" text-anchor="middle" font-size="12" font-weight="700" fill="#116329">{rapida4}</text>

<line x1="580" y1="366" x2="580" y2="420" stroke="#e8743b" stroke-width="2" marker-end="url(#n)"/>
<text x="590" y="398" font-size="12" fill="#5b6472">{pensar}</text>
<rect x="420" y="422" width="320" height="110" rx="14" fill="#111111"/>
<text x="580" y="452" text-anchor="middle" font-size="15" font-weight="600" fill="#ffffff">{claude}</text>
<text x="580" y="474" text-anchor="middle" font-size="12" fill="#c9d1d9">{claude2}</text>
<text x="580" y="492" text-anchor="middle" font-size="12" fill="#c9d1d9">{claude3}</text>
<text x="580" y="514" text-anchor="middle" font-size="12" font-weight="600" fill="#f0a36b">{claude4}</text>

<rect x="860" y="80" width="300" height="100" rx="14" fill="#f6f8fa" stroke="#d6dbe1"/>
<text x="1010" y="112" text-anchor="middle" font-size="15" font-weight="600">{pantalla}</text>
<text x="1010" y="134" text-anchor="middle" font-size="12" fill="#5b6472">{pantalla2}</text>
<text x="1010" y="152" text-anchor="middle" font-size="12" fill="#5b6472">{pantalla3}</text>

<rect x="860" y="250" width="300" height="130" rx="14" fill="#ffffff" stroke="#3d4450" stroke-width="2"/>
<text x="1010" y="280" text-anchor="middle" font-size="15" font-weight="600">{acc}</text>
<text x="1010" y="304" text-anchor="middle" font-size="12" fill="#5b6472">{acc2}</text>
<text x="1010" y="324" text-anchor="middle" font-size="12" fill="#5b6472">{acc3}</text>
<text x="1010" y="344" text-anchor="middle" font-size="12" fill="#5b6472">{acc4}</text>
<text x="1010" y="364" text-anchor="middle" font-size="12" fill="#5b6472">{acc5}</text>
<line x1="1010" y1="250" x2="1010" y2="182" stroke="#3d4450" stroke-width="2" marker-end="url(#a)"/>
<text x="1020" y="222" font-size="12" fill="#5b6472">{clic}</text>

<path d="M740 130 H800 Q820 130 820 150 V290 Q820 300 830 300 H858" fill="none" stroke="#3fb950" stroke-width="2" marker-end="url(#a)"/>
<text x="752" y="120" font-size="12" fill="#5b6472">{directo}</text>

<rect x="860" y="422" width="300" height="110" rx="14" fill="#fff6ef" stroke="#e8743b" stroke-width="2"/>
<text x="1010" y="452" text-anchor="middle" font-size="15" font-weight="600">{herr}</text>
<text x="1010" y="474" text-anchor="middle" font-size="12" fill="#5b6472">{herr2}</text>
<text x="1010" y="492" text-anchor="middle" font-size="12" fill="#5b6472">{herr3}</text>
<line x1="740" y1="477" x2="858" y2="477" stroke="#e8743b" stroke-width="2" marker-end="url(#n)"/>
<text x="752" y="467" font-size="12" fill="#5b6472">{pide}</text>
<line x1="1010" y1="422" x2="1010" y2="382" stroke="#3d4450" stroke-width="2" marker-end="url(#a)"/>
<text x="1020" y="408" font-size="12" fill="#5b6472">{ejecuta}</text>

<rect x="40" y="596" width="830" height="170" rx="18" fill="#f6f8fa"/>
<text x="60" y="624" font-size="14" font-weight="700" fill="#2f81f7">{comp}</text>
<rect x="60" y="640" width="250" height="110" rx="14" fill="#ffffff" stroke="#d6dbe1"/>
<text x="185" y="668" text-anchor="middle" font-size="14" font-weight="600">{mapa}</text>
<text x="185" y="690" text-anchor="middle" font-size="12" fill="#5b6472">{mapa2}</text>
<text x="185" y="708" text-anchor="middle" font-size="12" fill="#5b6472">{mapa3}</text>
<text x="185" y="726" text-anchor="middle" font-size="12" fill="#5b6472">{mapa4}</text>
<rect x="330" y="640" width="250" height="110" rx="14" fill="#ffffff" stroke="#d6dbe1"/>
<text x="455" y="668" text-anchor="middle" font-size="14" font-weight="600">{mem}</text>
<text x="455" y="690" text-anchor="middle" font-size="12" fill="#5b6472">{mem2}</text>
<text x="455" y="708" text-anchor="middle" font-size="12" fill="#5b6472">{mem3}</text>
<text x="455" y="726" text-anchor="middle" font-size="12" fill="#5b6472">{mem4}</text>
<rect x="600" y="640" width="250" height="110" rx="14" fill="#ffffff" stroke="#d6dbe1"/>
<text x="725" y="668" text-anchor="middle" font-size="14" font-weight="600">{ficha}</text>
<text x="725" y="690" text-anchor="middle" font-size="12" fill="#5b6472">{ficha2}</text>
<text x="725" y="708" text-anchor="middle" font-size="12" fill="#5b6472">{ficha3}</text>
<text x="725" y="726" text-anchor="middle" font-size="12" fill="#5b6472">{ficha4}</text>
<path d="M580 596 V534" fill="none" stroke="#3d4450" stroke-width="2" marker-end="url(#a)"/>
<text x="590" y="572" font-size="12" fill="#5b6472">{contexto}</text>
<path d="M1100 380 Q1180 380 1180 470 V590 Q1180 610 1160 610 H872" fill="none" stroke="#3d4450" stroke-dasharray="4 4" marker-end="url(#a)"/>
<text x="1080" y="602" font-size="12" fill="#5b6472">{aprende}</text>

<rect x="900" y="630" width="260" height="120" rx="14" fill="#ffffff" stroke="#d6dbe1"/>
<text x="1030" y="660" text-anchor="middle" font-size="14" font-weight="600">{reg}</text>
<text x="1030" y="682" text-anchor="middle" font-size="12" fill="#5b6472">{reg2}</text>
<text x="1030" y="700" text-anchor="middle" font-size="12" fill="#5b6472">{reg3}</text>
<text x="1030" y="718" text-anchor="middle" font-size="12" fill="#5b6472">{reg4}</text>

<text x="600" y="800" text-anchor="middle" font-size="13" fill="#5b6472">{pie}</text>
</g>
</svg>
"""

if __name__ == "__main__":
    for idioma, textos in T.items():
        ruta = os.path.join(RAIZ, "docs", f"diagrama_{idioma}.svg")
        with open(ruta, "w", encoding="utf-8") as f:
            f.write(PLANTILLA.format(**{k: escape(v) for k, v in textos.items()}))
        print(ruta)
