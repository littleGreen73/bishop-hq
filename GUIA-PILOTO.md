# Piloto de Roboti CG

El panel Roboti CG lee tus bóvedas reales (**Knowledge-vault**, **Hodie-vault**, **Criba-vault** y **Software-Factory-vault**) y, si lo activas, tu Gmail y tu Google Calendar. Todo funciona en local y solo usa Python, sin instalar nada más.

## Qué hay en esta carpeta

| Fichero | Para qué sirve |
|---|---|
| `roboti_cg.py` | Lee las bóvedas, Gmail y Calendar, y sirve el panel en http://127.0.0.1:8770 |
| `roboti-cg.html` | El panel, con las mismas 9 pantallas del prototipo |
| `roboti_cg.json` | La configuración: qué bóvedas leer, Ollama, Claude, Gmail y Calendar |
| `Abrir Roboti CG.bat` | Lo arranca en Windows con doble clic |
| `abrir-roboti-cg.command` | Lo arranca en el Mac con doble clic |

En cada bóveda hay también una carpeta `_roboti/` con un `Panel.md`. Ese panel combina vistas de **Bases** (ficheros `.base`) y consultas de **Dataview**, y enseña lo mismo que el panel web pero dentro de Obsidian.

## 1. Arrancar

- **Windows:** doble clic en `Abrir Roboti CG.bat`. Si ya había un servidor en marcha en el puerto 8770 lo cierra, arranca uno nuevo y abre el navegador. Úsalo también para **reiniciar** después de cambiar `roboti_cg.json` o actualizar el script.
- **Mac:** doble clic en `abrir-roboti-cg.command`, que también reinicia, o `python3 roboti_cg.py --servir --reiniciar` desde Warp.
- **Sin servidor:** ejecuta `python roboti_cg.py --estatico` y abre `roboti-cg.html` con doble clic. En este modo el panel solo muestra los datos; no puede marcar tareas ni aprobar.

Arriba a la derecha de cada pantalla verás **«datos reales · HH:MM»**. Si en lugar de eso pone «datos de ejemplo», el panel no ha encontrado los datos.

El puerto 8765 ya lo usa tu `dashboard.py`, por eso Roboti CG va en el **8770**. Los dos pueden funcionar a la vez.

## 2. Qué lee de cada sitio

| Pantalla | De dónde salen los datos |
|---|---|
| Inicio | Cada bóveda con `00_STATUS_CLIENTE.md` es un área (Hodie), más el área Conocimiento. Debajo, el embudo (correo sin leer, raw por compilar, decisiones, bloqueos) y la bandeja (Gmail, raw/ y `_para_conocimiento/`) |
| Tareas | `tasks/pending`, `blocked` y `done` de Hodie (`en_espera: true` va a «En espera»), más cualquier casilla `- [ ] … 📅 AAAA-MM-DD` de tus notas |
| Calendario | Google Calendar, las fechas límite de las fases del STATUS y las casillas con 📅 |
| Proyectos | `00_STATUS_CLIENTE.md`: fases como hitos, bloqueos y repo. Además, las tareas de `tasks/`, los DEC y TEC, y la `BITACORA.md` |
| Conocimiento | `raw/`, sin `raw/chats`. Una captura cuenta como «por compilar» si ninguna nota del `wiki/` la cita en `fuentes:`. Los grupos son las carpetas del wiki y el log de compilaciones sale de `log.md` |
| Decidir | `revisar/` y `_para_conocimiento/` de cada bóveda |
| Semana | Tareas cerradas, notas nuevas del wiki, capturas, bloqueos y un mapa con los ficheros que tocaste cada día |
| La IA | Estado de Ollama, Claude, Gmail, Calendar y las bóvedas, más el recuento de tareas de la factoría |
| Prompt | Tu Biblia de prompts (`raw/inbox/*biblia-de-prompts*`) y los `prompts/` de Hodie. Al elegir un proyecto como contexto, la IA recibe su fase, tareas, bloqueos y bitácora |

## 3. Qué escribe en tus bóvedas

Solo escribe en tres casos:
- **Al marcar una casilla con 📅**, pone `[x]` y `✅ fecha` en la nota. Al desmarcarla, lo quita. Si la nota cambió mientras tanto, no toca nada.
- **Al aprobar una propuesta de `_para_conocimiento/`**, la copia a `Knowledge-vault/raw/inbox/`. Si ya estaba ahí, no la duplica.
- **Al aprobar o rechazar algo de `revisar/`**, no toca la nota. Apunta la decisión en `decisiones.jsonl` y la quita de la cola.

Las tareas de la factoría (`tasks/`) no se pueden marcar desde el panel, porque las mueve la propia factoría.

## Compilar al wiki y revisar una a una

En la pantalla **Conocimiento**, la barra de abajo ya no está simulada:

- **Revisar una a una** abre cada captura de raw/ que no está en el wiki. Ves su contenido y eliges: **Incluir en la tanda**, **Descartar** (ya no cuenta como «por compilar»; raw/ no se toca, solo se apunta en `decisiones.jsonl` y se puede deshacer) o pasar a la siguiente con ← →. Al final, **Compilar las incluidas**. También puedes abrir una captura haciendo clic en su título.
- **Compilar al wiki** compila todas las pendientes.

Compilar lanza Claude Code en `Knowledge-vault` con la operación «Compilar» de su `AGENTS.md`. Solo puede leer y escribir ficheros de la bóveda y usar `git status/add/commit/diff/log`; no puede hacer push ni ejecutar otros comandos. Tampoco mueve nada de raw/. Mientras compila puedes seguir usando el panel, y puedes cancelarlo. Al terminar verás «Compilación hecha · N → M por compilar» y «ver resultado» con lo que respondió Claude.

Necesita `"claude": {"activo": true}` en `roboti_cg.json`. El tiempo máximo es de 30 minutos y se cambia con `"compilar": {"segundos": 1800}`.

## Abrir y editar notas del wiki

En **Conocimiento**, haz clic en el título de cualquier nota de una tarjeta para abrirla:

- **Vista** la enseña ya formateada (títulos, listas, tablas, código y enlaces `[[nota]]`, que abren la nota enlazada).
- **Editar + vista** pone el editor a la izquierda y la vista previa a la derecha, que se actualiza mientras escribes. **Editar** deja solo el editor.
- **Guardar** o `Ctrl+S` escribe la nota en el wiki, conservando su formato de saltos de línea. Si la nota cambió en el disco mientras la tenías abierta, no la sobrescribe y te avisa. Tampoco deja guardar mientras hay una compilación en marcha.
- Las capturas de raw/ se abren en **solo lectura** (Vista o Texto): raw/ no se edita, como dice el `AGENTS.md`.
- Los cambios quedan apuntados en `decisiones.jsonl`. **Abrir en Obsidian** abre la misma nota allí.

## 4. Conectar Gmail

1. Activa la verificación en dos pasos en tu cuenta de Google y crea una **contraseña de aplicación** en https://myaccount.google.com/apppasswords.
2. Guárdala en un fichero `.gmail_clave` junto a `roboti_cg.py`, o en la variable de entorno `ROBOTI_GMAIL_CLAVE`.
3. En `roboti_cg.json`, pon `"gmail": {"activo": true, ...}`.

Roboti lee los **no leídos** en modo solo lectura (`readonly`), así que no marca nada como leído. Ojo: en el PC del trabajo la red puede bloquear IMAP (puerto 993). En el Mac funciona sin problema.

## 5. Conectar Google Calendar

1. En Google Calendar, ve a Configuración, elige tu calendario y copia la **Dirección secreta en formato iCal**.
2. Pégala en `roboti_cg.json`: `"calendario": {"activo": true, "ics": "https://calendar.google.com/calendar/ical/…/basic.ics"}`.

Esa dirección da acceso de lectura a tu calendario, así que no la compartas.

## 6. IA: Ollama y Claude

**Si Claude no responde,** ejecuta esto en una consola dentro de `_roboti_cg`:

```
python roboti_cg.py --diagnostico --probar
```

Te dice qué bóvedas encuentra, si ve el comando `claude` y la respuesta de una pregunta de prueba. Con el servidor en marcha, lo mismo está en http://127.0.0.1:8770/api/diagnostico.

- En `"comando"` vale `"claude"`, `"claude -p"` o la ruta completa. Si el comando no está en el PATH, el script busca en `~/.local/bin`, `%APPDATA%\npm`, `/opt/homebrew/bin` y `/usr/local/bin`.
- El prompt se manda a `claude -p` por la entrada estándar. Así no se corta con saltos de línea ni con comillas, como pasaba con los `.cmd` de Windows.
- `"segundos"` es lo que espera como máximo; por defecto 300.



- **Ollama:** si está en marcha en `localhost:11434`, el chat de Prompt lo usa a través del servidor, así que no hace falta `OLLAMA_ORIGINS`. Cambia el modelo en `roboti_cg.json`.
- **Claude:** está desactivado por defecto. En el Mac, con Claude Code instalado, pon `"claude": {"activo": true}`. El panel lanza `claude -p "…"` dentro de la bóveda de conocimiento. En el PC del trabajo déjalo desactivado.

## 7. Lo que aprovecha de tu `_dashboard`

- **Lee el STATUS con tu propio `dashboard.py`.** Si existe `_dashboard/dashboard.py`, Roboti CG usa su función `load()` para leer `00_STATUS_CLIENTE.md`: fases, horas, specs, bloqueos, pendientes y riesgos. Así solo hay un lector que mantener; si no lo encuentra, usa el suyo.
- **Anillos de progreso y cuenta atrás.** En Proyectos, cada tarjeta lleva un anillo con el avance de la fase y «fin en N días». El detalle muestra fin de fase, fin de proyecto, specs con su barra de implementación y riesgos.
- **Reinicio limpio.** El `.bat` cierra el servidor anterior antes de arrancar, así siempre se carga la última versión. Además se apaga solo tras 60 minutos sin uso, porque con `pythonw` no hay ventana que cerrar.
- **Convivencia.** `dashboard.py` sigue en el puerto 8765 y Roboti CG en el 8770.

### Cómo lee cada bóveda de proyecto

| Bóveda | Qué sale |
|---|---|
| Hodie | Tabla de fases, tareas de `tasks/`, specs, bloqueos y bitácora `## [fecha]` |
| Criba | Tabla de fases (de la 0 a la 6), **casillas de «Tareas de la fase activa»**, «Pendientes del usuario» (columna «En espera»), specs y riesgos |
| Software Factory | Su STATUS no usa la plantilla: se muestran las viñetas del primer apartado como «Estado», `revisar/pendientes-de-validacion.md` como bloqueos y la bitácora en tabla |

Las casillas del STATUS se ven pero no se pueden marcar desde el panel. Así se respeta tu regla de auditoría dual: el STATUS solo lo actualiza `status_update`.

## 8. Bases y Dataview dentro de Obsidian

- Abre `_roboti/Panel.md` en cada bóveda. Las vistas `.base` necesitan Obsidian 1.9 o posterior, con el plugin del núcleo **Bases** activo.
- Los bloques `dataview` y `dataviewjs` necesitan el plugin **Dataview** con «Enable JavaScript Queries». Ya lo usas en el `DASHBOARD.md` de Hodie.
- **Knowledge:** `Wiki.base` agrupa el wiki por tipo y `Raw.base` muestra la entrada reciente. El panel incluye una consulta que detecta qué hay en raw/ sin compilar.
- **Criba:** su panel añade las casillas pendientes del STATUS, los DEC y TEC y la bitácora.
- **Software Factory:** su panel muestra lo pendiente de validar, la bitácora en tabla y el `log.md`.
- **Hodie:** `Tareas.base` tiene tres vistas (Pendientes, Bloqueadas y Hechas), `Revisar.base` es la cola de dudas y el panel muestra el recuento, la bitácora y las specs.

## 9. Syncthing

La carpeta está dentro de lo que sincroniza Syncthing, así que el piloto llegará también al Mac. Para no copiar la clave ni el registro de decisiones, añade estas líneas al `.stignore` de la carpeta raíz que sincronizas:

```
**/_roboti_cg/.gmail_clave
**/_roboti_cg/decisiones.jsonl
**/_roboti_cg/estado.js
```

## 10. Para Telegram

`python roboti_cg.py --resumen` devuelve el texto de «Roboti, dime status». El bot solo tiene que ejecutarlo y responder con lo que salga.

## 11. Servidor único: panel, puente y MCP

Todo va en el mismo proceso, en el puerto 8770:

- **Prototipo Madre CG:** http://127.0.0.1:8770/madre (el panel actual sigue en `/`).
- **Música:** `POST /api/music`. Solo funciona en el Mac; en otro sistema responde 501 y el reproductor sigue en modo de ejemplo.
- **MCP para Claude Code:** `POST /mcp`, de solo consulta salvo la música y las preguntas a Ollama. No puede resolver Decidir, crear tareas ni escribir en las bóvedas.

Para que Claude Code lo use, con el servidor en marcha:

```bash
claude mcp add --transport http madre-cg http://127.0.0.1:8770/mcp
```

**Sin que se apague:** por defecto el servidor se cierra tras 60 minutos sin uso. Para el MCP, arráncalo con `--siempre`.

**Arranque automático en el Mac Mini,** ejecutando esto dentro de `_roboti_cg`:

```bash
sed "s|RUTA_A_ROBOTI_CG|$PWD|g" madre-cg.plist > ~/Library/LaunchAgents/com.madre-cg.servidor.plist
launchctl load ~/Library/LaunchAgents/com.madre-cg.servidor.plist
```

La primera vez, macOS puede pedir permiso para que Python controle Música y acceda a la carpeta de las bóvedas. Los errores quedan en `/tmp/madre-cg.log`.

## Siguiente paso

Añadir más bóvedas, como Orbitex, es tan simple como meterlas en `"bovedas"` dentro de `roboti_cg.json`. Las que tengan `00_STATUS_CLIENTE.md` aparecerán como proyectos.

## Paneles dentro de Obsidian (DASHBOARD.md)

Hodie, Criba y Software Factory comparten ahora el mismo `DASHBOARD.md`. Detecta qué trae cada STATUS:
- **Hodie:** fases, puesta en marcha, specs con sus issues y puertas de salida.
- **Criba:** fases, tareas de la fase activa, specs, pendientes y riesgos.
- **Software Factory:** el apartado de estado y lo pendiente de validar.

El estilo está en `.obsidian/snippets/cg-dashboard.css` y ya viene activado. El panel anterior de Hodie se ha guardado en `archivo/DASHBOARD-anterior.md`.

Dataview estaba solo en Hodie. Ahora también está en Knowledge, Criba y Software Factory, con «Enable JavaScript Queries» activado. Al abrir cada bóveda por primera vez, Obsidian pregunta si confías en sus plugins: pulsa **Confiar** y activa los plugins de la comunidad.
