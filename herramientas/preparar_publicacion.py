"""Arma una copia LIMPIA del proyecto para subirla a un repositorio público y la revisa.

    python herramientas/preparar_publicacion.py  [carpeta_destino]

Copia solo el código y la documentación (nunca logs/, conocimiento/, modelos/, config_local.py…) y
busca en la copia correos, rutas de usuario, claves de API y tokens. Si encuentra algo, lo lista y
termina con error: no subas la copia hasta que la revisión salga limpia.
Puedes añadir textos propios a vigilar (tu nombre, tu correo…) en un archivo FUERA del repositorio
y pasarlo con la variable de entorno PRIVADO_EXTRA=ruta\\al\\archivo.txt (una palabra por línea).
"""
import os
import re
import shutil
import sys

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DESTINO = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.path.join(RAIZ, "..", "publicar"))

INCLUIR = ["acciones.py", "cerebro.py", "comprension.py", "config.py", "experto.py", "indicador.py",
           "juego2048.py", "main.py", "recursos.py", "registro.py", "revisar.py", "router.py", "tokens.py",
           "voz.py", "textos.py", "ingles.py", "comparar_stt.py", "iniciar.bat", "instalar.bat", "instalador.pyw", "grabless.pyw", "herramientas/lanzador.cs", "herramientas/compilar_lanzador.bat", "requirements.txt", ".gitignore", ".gitattributes",
           "README.md", "README.es.md", "SECURITY.md", "LICENSE", "NOTICE",
           "docs/index.html", "docs/.nojekyll", "docs/logo.svg", "docs/logo.png", "docs/favicon.png",
           "docs/grabless.ico", "docs/diagrama_es.svg", "docs/diagrama_en.svg", "docs/demo.mp4",
           "docs/demo_en.mp4", "docs/demo_portada.jpg", "docs/demo_en_portada.jpg",
           "herramientas/preparar_publicacion.py", "herramientas/logo.py", "herramientas/diagrama.py",
           "herramientas/video_demo.py", "herramientas/narracion.py", "herramientas/tarjeta_social.py",
           "docs/social/grabless_es.png", "docs/social/grabless_en.png", "docs/social/grabless_github.png",
           "docs/social/grabless_es_cuadrado.png", "docs/social/grabless_en_cuadrado.png"]

# Imágenes y vídeos: se revisan sus bytes en busca de rutas de usuario y textos privados (metadatos).
BINARIOS = {".png", ".jpg", ".ico", ".mp4"}

PATRONES = {
    "correo": re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"),
    "ruta de usuario": re.compile(r"[A-Za-z]:[\\/]+Users[\\/]+(?!<|%|\{|Public)[^\\/\s\"']+", re.I),
    "clave Anthropic": re.compile(r"sk-ant-[A-Za-z0-9_-]{10,}"),
    "token GitHub": re.compile(r"gh[pousr]_[A-Za-z0-9]{20,}"),
    "clave genérica": re.compile(r"(?i)(api[_-]?key|secret|password|token)\s*[:=]\s*['\"][^'\"]{12,}['\"]"),
}
PERMITIDOS = {"noreply@anthropic.com"}


def copiar():
    if os.path.exists(DESTINO):
        shutil.rmtree(DESTINO)
    faltan = []
    for rel in INCLUIR:
        src = os.path.join(RAIZ, rel)
        if not os.path.exists(src):
            faltan.append(rel)
            continue
        dst = os.path.join(DESTINO, rel)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copy2(src, dst)
    return faltan


def revisar():
    extra = []
    ruta_extra = os.environ.get("PRIVADO_EXTRA")
    if ruta_extra and os.path.exists(ruta_extra):
        extra = [l.strip().lower() for l in open(ruta_extra, encoding="utf-8") if l.strip()]
    hallazgos, total = [], 0
    for base, _, archivos in os.walk(DESTINO):
        for a in archivos:
            ruta = os.path.join(base, a)
            total += os.path.getsize(ruta)
            rel = os.path.relpath(ruta, DESTINO)
            if os.path.splitext(a)[1].lower() in BINARIOS:
                crudo = open(ruta, "rb").read().decode("latin-1")
                if PATRONES["ruta de usuario"].search(crudo):
                    hallazgos.append((rel, 0, "ruta de usuario en metadatos", ""))
                for e in extra:
                    if e in crudo.lower():
                        hallazgos.append((rel, 0, "texto privado en metadatos", e[:3] + "…"))
                continue
            try:
                texto = open(ruta, encoding="utf-8").read()
            except UnicodeDecodeError:
                hallazgos.append((rel, 0, "archivo binario", "")); continue
            for n, linea in enumerate(texto.splitlines(), 1):
                for nombre, pat in PATRONES.items():
                    for m in pat.finditer(linea):
                        if m.group(0).lower() not in PERMITIDOS:
                            hallazgos.append((rel, n, nombre, m.group(0)[:6] + "…"))
                low = linea.lower()
                for e in extra:
                    if e in low:
                        hallazgos.append((rel, n, "texto privado", e[:3] + "…"))
    return hallazgos, total


if __name__ == "__main__":
    faltan = copiar()
    hallazgos, total = revisar()
    print(f"Copia en: {DESTINO}  ({total / 1024:.0f} KB)")
    if faltan:
        print("No existen (se omitieron):", ", ".join(faltan))
    if hallazgos:
        print(f"\n{len(hallazgos)} posibles datos privados. Revisa antes de subir:")
        for rel, n, tipo, muestra in hallazgos:
            print(f"  {rel}:{n}  {tipo}  {muestra}")
        sys.exit(1)
    print("Revisión limpia: sin correos, rutas de usuario, claves ni tokens.")
