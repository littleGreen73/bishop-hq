# Piloto de Madre CG

Madre CG lee tus bóvedas reales (**Knowledge-vault**, **Hodie-vault**, **Criba-vault**, **Software-Factory-vault** y **Mother-hq-vault**) y, si lo activas, tu Gmail y tu Google Calendar. Guarda aparte lo suyo: hábitos, tareas sueltas, apuntes y sesiones de foco. Todo funciona en local y solo usa Python 3.9 o posterior, sin instalar nada más.

¿Vienes de la versión anterior? Sigue antes [docs/MIGRACION.md](docs/MIGRACION.md). Para el detalle técnico (configuración, ficheros de datos, API), [docs/ESQUEMA.md](docs/ESQUEMA.md).

## Qué hay en esta carpeta

| Fichero | Para qué sirve |
|---|---|
| `mother_hq/` | El programa (un paquete de Python). Lee las bóvedas, Gmail y Calendar, y sirve el panel en http://127.0.0.1:8770 |
| `index.html` | El panel, en estilo Graphite Data (solo oscuro), selector de acento y paleta editable desde Configuración |
| `mother-hq.html` | El panel anterior, que sigue disponible en `/legado` |
| `mother_hq.json` | La configuración común: qué bóvedas leer, Ollama, Claude, Gmail, Calendar y Telegram |
| `mother_hq.local.json` | Tu configuración de este equipo. No se sube a git ni se sincroniza |
| `datos/` | Lo que guarda la propia app: hábitos, tareas sueltas, apuntes, foco y el registro de decisiones. Se crea sola |
| `Abrir Mother HQ.bat` | Lo arranca en Windows con doble clic |
| `abrir-mother-hq.command` | Lo arranca en el Mac con doble clic |
| `madre-cg.plist` | Lo arranca solo en el Mac Mini, con el servicio de macOS (apartado 11) |

En cada bóveda hay también una carpeta `_roboti/` con un `Panel.md`. Ese panel combina vistas de **Bases** (ficheros `.base`) y consultas de **Dataview**, y enseña lo mismo que el panel web pero dentro de Obsidian.

## 1. Arrancar

- **Windows:** doble clic en `Abrir Mother HQ.bat`. Si ya había un servidor en marcha en el puerto 8770 lo cierra, arranca uno nuevo y abre el navegador. Úsalo también para **reiniciar** después de actualizar el programa.
- **Mac:** doble clic en `abrir-mother-hq.command`, que también reinicia, o `python3 -m mother_hq --reiniciar` desde Warp. La primera vez, dale permiso de ejecución con `chmod +x abrir-mother-hq.command` (un fichero que llega desde Windows no lo trae).
- **Probarlo sin tocar nada tuyo:** `python -m mother_hq --demo` arranca con datos de ejemplo en una carpeta temporal (ver «Modo demostración», más abajo).
- **Sin servidor:** ejecuta `python -m mother_hq --estatico` y abre `mother-hq.html` (el panel anterior) con doble clic. En este modo el panel solo muestra los datos; no puede marcar tareas ni aprobar.

La configuración (`mother_hq.json` y `mother_hq.local.json`) se vuelve a leer en cada petición. Puedes cambiar las opciones desde **Configuración → Aplicación**; el panel conserva la precedencia entre los valores comunes y los de este equipo. Solo hay que reiniciar si cambias `raiz`, `puerto` o `telegram.activo`, o si actualizas el programa. Las credenciales siguen fuera de los JSON.

El panel está en http://127.0.0.1:8770/. Junto al buscador avisa cuando lo que ves no son tus datos: **«Datos de demostración»** (con `--demo`), **«Datos de ejemplo»** (abierto sin servidor, por ejemplo con doble clic en `index.html`: nada de lo que hagas llega a tus datos) o **«Sin conexión»** (se ha perdido el servidor). Con tus datos reales no pone nada. El panel anterior, en `/legado`, enseña arriba a la derecha **«datos reales · HH:MM»**.

El puerto 8765 ya lo usa tu `dashboard.py`, por eso Madre CG va en el **8770**. Los dos pueden funcionar a la vez.

## 2. Qué lee de cada sitio

El panel principal pinta lo que calcula `/api/madre` (el modelo completo está en [docs/ESQUEMA.md](docs/ESQUEMA.md)). De dónde sale cada pantalla:

| Pantalla | De dónde salen los datos |
|---|---|
| Inicio | Una banda que recorre las seis áreas (con su meta y su avance), las tareas de hoy, los gráficos de foco y de tareas de la semana, «Te toca decidir» y la «Bandeja CG» (Gmail, `raw/` y `_para_conocimiento/`). Arriba, la puntuación del día, el correo sin leer y los proyectos estancados. La tarjeta **Foco** tiene tres pestañas: **Pomodoro**, **Notas** y **Mapa** |
| Áreas | Las seis áreas de `datos/estado.json` (trabajo, cliente, salud, estudio, personal y finanzas), cada una con sus hábitos, sus proyectos y el reparto de la puntuación del día (tareas 40, foco 30, hábitos 20 y entreno 10) |
| Tareas | Cuatro columnas: Vencidas, Hoy, Esta semana y Algún día. Salen de las casillas `- [ ] … 📅 AAAA-MM-DD` de tus notas (según su fecha) y de las tareas que creas en el panel (`datos/estado.json`). Las de la factoría (`tasks/` de las bóvedas) salen en «Algún día», con su estado, y solo se pueden consultar. Lo que cierras hoy se queda en su columna hasta mañana, por si quieres deshacerlo |
| Foco | El Pomodoro: 25 minutos por defecto, con el historial de hoy. **Terminar** apunta los minutos que llevabas (sin pasar de los previstos; con menos de 30 segundos no apunta nada) y **Descartar** no apunta nada. No hay pausa. Se guarda en `datos/estado.json` y cuenta para la puntuación |
| Notas | Tus apuntes rápidos, cada uno en un área (`datos/estado.json`) |
| Mapa | Esas notas en un mapa mental, con una rama por área, alrededor de lo que tienes en foco |
| Calendario | Google Calendar, las fechas límite de las fases del STATUS y las casillas con 📅 |
| Correo | Los correos sin leer de Gmail, solo las cabeceras (remitente, asunto y fecha). Desde aquí se puede convertir uno en tarea |
| Proyectos | `00_STATUS_CLIENTE.md`: fases como hitos, bloqueos y repo. Además, las tareas de `tasks/`, los DEC y TEC, y la `BITACORA.md` |
| Conocimiento | `raw/`, sin `raw/chats`. Una captura cuenta como «por compilar» si ninguna nota del `wiki/` la cita en `fuentes:`. Los grupos son las carpetas del wiki y el log de compilaciones sale de `log.md` |
| Decidir | `revisar/` y `_para_conocimiento/` de cada bóveda |
| Semana | Lo **cerrado** (tus tareas, las de la factoría y la bitácora de los proyectos), lo **atascado** (tareas y bloqueos), lo **aprendido** (notas nuevas del wiki y compilaciones), tu puntuación día a día, los entrenos frente a la meta y un mapa de calor con los ficheros que tocaste |
| La IA | Estado de Ollama, Claude, Gmail, Calendar y las bóvedas, más el recuento de tareas de la factoría |
| Prompt | Tu Biblia de prompts (`raw/inbox/*biblia-de-prompts*`) y los `prompts/` de Hodie. Al elegir un proyecto como contexto, la IA recibe su fase, tareas, bloqueos y bitácora |

## 3. Qué escribe

En tus bóvedas escribe solo cuando tú se lo pides:
- **Al marcar una casilla con 📅**, pone `[x]` y `✅ fecha` en la nota. Al desmarcarla, lo quita. Si la nota cambió mientras tanto, no toca nada.
- **Al aprobar una propuesta de `_para_conocimiento/`**, la copia a `Knowledge-vault/raw/inbox/`. Si ya estaba ahí, no la duplica.
- **Al aprobar o rechazar algo de `revisar/`**, no toca la nota. Apunta la decisión en `datos/decisiones.jsonl` y la quita de la cola.
- **Al guardar una nota del wiki** y **al compilar**, que se explican justo debajo.

Lo que es del propio panel (tus hábitos, tus tareas, tus notas rápidas y las sesiones de foco) no va a las bóvedas: se guarda en `datos/estado.json`, dentro de la carpeta del programa. Cada vez que lo reescribe deja la versión anterior en `datos/estado.json.bak`; si algún día encontrara el fichero roto, lo aparta como `datos/estado.corrupto-AAAAMMDD-HHMMSS.json` (no borra nada) y recupera esa última copia buena.

Las tareas de la factoría (`tasks/`) no se pueden marcar desde el panel, porque las mueve la propia factoría.

## Compilar al wiki y revisar una a una

En la pantalla **Conocimiento**, la barra de abajo tiene dos botones:

- **Revisar una a una** abre cada captura de raw/ que no está en el wiki. Ves su contenido y eliges: **Incluir en la tanda**, **Descartar** (ya no cuenta como «por compilar»; raw/ no se toca, solo se apunta en `datos/decisiones.jsonl` y se puede deshacer) o pasar a la siguiente con ← →. Al final, **Compilar las incluidas**. También puedes abrir una captura haciendo clic en su título.
- **Compilar al wiki** compila todas las pendientes.

Compilar lanza Claude Code en `Knowledge-vault` con la operación «Compilar» de su `AGENTS.md`. Solo puede leer y escribir ficheros de la bóveda y usar `git status/add/commit/diff/log`; no puede hacer push ni ejecutar otros comandos. Tampoco mueve nada de raw/. Mientras compila puedes seguir usando el panel, y puedes cancelarlo. Al terminar verás «Compilación hecha · N → M por compilar» y «ver resultado» con lo que respondió Claude.

Necesita Claude activado en **Configuración → Aplicación → Claude**. El tiempo máximo es de 30 minutos y se ajusta en el apartado **Compilación** de esa misma pantalla.

## Abrir y editar notas del wiki

En **Conocimiento**, haz clic en el título de cualquier nota de una tarjeta para abrirla:

- **Vista** la enseña ya formateada (títulos, listas, tablas, código y enlaces `[[nota]]`, que abren la nota enlazada).
- **Editar + vista** pone el editor a la izquierda y la vista previa a la derecha, que se actualiza mientras escribes. **Editar** deja solo el editor.
- **Guardar** o `Ctrl+S` escribe la nota en el wiki, conservando su formato de saltos de línea. Si la nota cambió en el disco mientras la tenías abierta, no la sobrescribe y te avisa. Tampoco deja guardar mientras hay una compilación en marcha.
- Las capturas de raw/ se abren en **solo lectura** (Vista o Texto): raw/ no se edita, como dice el `AGENTS.md`.
- Los cambios quedan apuntados en `datos/decisiones.jsonl`. **Abrir en Obsidian** abre la misma nota allí.

## 4. Conectar Gmail

1. Activa la verificación en dos pasos en tu cuenta de Google y crea una **contraseña de aplicación** en https://myaccount.google.com/apppasswords.
2. Guárdala en un fichero `.gmail_clave` en la carpeta del programa (donde está `mother_hq.json`), o en la variable de entorno `MOTHER_HQ_GMAIL_CLAVE`. El fichero no se sube a Git.
3. En **Configuración → Aplicación → Gmail**, activa Gmail y escribe tu dirección. La credencial se sigue leyendo desde `.gmail_clave` o `MOTHER_HQ_GMAIL_CLAVE`.

Madre CG lee los **no leídos** en modo solo lectura (`readonly`) y solo pide el remitente, el asunto y la fecha, así que no marca nada como leído ni descarga el cuerpo. Ojo: en el PC del trabajo la red puede bloquear IMAP (puerto 993). En el Mac funciona sin problema.

## 5. Conectar Google Calendar

1. En Google Calendar, ve a Configuración, elige tu calendario y copia la **Dirección secreta en formato iCal**.
2. En **Configuración → Aplicación → Calendario**, activa el calendario y pega la URL ICS. El panel la guarda, pero no la vuelve a mostrar.

Esa dirección da acceso de lectura a tu calendario, así que no la compartas. La URL se guarda en la capa que elijas; `mother_hq.local.json` no se sube a Git.

## 6. IA: Ollama y Claude

**Si Claude no responde,** ejecuta esto en una consola, dentro de la carpeta del programa:

```
python -m mother_hq --diagnostico --probar
```

Te dice qué bóvedas encuentra, si ve el comando `claude`, cómo está Telegram y la respuesta de una pregunta de prueba. Con el servidor en marcha, lo mismo está en http://127.0.0.1:8770/api/diagnostico.

- En `"comando"` vale `"claude"`, `"claude -p"` o la ruta completa. Si el comando no está en el PATH, el programa busca en `~/.local/bin`, `%APPDATA%\npm`, `/opt/homebrew/bin` y `/usr/local/bin`.
- El prompt se manda a `claude -p` por la entrada estándar. Así no se corta con saltos de línea ni con comillas, como pasaba con los `.cmd` de Windows.
- `"segundos"` es lo que espera como máximo; `mother_hq.json` lo deja en 300.

- **Ollama:** si está en marcha en `localhost:11434`, el chat de Prompt lo usa a través del servidor, así que no hace falta `OLLAMA_ORIGINS`. Cambia el modelo desde **Configuración → Aplicación → Ollama**.
- **Claude:** está desactivado por defecto. En el Mac, con Claude Code instalado, actívalo desde **Configuración → Aplicación → Claude**. El panel lanza `claude -p "…"` dentro de la bóveda de conocimiento. En el PC del trabajo déjalo desactivado.

## 7. Lo que aprovecha de tu `_dashboard`

- **Lee el STATUS con tu propio `dashboard.py`.** Si existe `_dashboard/dashboard.py` en la carpeta raíz (la que contiene tus bóvedas), Madre CG usa su función `load()` para leer `00_STATUS_CLIENTE.md`: fases, horas, specs, bloqueos, pendientes y riesgos. Así solo hay un lector que mantener; si no lo encuentra, usa el suyo. Lo carga una vez al arrancar, así que si lo cambias hay que reiniciar. `python -m mother_hq --diagnostico` dice si lo ha encontrado.
- **Anillos de progreso y cuenta atrás.** En Proyectos, cada tarjeta lleva un anillo con el avance de la fase y «fin en N días». El detalle muestra fin de fase, fin de proyecto, specs con su barra de implementación y riesgos.
- **Reinicio limpio.** El `.bat` cierra el servidor anterior antes de arrancar, así siempre se carga la última versión. Además se apaga solo tras 60 minutos sin uso, porque con `pythonw` no hay ventana que cerrar. No se apaga si lo arrancas con `--siempre` ni mientras el bot de Telegram esté activo.
- **Convivencia.** `dashboard.py` sigue en el puerto 8765 y Madre CG en el 8770.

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

La carpeta del programa está dentro de lo que sincroniza Syncthing, así que el piloto llegará también al Mac. Para que no viajen entre equipos las claves, el token de Telegram, la configuración local ni los datos propios, añade estas líneas al `.stignore` de la carpeta raíz que sincronizas, **en cada equipo** (el `.stignore` no se sincroniza). Donde pone `<carpeta del programa>`, escribe el nombre real de la carpeta:

```
**/<carpeta del programa>/.gmail_clave
**/<carpeta del programa>/.telegram_token
**/<carpeta del programa>/mother_hq.local.json
**/<carpeta del programa>/datos
**/<carpeta del programa>/decisiones.jsonl
**/<carpeta del programa>/estado.js
```

Cada equipo guarda lo suyo en `datos/` (hábitos, tareas, notas, foco y decisiones): el PC y el Mac Mini no comparten estado. El `decisiones.jsonl` suelto es el de la versión anterior y `estado.js` es un fichero generado. Los pasos para pasar de la versión anterior a esta están en [docs/MIGRACION.md](docs/MIGRACION.md).

## 10. Para Telegram

El bot es opcional y viene apagado. Cuando lo activas, Madre CG contesta por Telegram a tus chats. **No abre ningún puerto**: es el propio programa el que pregunta a Telegram si hay mensajes nuevos, así que no hay que tocar el router.

| Le escribes | Contesta |
|---|---|
| `/status` (o «Roboti, dime status») | Cómo va tu día, solo con números: puntuación, tareas vencidas, de hoy y hechas, próximo evento, decisiones pendientes, correos por responder y proyectos estancados |
| `/ahora` | Lo siguiente que te toca: primero lo vencido (lo más antiguo antes) y luego lo de hoy. Este sí dice el nombre de la tarea |
| `/foco` | Empieza una sesión de foco de 25 minutos |
| `/foco 50 revisar el informe` | La empieza de 50 minutos (de 1 a 240) y con ese texto |
| `/foco parar` | Para la sesión en marcha y apunta los minutos que llevabas |

Para activarlo, **una sola vez y en el equipo que se queda encendido** (el Mac Mini):

1. En Telegram, habla con **@BotFather**, escribe `/newbot` y sigue los pasos. Te dará un **token** como `123456789:ABC…`. Si quieres que Telegram te sugiera los comandos, escribe `/setcommands` y pega `status`, `ahora` y `foco`.
2. Guarda el token en un fichero `.telegram_token` en la carpeta del programa (una sola línea) o en la variable de entorno `MOTHER_HQ_TELEGRAM_TOKEN`. No va en `mother_hq.json`, ni en Git, ni se sincroniza (apartado 9).
3. En **Configuración → Aplicación → Telegram**, activa el bot y deja inicialmente vacía la lista de chats.
4. Arranca Madre CG desde una consola (`python3 -m mother_hq`), para ver lo que dice.
5. Escribe cualquier cosa a tu bot en Telegram. Tu chat aún no está autorizado, así que no contesta, pero la consola dice: «Telegram: ha escrito el chat 123456789, que no está autorizado…».
6. Añade ese número a la lista de chats permitidos en **Configuración → Aplicación → Telegram** y guarda. No hace falta reiniciar. Vuelve a escribirle: ahora sí contesta.
7. Comprueba con `python3 -m mother_hq --diagnostico`: la línea «Telegram:» tiene que decir «activado · 1 chat autorizado · token encontrado».

Conviene saber:
- **Un token, una sola copia en marcha.** Si dos copias de Madre CG usan el mismo bot (por ejemplo el PC y el Mac), Telegram responde con el error 409 y se estorban. Activa el bot solo en un equipo.
- `telegram.activo` y el token se leen solo al arrancar: si los cambias, reinicia. Los `chat_ids` se consultan en cada mensaje.
- Si en el Mac sale el aviso de que no puede verificar el certificado de Telegram, ejecuta una vez «Install Certificates.command», que está en la carpeta de Python dentro de Aplicaciones.
- Con el bot activo el servidor no se apaga por inactividad, para que pueda contestarte siempre.
- Lo que escribiste al bot mientras Madre CG estaba apagado se descarta al arrancar: no se ejecuta con retraso.
- Solo avisa de que ha terminado una sesión de foco si la empezaste tú desde Telegram.
- Quien no esté en `chat_ids` no recibe respuesta. En la consola solo aparece su número, nunca lo que escribió.
- Con `--demo` el bot no se activa.
- `python3 -m mother_hq --resumen` imprime en la consola el mismo resumen corto del día que se usaba antes para «Roboti, dime status».

**Pendiente de comprobar en el Mac Mini:** el emparejamiento con un bot de Telegram de verdad. En el PC de desarrollo solo se ha probado con un servidor de Telegram simulado.

## 11. Servidor único: panel, puente y MCP

Todo va en el mismo proceso, en el puerto 8770:

- **Panel:** http://127.0.0.1:8770/ (también responde en `/madre`). El panel anterior sigue en `/legado`.
- **Música:** `POST /api/music`. Solo funciona en el Mac; en otro sistema, o con `--demo`, responde 501 y el reproductor sigue en modo de ejemplo.
- **MCP para Claude Code:** `POST /mcp`, de solo consulta salvo la música y las preguntas a Ollama. No puede resolver Decidir, crear tareas ni escribir en las bóvedas. Las herramientas están descritas en [docs/ESQUEMA.md](docs/ESQUEMA.md).

Para que Claude Code lo use, con el servidor en marcha:

```bash
claude mcp add --transport http madre-cg http://127.0.0.1:8770/mcp
```

**Sin que se apague:** por defecto el servidor se cierra tras 60 minutos sin uso. Para el MCP, arráncalo con `--siempre`. Con el bot de Telegram activo tampoco se apaga.

**Arranque automático en el Mac Mini,** ejecutando esto dentro de la carpeta del programa:

```bash
sed "s|RUTA_A_MOTHER_HQ|$PWD|g" madre-cg.plist > ~/Library/LaunchAgents/com.madre-cg.servidor.plist
launchctl load ~/Library/LaunchAgents/com.madre-cg.servidor.plist
```

El servicio arranca con `--siempre --no-abrir` (no se apaga y no abre el navegador) y launchd lo vuelve a levantar si se cae. Tras actualizar el programa, reinícialo con `launchctl unload` y `launchctl load` sobre ese mismo `.plist`. La primera vez, macOS puede pedir permiso para que Python controle Música y acceda a la carpeta de las bóvedas. Los errores quedan en `/tmp/madre-cg.log`.

## Windows y acceso remoto con Tailscale

**Arranque automático en Windows** (equivale al `.plist` del Mac), desde la carpeta del programa:

```powershell
powershell -ExecutionPolicy Bypass -File .\instalar-arranque-windows.ps1
```

Crea la tarea «MadreCG», que arranca con `--siempre --no-abrir` al iniciar sesión y se reintenta si falla. Para quitarla: `Unregister-ScheduledTask -TaskName "MadreCG" -Confirm:$false`. `Abrir Mother HQ.bat` sigue valiendo para reiniciarlo a mano.

**Música en Windows:** el panel manda las teclas multimedia del sistema, así que mueve el reproductor activo (Apple Music, Spotify…). Play y pausa comparten tecla (alterna), no se puede elegir una lista y no se muestra la pista.

**Usar el panel desde otro PC con Tailscale, sin tocar el servidor:**

1. Instala Tailscale en el equipo que tiene el servidor y en el PC desde el que lo vas a usar, con la misma cuenta.
2. En el equipo del servidor: `tailscale serve --bg 8770`. Publica el puerto solo dentro de tu tailnet; el servidor sigue escuchando en `127.0.0.1`.
3. En el otro PC abre `https://<equipo>.<tu-tailnet>.ts.net/`.

El servidor no tiene inicio de sesión: quien llegue a esa dirección puede aprobar en Decidir. Limita con las ACL de Tailscale qué dispositivos entran, y no uses `tailscale funnel` ni cambies el servidor a `0.0.0.0`.

## Siguiente paso

Añadir más bóvedas, como Orbitex, es tan simple como añadirlas en **Configuración → Aplicación → Bóvedas disponibles**. Las que tengan `00_STATUS_CLIENTE.md` aparecerán como proyectos. Esa lista **sustituye** a la de la otra capa, no se suma: conserva en ella todas las bóvedas que quieras ver.

## Modo demostración

`python -m mother_hq --demo` arranca el panel con datos de ejemplo en una carpeta temporal: sirve para probarlo, para enseñarlo o para ver el aspecto sin tocar tus bóvedas. No se puede combinar con `--raiz` ni con `--datos`. En este modo:

- Junto al buscador aparece **«Datos de demostración»**, y lo que hagas se pierde al cerrar.
- Ollama, Claude y Telegram quedan apagados, y la música responde 501.
- Gmail y Calendar parecen conectados, pero leen ficheros de ejemplo (`demo/fuentes/gmail.json` y `demo/fuentes/calendario.ics`), no tus cuentas.

## Pruebas

```
python -m unittest discover -s tests -t .
node --test tests/ui
```

La primera ejecuta todas las pruebas: las del programa, las de los lanzadores y de estos documentos y, si tienes Node, también las del panel. La segunda ejecuta solo las del panel. No hay que instalar nada (el programa solo usa la biblioteca estándar de Python 3.9 o posterior) y tardan unos minutos.

## Migrar desde la versión anterior

Los cambios de nombre, de ficheros y de arranque desde el piloto anterior, con los pasos para el PC y para el Mac Mini, están en [docs/MIGRACION.md](docs/MIGRACION.md). **Antes de cambiar de rama, copia tus datos**: Git borraría el `decisiones.jsonl` y la configuración de antes.

## Paneles dentro de Obsidian (DASHBOARD.md)

Hodie, Criba y Software Factory comparten ahora el mismo `DASHBOARD.md`. Detecta qué trae cada STATUS:
- **Hodie:** fases, puesta en marcha, specs con sus issues y puertas de salida.
- **Criba:** fases, tareas de la fase activa, specs, pendientes y riesgos.
- **Software Factory:** el apartado de estado y lo pendiente de validar.

El estilo está en `.obsidian/snippets/cg-dashboard.css` y ya viene activado. El panel anterior de Hodie se ha guardado en `archivo/DASHBOARD-anterior.md`.

Dataview estaba solo en Hodie. Ahora también está en Knowledge, Criba y Software Factory, con «Enable JavaScript Queries» activado. Al abrir cada bóveda por primera vez, Obsidian pregunta si confías en sus plugins: pulsa **Confiar** y activa los plugins de la comunidad.
