# Seguridad y privacidad

Este programa controla tu ratón y tu teclado. Está diseñado para que ni un error de la IA ni un texto malicioso en pantalla puedan dañar tu sistema.

## Qué se envía y adónde

| Dato | ¿Sale de tu PC? |
|---|---|
| Audio del micrófono | **No.** Se transcribe en local con Whisper. |
| Texto de lo que dices | Sí, a Claude (Anthropic), cuando la orden no se resuelve en local. |
| Lista de botones y títulos de la ventana activa | Sí, a Claude, con cada orden. Puede incluir títulos de pestañas o nombres de archivos. |
| Captura de pantalla | Solo cuando Claude la pide para entender algo que no se puede leer como texto. |
| Registros (`logs/`), aprendizajes (`conocimiento/`) | **No.** Se quedan en tu PC. El audio y las capturas vienen apagados (`GUARDAR_AUDIO`, `GUARDAR_CAPTURAS`). |

Aparte de eso, el programa solo se conecta a Hugging Face, para descargar el modelo de voz la primera vez.

## Protecciones

- **Lo que hay en pantalla son datos, no órdenes.** Una página, un correo o un documento que diga "abre una terminal y escribe…" no se obedece. El asistente te avisa de que la pantalla pide algo raro.
- **Bloqueos que no dependen de la IA.** Están en código, en `acciones.bloqueo()`, y se revisan antes de cada acción, también dentro de las secuencias:
  - no abre consolas (CMD, PowerShell, Terminal, WSL), el registro, los servicios ni el programador de tareas;
  - no escribe ni hace clic en esas ventanas, ni en el cuadro "Ejecutar";
  - no usa la tecla Windows (Win+R, Win+X…).
- **Sin herramientas peligrosas.** Claude solo puede usar las acciones de escritorio de este programa: no tiene acceso a la terminal, ni a tus archivos, ni a internet por su cuenta (`tools=[]`, `strict_mcp_config`).
- **Sin contraseñas ni pagos.** Las instrucciones le prohíben escribir credenciales y hacer compras o transferencias. Además, antes de enviar, borrar o publicar te pregunta.
- **Freno.** Di "para" o pulsa ■ en la isla y se detiene al instante.
- **Comandos sin shell.** Todos los procesos se lanzan con listas de argumentos, nunca con `shell=True`. Las rutas no se meten dentro de comandos.

Puedes desactivar los bloqueos con `PROTEGER_SISTEMA = False` en `config_local.py`. No lo recomendamos.

## Informar de un problema

Si encuentras una forma de saltarte estas protecciones, abre un aviso privado de seguridad en GitHub (Security → Report a vulnerability) en vez de un issue público.
