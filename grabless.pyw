"""Arranca Grabless sin ventana negra. Lo abre Grabless.exe o el acceso directo.
Lo que antes salía en la consola queda en logs/consola.txt; si algo falla al arrancar, se avisa con una ventana."""
import ctypes
import os
import runpy
import sys
import traceback

RAIZ = os.path.dirname(os.path.abspath(__file__))
os.chdir(RAIZ)
sys.path.insert(0, RAIZ)
os.environ["PYTHONIOENCODING"] = "utf-8"

# Una sola copia a la vez: si ya está abierto, no abre otra.
ctypes.windll.kernel32.CreateMutexW(None, False, "Local\\Grabless")
if ctypes.windll.kernel32.GetLastError() == 183:   # ERROR_ALREADY_EXISTS
    sys.exit(0)

os.makedirs("logs", exist_ok=True)
salida = open(os.path.join("logs", "consola.txt"), "w", encoding="utf-8", buffering=1)
sys.stdout = sys.stderr = salida
sys.argv = ["main.py"] + sys.argv[1:]
try:
    runpy.run_path("main.py", run_name="__main__")
except SystemExit:
    pass
except BaseException:
    traceback.print_exc()
    salida.flush()
    try:
        cola = open(os.path.join("logs", "consola.txt"), encoding="utf-8").read()[-700:]
    except OSError:
        cola = ""
    ctypes.windll.user32.MessageBoxW(None, "Grabless se cerró por un error:\n\n" + cola +
                                     "\n\nDetalle completo: logs\\consola.txt", "Grabless", 0x10)
