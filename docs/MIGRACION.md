# Migración desde Roboti CG a Madre CG

Para quien ya usa la versión anterior (la carpeta `_roboti_cg`, con `roboti_cg.py`) y quiere pasar a la nueva sin perder datos y sin que ningún secreto pase por el repositorio. Este es el único documento que nombra lo de antes: el resto del repositorio usa solo los nombres nuevos.

**Qué se conserva:** todo lo que hay en tus bóvedas (la migración no las toca), el historial de decisiones, la clave de Gmail y tu configuración. Cambian los nombres, el sitio de algunos ficheros y la forma de arrancar.

## 1. Qué ha cambiado de nombre

| Antes | Ahora |
|---|---|
| `roboti_cg.py` | El paquete `mother_hq/`, que se arranca con `python -m mother_hq` |
| `python roboti_cg.py --servir` | `python -m mother_hq`. Servir es lo normal y `--servir` ya no existe (la línea de órdenes lo rechaza) |
| `roboti-cg.html` | `mother-hq.html`, que ahora está en `/legado`. El panel nuevo (`index.html`) está en `/` y en `/madre` |
| `roboti_cg.json` | `mother_hq.json` (común, va en git) y `mother_hq.local.json` (solo tuyo, no va en git) |
| `Abrir Roboti CG.bat` | `Abrir Mother HQ.bat` |
| `abrir-roboti-cg.command` | `abrir-mother-hq.command` |
| `decisiones.jsonl`, junto al programa | `datos/decisiones.jsonl` |
| Variable `ROBOTI_GMAIL_CLAVE` | `MOTHER_HQ_GMAIL_CLAVE` |
| `window.ROBOTI_ESTADO`, en `estado.js` | `window.MOTHER_HQ_ESTADO`. Vuelve a generarlo con `python -m mother_hq --estatico` |
| Marcador `RUTA_A_ROBOTI_CG`, en `madre-cg.plist` | `RUTA_A_MOTHER_HQ` |

Si tenías un acceso directo o una tarea programada que apuntaba al `.bat` antiguo, créalo de nuevo con el nuevo. Si un flujo (por ejemplo, en n8n) ejecutaba `python roboti_cg.py --resumen`, cámbialo por `python -m mother_hq --resumen`.

## 2. Qué sigue con el nombre de antes

- **La carpeta del programa** puede seguir llamándose `_roboti_cg`: el programa no depende de su nombre. Si la renombras, hazlo con el servidor parado, cambia el nombre en el `.stignore` y repite en el Mac la instalación del `plist` (guarda la ruta).
- **Las carpetas `_roboti/`** de cada bóveda, con su `Panel.md` y los `.base`.
- **El asistente se sigue llamando Roboti**, y el nombre que ves en el panel es Madre CG.
- **El puerto 8770**, la etiqueta del servicio del Mac (`com.madre-cg.servidor`), el nombre del servidor MCP (`madre-cg`; si ya lo registraste en Claude Code no hay que hacer nada) y el fichero de la clave de Gmail (`.gmail_clave`).

## 3. Antes de empezar

Hazlo en este orden, en cada equipo:

1. **Pon al día el `.stignore` de Syncthing** (apartado 6), antes de crear ningún fichero nuevo. El `.stignore` no se sincroniza: hay que editarlo en el PC y en el Mac.
2. **Detén el servidor anterior.** `Abrir Mother HQ.bat` y `abrir-mother-hq.command` cierran el que esté en el 8770 al arrancar, pero conviene que no haya nada en marcha mientras se cambian los ficheros. En el Mac, el servicio se para (`launchctl unload`) en el apartado 5.
3. **Haz una copia de seguridad** de la carpeta `_roboti_cg` fuera de lo que sincroniza Syncthing (por ejemplo, en el Escritorio). Lo imprescindible son `.gmail_clave`, `roboti_cg.json` y `decisiones.jsonl`; lo demás se recupera con Git.

## 4. En el PC (Windows)

La carpeta `_roboti_cg` es un clon de este repositorio, así que se migra cambiando de rama. Cuando `feat/mvp` esté en GitHub (o fusionada en `main`; entonces usa `main`), en una consola de PowerShell:

```powershell
cd "<carpeta de las bóvedas>\_roboti_cg"
git status                                    # tiene que estar limpio
New-Item -ItemType Directory datos | Out-Null
Copy-Item decisiones.jsonl datos\
Copy-Item roboti_cg.json mother_hq.local.json
git fetch origin
git switch feat/mvp
```

**Las dos copias de antes del cambio de rama son obligatorias.** En la versión anterior `decisiones.jsonl` y `roboti_cg.json` estaban dentro de Git, y al cambiar de rama Git los borra de la carpeta (quedan en el historial, pero fuera de tu vista). `mother_hq.local.json` y `datos/` están en `.gitignore`: Git no los toca.

Si Git protesta por «cambios locales», has modificado algún fichero que seguía Git: mira `git status`. Ya tienes copia de `roboti_cg.json` y de `decisiones.jsonl`, así que puedes descartar ese cambio con `git restore <fichero>`.

Después:

1. **Revisa `mother_hq.local.json`.** Es tu antiguo `roboti_cg.json` tal cual (Gmail, Calendar, Claude, bóvedas…) y se mezcla sobre `mother_hq.json`. Si quieres ver también la bóveda del proyecto, añade `"Mother-hq-vault"` a `bovedas`: la lista de `mother_hq.local.json` sustituye a la de `mother_hq.json`, no se suma.
2. **Arranca** con `Abrir Mother HQ.bat`.
3. **Comprueba** con `python -m mother_hq --diagnostico`: tienen que salir tus bóvedas y las fuentes que tengas activas. En http://127.0.0.1:8770/ tiene que abrirse el panel nuevo con tus datos reales, y en `/legado`, el anterior.

`decisiones.jsonl` no necesita más pasos: ya está en `datos/`, con todo tu historial. Si lo dejaras junto al programa y `datos/decisiones.jsonl` no existiera, el programa lo copiaría solo la primera vez que arranca. La copia de `datos/` no se vuelve a tocar. Los hábitos, las tareas sueltas, los apuntes y las sesiones de foco empiezan de cero: esos datos son nuevos y se guardan en `datos/estado.json`.

## 5. En el Mac Mini

Con la carpeta sincronizada por Syncthing, el Mac recibe los ficheros nuevos y borra los de antes. Haz esto en la carpeta del programa:

**1. Antes de que llegue el cambio, para el servicio de antes.** Si no, launchd intentará arrancar un `roboti_cg.py` que ya no existe, una y otra vez:

```bash
launchctl unload ~/Library/LaunchAgents/com.madre-cg.servidor.plist
```

Si dice que no encuentra el servicio, es que no estaba instalado: sigue.

**2. Cuando Syncthing termine, prepara la carpeta:**

```bash
cd "<carpeta de las bóvedas>/_roboti_cg"
chmod +x abrir-mother-hq.command
cp mother_hq.local.ejemplo.json mother_hq.local.json
```

- `chmod +x` hace falta una vez: Syncthing no conserva el permiso de ejecución de un fichero que viene de Windows. Si el cambio de rama lo haces con Git en el propio Mac, ya viene con él.
- `mother_hq.local.json` es de este equipo y no se sincroniza. Edítalo con lo que quieras activar aquí (Gmail, Claude, Calendar y, si quieres el bot, Telegram). Tu antiguo `roboti_cg.json` lo habrá borrado Syncthing: copia los valores del PC.
- `.gmail_clave` sigue donde estaba y con el mismo formato. Si la guardabas en la variable `ROBOTI_GMAIL_CLAVE`, renómbrala a `MOTHER_HQ_GMAIL_CLAVE`.
- `decisiones.jsonl` sigue junto al programa si estaba en el `.stignore`: la primera vez que arranca se copia solo a `datos/`.

**3. Comprueba y vuelve a instalar el servicio** (con el mismo nombre de antes, pero apuntando al programa nuevo):

```bash
python3 -m mother_hq --diagnostico
sed "s|RUTA_A_MOTHER_HQ|$PWD|g" madre-cg.plist > ~/Library/LaunchAgents/com.madre-cg.servidor.plist
launchctl load ~/Library/LaunchAgents/com.madre-cg.servidor.plist
```

Los errores quedan en `/tmp/madre-cg.log`. Con el servicio cargado, `curl http://127.0.0.1:8770/api/diagnostico` tiene que responder. Si en el Mac tienes tu propia copia del repositorio en lugar de la sincronizada, cambia allí de rama con los comandos del apartado 4 y sigue desde el punto 2.

## 6. Syncthing

Lo recomendado es que **cada equipo guarde lo suyo**: ni la clave, ni el token, ni la configuración local, ni los datos propios viajan entre el PC y el Mac. Añade estas líneas al `.stignore` de la carpeta raíz que sincronizas, en **cada** equipo:

```
**/_roboti_cg/.gmail_clave
**/_roboti_cg/.telegram_token
**/_roboti_cg/mother_hq.local.json
**/_roboti_cg/datos
**/_roboti_cg/decisiones.jsonl
**/_roboti_cg/estado.js
```

- Las tres primeras guardan secretos y configuración de cada equipo. La carpeta `datos/` (hábitos, tareas sueltas, apuntes, foco y registro de decisiones) queda también separada: el PC y el Mac Mini llevan su propio estado. `decisiones.jsonl` y `estado.js` son lo de antes y lo generado.
- Si prefieres un único estado compartido, quita `datos` de la lista, pero no abras el panel en los dos equipos a la vez: Syncthing crearía ficheros de conflicto y podrías perder cambios.
- Si Syncthing también sincroniza `.git`, haz los cambios de rama desde un solo equipo, o ignora `.git` y hazlos en cada uno.

## 7. Telegram

El bot es nuevo y viene apagado. Lo único que tenías antes era `--resumen`. Para activarlo (una vez, en el Mac Mini) sigue el apartado 10 de la [guía del piloto](../GUIA-PILOTO.md). El token va en `.telegram_token` o en `MOTHER_HQ_TELEGRAM_TOKEN`, nunca en `mother_hq.json`, y no hay que subirlo a Git ni sincronizarlo.

## 8. Volver atrás

En el PC, y sin perder lo nuevo (`datos/` y `mother_hq.local.json` no se tocan):

```powershell
git switch feat/servidor-unico-mcp
```

Eso devuelve `roboti_cg.py`, `roboti_cg.json` y la última versión guardada de `decisiones.jsonl`. Si ya habías apuntado decisiones con la versión nueva y quieres conservarlas, copia `datos\decisiones.jsonl` sobre `decisiones.jsonl`. En el Mac, para el servicio nuevo (`unload`) y vuelve a instalar el de antes, con el marcador de antes:

```bash
launchctl unload ~/Library/LaunchAgents/com.madre-cg.servidor.plist
sed "s|RUTA_A_ROBOTI_CG|$PWD|g" madre-cg.plist > ~/Library/LaunchAgents/com.madre-cg.servidor.plist
launchctl load ~/Library/LaunchAgents/com.madre-cg.servidor.plist
```
