# Migración a BISHOP

Para quien ya usa una versión anterior (Mother HQ, también llamada Madre CG, y antes Roboti CG con `roboti_cg.py`) y quiere pasar a BISHOP sin perder datos y sin que ningún secreto pase por el repositorio. Este es el único documento que nombra lo de antes: el resto del repositorio usa solo los nombres nuevos.

**Qué se conserva:** todo lo que hay en tus bóvedas (la migración no las toca), `datos/` (hábitos, tareas, apuntes, foco y `decisiones.jsonl`), la clave de Gmail y tu configuración. Cambian los nombres, el sitio de algunos ficheros y la forma de arrancar.

## 1. Qué ha cambiado de nombre

| Antes | Ahora |
|---|---|
| Madre CG, Mother HQ, Roboti (el asistente) | **BISHOP** (el panel y el asistente) |
| Repositorio `madre-cg` | `bishop` (GitHub redirige el nombre viejo; actualiza el remoto: `git remote set-url origin <url nueva>`) |
| Paquete `mother_hq/`, `python -m mother_hq` | `bishop/`, `python -m bishop` |
| `roboti_cg.py` y `roboti-cg.html` (versión aún anterior) | `python -m bishop` y `bishop-legado.html` |
| `mother_hq.json` | `bishop.json` (común, va en git) |
| `mother_hq.local.json` (o el antiguo `roboti_cg.json`) | `bishop.local.json` (solo tuyo, no va en git). **Renómbralo a mano: si no existe, BISHOP no verá tu Gmail, tu Calendar ni tu Telegram** |
| `mother-hq.html`, en `/legado` | `bishop-legado.html`, sigue en `/legado` |
| `/madre` y `GET /api/madre` | `/panel` y `GET /api/panel`; en las respuestas de escritura, el campo `madre` ahora es `panel` |
| `Abrir Mother HQ.bat`, `abrir-mother-hq.command` | `Abrir BISHOP.bat`, `abrir-bishop.command` |
| `madre-cg.plist` y marcador `RUTA_A_MOTHER_HQ` | `bishop.plist` y marcador `RUTA_A_BISHOP` |
| Servicio del Mac `com.madre-cg.servidor` | `com.bishop.servidor` |
| Tarea de Windows `MadreCG` (de `instalar-arranque-windows.ps1`) | `BISHOP`. Quita la vieja con `Unregister-ScheduledTask -TaskName "MadreCG" -Confirm:$false` y vuelve a ejecutar el script |
| Variables `MOTHER_HQ_RAIZ`, `_DATOS`, `_ESTADO`, `_GMAIL_CLAVE`, `_TELEGRAM_TOKEN` (y la antigua `ROBOTI_GMAIL_CLAVE`) | `BISHOP_RAIZ`, `BISHOP_DATOS`, `BISHOP_ESTADO`, `BISHOP_GMAIL_CLAVE`, `BISHOP_TELEGRAM_TOKEN` |
| `window.MOTHER_HQ_ESTADO`, en `estado.js` | `window.BISHOP_ESTADO`. Vuelve a generarlo con `python -m bishop --estatico` |
| Orden de Telegram «Roboti, dime status» | «BISHOP, dime status» |
| Bóveda `Mother-hq-vault` | `Bishop-vault`. Si la renombras, cambia también `bovedas` en `bishop.local.json` y el `.stignore` |
| Claves de `localStorage` del navegador (`madre-ac`, `roboti-ac`…) | `bishop-ac`, `bishop-acentos`, `bishop-trio`, `bishop-notas`, `bishop-vistas-grupo`. El acento elegido se pierde una vez y vuelve a Limón |
| Registro `/tmp/madre-cg.log` | `/tmp/bishop.log` |

## 2. Qué sigue con el nombre de antes

- **La carpeta del programa** puede seguir llamándose como antes (`_roboti_cg`, `madre-cg`…): el programa no depende de su nombre. Si la renombras, hazlo con el servidor parado, cambia el nombre en el `.stignore` y repite en el Mac la instalación del `plist` (guarda la ruta).
- **Las carpetas `_roboti/`** de cada bóveda, con su `Panel.md` y los `.base`: BISHOP no las lee; puedes dejarlas o borrarlas.
- **El puerto 8770** y el fichero de la clave de Gmail (`.gmail_clave`).
- **El nombre del servidor MCP registrado en Claude Code**: si ya lo registraste con el nombre anterior, sigue funcionando; para usar el nuevo, `claude mcp remove` el viejo y `claude mcp add` uno llamado `bishop`.

## 3. Antes de empezar

Hazlo en este orden, en cada equipo:

1. **Detén el servidor anterior.** En el Mac: `launchctl unload ~/Library/LaunchAgents/com.madre-cg.servidor.plist`. Si dice que no encuentra el servicio, no estaba instalado.
2. **Haz una copia de seguridad** de la carpeta del programa fuera de lo que sincroniza Syncthing. Lo imprescindible son `.gmail_clave`, `.telegram_token`, tu `*.local.json` y `datos/` (con `decisiones.jsonl`).
3. **Pon al día el `.stignore` de Syncthing** (apartado 6) antes de crear ningún fichero nuevo. El `.stignore` no se sincroniza: hay que editarlo en el PC y en el Mac.

## 4. En el PC (Windows)

```powershell
cd "<carpeta del programa>"
git status                                    # tiene que estar limpio
Copy-Item mother_hq.local.json bishop.local.json
git fetch origin
git switch main                               # o la rama que lleve el cambio de nombre
git pull
```

La copia `bishop.local.json` va **antes** del cambio de rama: el fichero antiguo estaba en `.gitignore` y Git no lo toca, pero así tienes ya el nuevo. `datos/` tampoco se toca.

Después:

1. **Revisa `bishop.local.json`.** Se mezcla sobre `bishop.json`. Si ves la bóveda del proyecto con su nombre anterior en `bovedas`, cámbialo por el actual: la lista de `bishop.local.json` sustituye a la de `bishop.json`, no se suma.
2. Si tenías la clave en una variable de entorno, renómbrala (`BISHOP_GMAIL_CLAVE`, `BISHOP_TELEGRAM_TOKEN`).
3. **Arranca** con `Abrir BISHOP.bat`.
4. **Comprueba** con `python -m bishop --diagnostico`: tienen que salir tus bóvedas y las fuentes activas. En http://127.0.0.1:8770/ tiene que abrirse el panel con tus datos reales, y en `/legado`, el panel anterior.

## 5. En el Mac Mini

**1. Para el servicio de antes** (si no lo hiciste ya):

```bash
launchctl unload ~/Library/LaunchAgents/com.madre-cg.servidor.plist
rm ~/Library/LaunchAgents/com.madre-cg.servidor.plist
```

**2. Cuando llegue el cambio (Git o Syncthing), prepara la carpeta:**

```bash
cd "<carpeta del programa>"
chmod +x abrir-bishop.command
cp mother_hq.local.json bishop.local.json      # si no lo tienes: cp bishop.local.ejemplo.json bishop.local.json
```

- `chmod +x` hace falta una vez: Syncthing no conserva el permiso de ejecución de un fichero que viene de Windows.
- `bishop.local.json` es de este equipo y no se sincroniza. Edítalo con lo que quieras activar aquí.
- `.gmail_clave` sigue donde estaba. Si la guardabas en una variable, renómbrala.

**3. Comprueba e instala el servicio nuevo:**

```bash
python3 -m bishop --diagnostico
sed "s|RUTA_A_BISHOP|$PWD|g" bishop.plist > ~/Library/LaunchAgents/com.bishop.servidor.plist
launchctl load ~/Library/LaunchAgents/com.bishop.servidor.plist
```

Los errores quedan en `/tmp/bishop.log`. Con el servicio cargado, `curl http://127.0.0.1:8770/api/diagnostico` tiene que responder.

**4. Llavero y Atajos** (solo si ya usabas secretos del Llavero o Atajos del iPhone): crea las entradas nuevas `bishop-*`, comprueba que funcionan y borra las `madre-cg-*`; en los Atajos, la cabecera `X-Madre-Token` pasa a `X-Bishop-Token`.

## 6. Syncthing

Lo recomendado es que **cada equipo guarde lo suyo**: ni la clave, ni el token, ni la configuración local, ni los datos propios viajan entre el PC y el Mac. Añade estas líneas al `.stignore` de la carpeta raíz que sincronizas, en **cada** equipo (cambia `bishop` por el nombre real de la carpeta del programa):

```
**/bishop/.gmail_clave
**/bishop/.telegram_token
**/bishop/bishop.local.json
**/bishop/datos
**/bishop/estado.js
```

- Las tres primeras guardan secretos y configuración de cada equipo. La carpeta `datos/` queda también separada: el PC y el Mac Mini llevan su propio estado.
- Si prefieres un único estado compartido, quita `datos` de la lista, pero no abras el panel en los dos equipos a la vez: Syncthing crearía ficheros de conflicto y podrías perder cambios.
- Si Syncthing también sincroniza `.git`, haz los cambios de rama desde un solo equipo, o ignora `.git` y hazlos en cada uno.

## 7. Telegram

El token va en `.telegram_token` o en `BISHOP_TELEGRAM_TOKEN`, nunca en `bishop.json`, y no hay que subirlo a Git ni sincronizarlo. Para activarlo (una vez, en el Mac Mini) sigue el apartado 10 de la [guía del piloto](../GUIA-PILOTO.md). Si quieres que el bot se llame BISHOP, cámbialo en @BotFather (`/setname`); el token no cambia.

## 8. Volver atrás

En el PC, sin perder lo nuevo (`datos/` y `bishop.local.json` no se tocan): `git switch` a la rama o etiqueta anterior al cambio de nombre. En el Mac, para el servicio nuevo y vuelve a instalar el de antes:

```bash
launchctl unload ~/Library/LaunchAgents/com.bishop.servidor.plist
sed "s|RUTA_A_MOTHER_HQ|$PWD|g" madre-cg.plist > ~/Library/LaunchAgents/com.madre-cg.servidor.plist
launchctl load ~/Library/LaunchAgents/com.madre-cg.servidor.plist
```

(`madre-cg.plist` solo existe en la versión anterior; al volver a ella ya lo tendrás.) Si apuntaste decisiones con la versión nueva, `datos/decisiones.jsonl` las conserva: no se pierde nada.
