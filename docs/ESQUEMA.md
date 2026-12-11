# Esquema técnico de BISHOP

Referencia para quien toca el código o conecta algo con él: configuración, ficheros de datos, API HTTP, los modelos JSON que pinta el panel y las herramientas MCP. Para el uso diario, ver el [README](../README.md) y la [guía del piloto](../GUIA-PILOTO.md).

## 1. Configuración

Tres capas, de menos a más prioridad: los valores por defecto del programa, `bishop.json` (común, va en git) y `bishop.local.json` (de cada máquina, fuera de git). Los diccionarios se mezclan un nivel —`gmail` se completa clave a clave— y el resto se sustituye. Los dos ficheros se releen en cada petición del panel (salvo `raiz`, `puerto` y `telegram.activo`, que solo se leen al arrancar); si uno de ellos no es un JSON válido se conserva la configuración anterior y el error sale en `error_conf` de `/api/diagnostico`. Al arrancar, un JSON roto impide el arranque («No puedo arrancar: …», código de salida 2).

| Clave | Por defecto | Para qué sirve |
|---|---|---|
| `raiz` | `""` | Carpeta que contiene las bóvedas. Vacía: la carpeta que contiene a la del programa. Una ruta relativa cuenta desde la carpeta del programa |
| `puerto` | `8770` | Puerto del panel (`--puerto` manda sobre esta clave) |
| `bovedas` | `["Knowledge-vault", "Hodie-vault"]` | Bóvedas que lee, como carpetas dentro de `raiz`. Las que no existan salen en `bovedas_sin_encontrar` |
| `conocimiento` | `"Knowledge-vault"` | Bóveda de conocimiento (`raw/` y `wiki/`): la que se busca, se edita y se compila |
| `ollama.activo` | `true` | Permite hablar con el modelo local |
| `ollama.url` | `"http://localhost:11434"` | Dirección de Ollama |
| `ollama.modelo` | `"qwen2.5:7b"` | Modelo por defecto |
| `ollama.modelo_vision` | `""` | Modelo de Ollama que ve imágenes (por ejemplo `qwen2.5vl:7b`). Vacío = Ollama no lee fotos. Con imágenes, el enrutador prueba este, luego ChatGPT (`codex exec --image`) y luego Claude; Mappy solo usa este, porque lo de la bandeja no sale del equipo. Los HEIC del iPhone se convierten a JPEG con `sips` (solo en el Mac) |
| `claude.activo` | `false` | Permite lanzar Claude Code en local (compilar y `/api/claude`) |
| `claude.comando` | `"claude"` | Orden o ruta completa de Claude Code |
| `claude.carpeta` | `"Knowledge-vault"` | Carpeta, dentro de `raiz`, desde la que se lanzan las preguntas |
| `claude.segundos` | `180` | Tiempo máximo de una pregunta |
| `codex.activo` | `false` | Permite preguntar a ChatGPT con el CLI de Codex (`codex exec`, sesión de la suscripción guardada por `codex login`) |
| `codex.comando` | `"codex"` | Orden o ruta completa de Codex. Si no está en el PATH se prueban `~/.local/bin`, `%APPDATA%\npm\codex.cmd`, `/opt/homebrew/bin` y `/usr/local/bin` |
| `codex.modelo` | `""` | Modelo (`-m`); vacío, el que tenga configurado Codex |
| `codex.carpeta` | `"Knowledge-vault"` | Carpeta, dentro de `raiz`, desde la que se lanza (con sandbox de solo lectura) |
| `codex.segundos` | `300` | Tiempo máximo de una pregunta |
| `antigravity.activo` | `false` | Permite preguntar a Antigravity con su CLI (`agy -p`, sesión de la cuenta de Google) |
| `antigravity.comando` | `"agy"` | Orden o ruta completa. Si no está en el PATH se prueban `~/.local/bin`, `%LOCALAPPDATA%\agy\bin\agy.exe`, `/opt/homebrew/bin` y `/usr/local/bin` |
| `antigravity.modelo` | `""` | Modelo (`--model`); vacío, el que tenga configurado |
| `antigravity.carpeta` | `"Knowledge-vault"` | Carpeta, dentro de `raiz`, desde la que se lanza |
| `antigravity.segundos` | `300` | Tiempo máximo de una pregunta |
| `ia.cadena` | `["claude", "chatgpt", "antigravity", "ollama"]` | Orden en el que el enrutador prueba los proveedores. Ollama va siempre el último aunque no esté o esté antes |
| `ia.reserva_claude` | `80` | Porcentaje de uso estimado de Claude (últimas 5 h) a partir del cual solo atiende código y documentos (50 a 100) |
| `ia.claude_llamadas` | `40` | Llamadas de BISHOP a Claude en 5 horas que cuentan como el 100 % (es una estimación: BISHOP solo cuenta las suyas) |
| `gmail.activo` | `false` | Lee los correos sin leer (solo cabeceras) |
| `gmail.usuario` | `""` | Dirección de Gmail |
| `gmail.carpeta` | `"INBOX"` | Carpeta de correo |
| `gmail.max` | `15` | Cuántos correos sin leer enseña (los más recientes) |
| `gmail.archivo` | `""` | Ruta de un JSON local con correos; sustituye a IMAP (lo usa la demostración) |
| `calendario.activo` | `false` | Lee el calendario |
| `calendario.ics` | `""` | Ruta o dirección `https://` de un fichero `.ics` |
| `calendario.dias` | `45` | Días por delante que mira |
| `compilar.segundos` | `1800` | Tiempo máximo de una compilación |
| `telegram.activo` | `false` | Arranca el bot de Telegram (se lee solo al arrancar) |
| `telegram.chat_ids` | `[]` | Números de los chats a los que contesta. El bot los consulta en cada mensaje; el fichero se vuelve a leer cuando el panel hace una petición (recargarlo basta) |
| `chats.activo` | `true` | Recolector de chats de Claude Code |
| `chats.claude` | `""` | Carpeta de las sesiones; vacía = `~/.claude/projects` (en Windows, `%USERPROFILE%\.claude\projects`) |
| `chats.minutos` | `15` | Minutos sin cambios para dar una sesión por terminada |
| `agentes.activo` | `true` | Widget «Agentes» en La IA: sesiones recientes de Claude Code y Codex (solo lectura) |
| `agentes.codex` | `""` | Carpeta de las sesiones de Codex; vacía = `$CODEX_HOME/sessions` o `~/.codex/sessions` (en Windows, `%USERPROFILE%\.codex\sessions`) |
| `agentes.dias` | `7` | Días hacia atrás que enseña (1 a 90) |
| `finanzas.fuente` | `""` | Resumen de Finanzas en solo lectura: la dirección CSV de una hoja de Google Sheets publicada (https; quien tenga el enlace puede leerla, así que publica solo una pestaña de resumen) o la ruta de un `.csv` del equipo. Dos columnas: etiqueta y valor |
| `finanzas.minutos` | `30` | Minutos que se guarda en memoria lo leído (1 a 1440) |
| `diario.activo` | `true` | Cierre del día: tarjeta en Semana y, a la hora de `diario.hora`, las preguntas por Telegram (si el bot está encendido) |
| `diario.hora` | `"21:30"` | Hora (`hh:mm`) a la que el bot de Telegram empieza el cierre del día si aún no está hecho. Si no contestas en 30 min, lo deja sin insistir |
| `diario.preguntas` | `""` | Preguntas del cierre separadas por `\|` (hasta 8). Vacío: ¿qué ha ido bien hoy?, ¿de qué estás agradecido?, ¿qué te ha costado?, ¿qué aprendes de hoy? y ¿cuál es tu intención para mañana? |
| `mappy.activo` | `true` | Enseña la bandeja de Mappy (notas capturadas fuera de BISHOP) |
| `mappy.carpeta` | `""` | Carpeta de notas `.md`/`.txt` (y fotos `.jpg`, `.png`, `.heic`) para Mappy, en Mac y Windows; relativa a `raiz` o absoluta. Vacía: sin carpeta. Lo resuelto pasa a su subcarpeta `Procesadas` |
| `mappy.notas_apple` | `true` | Solo en macOS: lee también una carpeta de Notas de Apple con AppleScript (la primera vez macOS pide permiso para controlar Notas) |
| `mappy.bandeja_apple` | `"Bandeja"` | Carpeta de Notas de Apple que lee Mappy |
| `mappy.procesadas_apple` | `"Procesadas"` | Carpeta de Notas de Apple a la que se mueve cada nota resuelta (se crea si no existe) |

`bishop.json` fija las bóvedas de este proyecto, sube `claude.segundos` a 300 y deja Gmail, calendario y Telegram desactivados. `bishop.local.ejemplo.json` es la plantilla para copiar a `bishop.local.json`.

**Carpetas y secretos**

| Qué | Orden de preferencia |
|---|---|
| Carpeta de las bóvedas | `--raiz`, variable `BISHOP_RAIZ`, clave `raiz`, la carpeta que contiene a la del programa |
| Carpeta de datos propios | `--datos`, variable `BISHOP_DATOS`, `datos/` junto al programa |
| Clave de aplicación de Gmail | variable `BISHOP_GMAIL_CLAVE`, fichero `.gmail_clave` junto al programa |
| Token del bot | variable `BISHOP_TELEGRAM_TOKEN`, fichero `.telegram_token` junto al programa |

Los ficheros de secretos, `bishop.local.json` y `datos/` están en `.gitignore`.

### Editor del panel

En **Configuración → Aplicación** se puede editar `bishop.json` (común) o `bishop.local.json` (este equipo). Se conservan las capas y su precedencia; cada guardado modifica solo la capa seleccionada y compara una revisión SHA-256 para rechazar cambios concurrentes (`409`). Los valores se validan por tipo y rango y el fichero se reemplaza atómicamente. Cambiar `raiz`, `puerto` o `telegram.activo` muestra un aviso de reinicio.

`GET /api/configuracion` devuelve las opciones conocidas y las revisiones de ambas capas. La URL `calendario.ics` nunca se devuelve; solo se informa si está configurada. En `POST /api/configuracion` se envían `capa` (`comun` o `equipo`), `revision`, el objeto `valores` editado y opcionalmente `borrar_ics: true`. Un valor ICS vacío conserva la URL existente salvo que se marque su eliminación explícita. Las credenciales y los tokens continúan fuera de estos JSON.

## 2. Datos propios (`datos/`)

### 2.1 `estado.json`

Lo que la app guarda por su cuenta y no vive en ninguna bóveda. Un ejemplo con todos los apartados:

```json
{
  "version": 1,
  "areas": [
    {"id": "trabajo", "n": "Trabajo", "tipo": "PROFESIONAL", "meta": "Entregar la fase 2", "prog": 60, "plazo": "04/12/2026"}
  ],
  "habitos": [
    {"id": 1, "n": "Entreno", "ar": "salud", "dias": ["2026-11-03", "2026-11-05"], "entreno": true, "meta_semana": 4}
  ],
  "tareas": [
    {"id": "u-mw4qug00", "x": "Llamar al gestor", "p": "BISHOP", "ar": "personal", "min": 25,
     "due": "2026-11-07", "hecha": false, "hecha_en": "", "voz": false, "creada": "2026-11-06"}
  ],
  "foco": {
    "hist": [
      {"t": "Revisar propuesta", "ar": "trabajo", "min": 25, "fecha": "2026-11-06", "h": "10:25"},
      {"t": "Sesión libre", "ar": "trabajo", "min": 25, "fecha": "2026-11-06", "h": "11:30", "origen": "telegram", "chat": 123456789, "avisado": true}
    ],
    "activo": {"t": "Escribir el informe", "ar": "cliente", "min": 50, "ini": "2026-11-06T12:00:00", "fin": "2026-11-06T12:50:00", "origen": "panel"}
  },
  "notas": [
    {"id": "nmw0ydw5c", "t": "Idea: avisar cuando una tarea lleve días vencida", "ar": "trabajo", "c": "2026-11-03T18:20"}
  ]
}
```

| Apartado | Campos y reglas |
|---|---|
| `areas` | Siempre las seis: `trabajo`, `cliente`, `salud`, `estudio`, `personal` y `finanzas`. Se pueden editar `n` (hasta 40), `tipo` (`PROFESIONAL`, `PERSONAL` o `PENDIENTE`), `meta` (hasta 140), `prog` (0 a 100), `plazo` (hasta 40), `largo` (largo plazo, hasta 200) y `objetivos` (objetivos a 12 meses, hasta 5: `texto` hasta 120, `actual` y `meta` números, `meta` mayor que 0, y `unidad` hasta 20) |
| `habitos` | `id` (número o texto), `n` (hasta 80), `ar` (un área), `dias` (fechas `aaaa-mm-dd`, se guardan las últimas 366), `entreno` (solo uno; cuenta para la puntuación y la meta semanal) `meta_semana` (1 a 7), `tipo` (`evitar` para un hábito que se quiere eliminar: `dias` son los días en que se hizo y la racha cuenta los días seguidos sin hacerlo; no puntúa) y `desde` (fecha en que se empezó a evitar). Hasta 30 hábitos. Si falta el apartado se crean seis: Entreno, Macros apuntadas, 30 min de estudio, Revisar Decidir, Vaciar la bandeja CG y Llamar o escribir a un cliente |
| `tareas` | Las que no están en ninguna nota. `id` (`u-` y una marca de tiempo en base 36), `x` (texto, hasta 200), `p` (origen que se enseña), `ar`, `min` (1 a 480), `due` (`aaaa-mm-dd` o vacío), `hecha`, `hecha_en`, `voz` (nacida de una nota de voz), `creada`, `prioridad` (1 crítica, 2 importante, 3 si hay tiempo; 2 si falta) y, si se indica, `energia` (`baja`, `media` o `alta`) |
| `animo` | `{aaaa-mm-dd: 1 a 5}`: el ánimo de cada cierre del día (los últimos 400 días). Las respuestas no se guardan aquí: van a la nota del diario |
| `diario_preguntado` | Fecha del último día en que el bot de Telegram empezó el cierre (para preguntar una sola vez al día) |
| `proyectos_ligeros` | Proyectos sin bóveda (hasta 100): `id` (`p-`…), `n` (hasta 60), `ar`, `f` (`Por empezar`, `En marcha`, `Bloqueado`, `Pausado` o `Hecho`), `w` (0 a 100), `sig`, `repo`, `c` (lo último hecho), `tareas` (hasta 20 textos), `creado` y `actualizado` |
| `empezar_de_cero` | `{fecha, hecho}`: desde «Empezar de cero», las tareas pendientes con fecha anterior a `fecha` no se enseñan. No se borra ni se cambia nada: siguen en sus notas y en `tareas`. Quitar la clave (o «Deshacer») las devuelve |
| `energia_hoy` | `{fecha, nivel}`: la energía que dijiste tener ese día (`baja`, `media` o `alta`); solo cuenta el día de `fecha` |
| `foco.hist` | Sesiones terminadas: `t`, `ar`, `min` (1 a 240), `fecha` y `h` (el día y la hora **a la que terminó**). `origen` y `chat` solo aparecen si no vino del panel; `avisado` indica que el bot ya la anunció |
| `foco.activo` | La sesión en marcha, o `null`. `ini` y `fin` con formato `aaaa-mm-ddThh:mm:ss`; `origen` siempre (`panel` o `telegram`) y `chat` si vino de Telegram |
| `notas` | Apuntes rápidos: `id` (`n` y una marca de tiempo en base 36), `t` (hasta 500), `ar` y `c` (`aaaa-mm-ddThh:mm`) |
| `foco_semana` | El foco de la semana (método NorthPlanner): `semana` (`aaaa-Www`, ISO) e `items` (hasta 3 frases) |
| `trimestral` | Revisiones trimestrales: `{aaaa-Tn: {fecha, nota, avisada}}`, las últimas 12. `fecha` es el día en que se cerró y `avisada`, que el bot ya avisó |
| `vencimientos` | Lista de `{id, nombre, categoria (vehiculo, seguro, suscripcion, documento, salud u otro), fecha, repeticion (ninguna, mensual, trimestral, semestral o anual), aviso (días antes, 0 a 365), importe (o null), area, tarea (id de la tarea creada o vacío), avisado (fecha de la que ya avisó el bot)}`, como mucho 100 |
| `personas` | Lista de `{id, nombre, relacion (cliente, club, trabajo, empleo o personal), cada (días entre contactos; 0 = sin aviso), ultimo (fecha del último contacto o vacío), cumple (mm-dd o vacío), notas, proyecto, historial: [{fecha, nota}] (los 30 últimos)}`, como mucho 300. Datos privados: no salen hacia ningún modelo ni hacia el MCP |
| `personas_avisado` | Fecha del último resumen de personas que mandó el bot (uno al día) |
| `lunes_avisado` | Fecha del último lunes en que el bot mandó el repaso (estancados y vencimientos) |
| `desgloses` | Desgloses de metas que esperan en Decidir (como mucho 10): `{id, area, meta, fecha, proveedor, raiz, ramas, tareas: [{texto, minutos, energia, fecha}]}`. Al aprobar o descartar se quitan |
| `bloques` | Bloques de tiempo de la vista Día: `id`, `fecha`, `ini` y `fin` (`hh:mm`), `texto` (hasta 200), `ar` y, si sale de una tarea, `tarea` (su id). Solo viven aquí: no se escriben en ningún calendario. Se borran los de hace más de 60 días; hasta 500 |
| `equilibrio` | Rueda de equilibrio: `{semana ISO: {área: 1 a 10}}` con las cinco áreas sin Finanzas (que sale en la rueda solo de lectura). Se guardan las últimas 104 semanas |
| `capsula` | La cápsula del tiempo, si se ha escrito: `nota` (ruta dentro de la bóveda de conocimiento), `abrir`, `escrita`, `carta` (copia por si la nota desaparece), `objetivos` (las seis áreas al escribirla) y `avisada` (el bot ya avisó de que se abrió). Si está mal formada se trata como no escrita |

Cómo se trata el fichero:

- **Lectura tolerante.** Se normaliza al leer: lo inválido se descarta, los textos se limpian y se recortan, y las claves desconocidas se conservan. Leer no escribe nada, salvo reparar un fichero roto.
- **Escritura atómica.** Se escribe en un temporal y se sustituye el original; la versión anterior válida queda en `estado.json.bak`.
- **Un fichero roto no se pierde.** Se aparta como `estado.corrupto-AAAAMMDD-HHMMSS.json` y se recupera la última copia buena. No se borra nada.
- **Límites.** 2 000 tareas, 2 000 apuntes y 3 000 sesiones de historial.
- **Qué pasa con una sesión que se pasa de hora.** Si la sesión en marcha ya habría terminado, al leer o actualizar se pasa sola al historial con los minutos previstos.
- **Qué se rechaza.** Lo que pide quien llama no se recorta, se rechaza con un 400: texto vacío o demasiado largo, un área que no es una de las seis, minutos que no sean un entero de 1 a 240 (foco) o de 1 a 480 (tareas) y fechas que no sean `aaaa-mm-dd`.

**Terminar una sesión de foco** anota los minutos que de verdad llevaba, sin pasar de los previstos. Si no llegó a medio minuto no se anota nada. Descartarla no anota nada nunca.

### 2.2 `decisiones.jsonl`

El registro de lo que se ha hecho desde el panel: una línea JSON por acción, siempre con `cuando` (hora local, con segundos). Las líneas rotas se saltan al leer.

| `accion` | Campos | Cuándo se apunta |
|---|---|---|
| `casilla` | `archivo`, `hecha`, `texto` | Se marca o se desmarca una casilla con 📅 |
| `decision` | `id`, `aprobado`, `resultado` | Se resuelve un elemento de Decidir |
| `nota_editada` | `archivo` | Se guarda una nota de `wiki/` |
| `raw_descartado` | `archivo` | Se descarta una captura de `raw/`; al deshacerlo, se quita la marca |
| `compilacion` | `estado`, `fuentes`, `resultado` | Termina una compilación (`hecho`, `error` o `cancelado`) |
| `mappy` | `id`, `eleccion`, `resultado` | Se resuelve una nota de la bandeja de Mappy (`tarea`, `apunte`, `obsidian` o `archivar`) |

Las acciones sobre hábitos, tareas propias, apuntes y foco no pasan por aquí: sus datos están en `estado.json`.

## 3. API HTTP

El servidor solo escucha en `127.0.0.1`, por defecto en el puerto 8770.

### 3.1 Reglas generales

- **Host y origen.** Una petición cuyo `Host` no sea `127.0.0.1:<puerto>` o `localhost:<puerto>` recibe un 403 (contra DNS rebinding). Un POST con un `Origin` ajeno también.
- **Cuerpo.** Los POST llevan un objeto JSON de hasta 4 MiB (413 si es mayor). Un cuerpo que no sea un objeto o un `Content-Length` no válido dan 400.
- **Tipos estrictos.** `ok`, `hecho`, `hecha` y `deshacer` tienen que ser `true` o `false` de verdad (ni `"false"` ni `0`); `linea` un entero, y los textos, textos.
- **Errores.** Siempre un JSON `{"error": "mensaje"}`, nunca una traza:

| Código | Cuándo |
|---|---|
| 400 | Falta un campo, el tipo no es el esperado, el dato no es válido o no se puede aplicar (por ejemplo, ya hay una sesión de foco en marcha) |
| 403 | `Host` u `Origin` no permitidos |
| 404 | Ruta o página que no existe |
| 413 | Cuerpo de más de 4 MiB |
| 501 | La música no se controla desde ahí (fuera del Mac o en la demostración) |
| 502 | Falló un motor externo (Ollama, Claude, `osascript`) |
| 503 | El motor está desactivado en la configuración (`ollama.activo`, `claude.activo`) |
| 504 | El motor tardó demasiado |
| 500 | Error inesperado |

- **Cabeceras.** Todas las respuestas llevan `Cache-Control: no-store`, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY` y `Referrer-Policy: no-referrer`.

### 3.2 Páginas

| Ruta | Sirve |
|---|---|
| `/`, `/index.html` y `/panel` | El panel (`index.html`) |
| `/legado` | El panel anterior (`bishop-legado.html`) |
| `/estado.js` | Un comentario vacío: en modo servidor los datos llegan por la API |
| `/favicon.ico` | 204 |

### 3.3 Lectura (GET)

| Ruta | Parámetros | Devuelve |
|---|---|---|
| `/api/panel` | `forzar` (sin valor) | El modelo de la pantalla principal (§4.1) |
| `/api/estado` | `forzar` | El modelo del panel anterior (§4.2) |
| `/api/diagnostico` | | `version`, `python`, `raiz`, `datos`, `bovedas`, `bovedas_sin_encontrar`, `claude`, `claude_activo`, `codex`, `codex_activo`, `antigravity`, `antigravity_activo`, `ollama`, `gmail`, `calendario`, `dashboard_py` y `error_conf` |
| `/api/trabajo` | | La compilación: `estado` (`libre`, `corriendo`, `hecho`, `error` o `cancelado`), `fuentes`, `inicio`, `fin`, `antes`, `despues`, `salida` y `segundos` mientras corre |
| `/api/nota` | `archivo` | `archivo`, `texto`, `cortado`, `mtime` y `editable` de una nota `.md` de `wiki/` o `raw/` de la bóveda de conocimiento (hasta 400 000 caracteres) |
| `/api/raw` | `archivo` | `archivo`, `texto`, `cortado` y `bytes` de una captura de `raw/` (se enseñan los primeros 12 000 caracteres) |
| `/api/decidir/item` | `id` | Contenido UTF-8 completo (máximo 1 MB) y huella SHA-256 del original para detectar cambios concurrentes |
| `/api/decidir/resueltas` | | `resueltas`: hasta 200 decisiones ya tomadas, las más recientes primero. Cada una trae `id`, `t` (título), `aprobado`, `resultado`, `cuando`, `tipo` (`Wiki` o `Revisar`) y `existe` (si el fichero sigue en la bóveda, y por tanto se puede releer con `/api/decidir/item`) |
| `/api/uso` | | El enrutador de IA: `cadena` y `proveedores`, cada uno con `id`, `n`, `listo`, `orden`, `agotado_hasta` (vacío si no lo está), `ultimo_error`, `hoy` y `ultimas_5h` (llamadas); Claude suma `uso_pct`, `reserva` y `tope` |
| `/api/mappy` | | La bandeja de Mappy: `activo`, `fuentes` (`id`, `n`, `ok`, `motivo`), `items` (la más reciente primero: `id` —`a:` Notas de Apple, `f:` carpeta—, `origen`, `t`, `texto`, `fecha`, `imagen` y `propuesta`, o `null` si aún no se ha calculado), `pendientes` y `sin_propuesta`. La `propuesta` trae `accion`, `area`, `titulo`, `fecha`, `proyecto`, `confianza` (0–100), `energia` y `minutos` (solo en tareas: `baja`, `media` o `alta` y de 1 a 480; vacío y 0 si Ollama no lo sabe), `motivo` y `origen` (`ollama`, `ollama-vision` o `reglas`). Una foto leída por el modelo de visión trae además `texto` (lo transcrito), que se usa al resolverla |
| `/api/bovedas` | | `bovedas`: la principal (la de conocimiento) y las de `bovedas`, cada una con `id`, `principal`, `contexto` (si tiene `CONTEXTO.md`), `enlaces` (`CLAUDE.md`, `AGENTS.md` y `GEMINI.md`, cada uno `enlace`, `importa`, `copia`, `propio`, `roto` o `falta`) y `listo` |
| `/api/chats` | | El recolector: `activo`, `fuente` (carpeta), `existe`, `pendientes` (sesiones terminadas sin recoger) y `ultimas` (hasta 20: `sesion`, `titulo`, `fecha`, `boveda`, `nota`, `destilado`, `revisar` y `conocimiento`) |
| `/api/agentes` | | `activo`, `fuentes` (`claude`, `claude_existe`, `codex`, `codex_existe`), `en_marcha` y `sesiones` (las 40 más recientes de los últimos `agentes.dias` días: `agente` `claude` o `codex`, `sesion`, `cwd`, `carpeta`, `boveda` (si la carpeta es una bóveda o el repositorio de un proyecto), `inicio`, `fin` (último cambio), `titulo` (tu primer mensaje), `tuyos`, `suyos`, `kb` y `activa`, si cambió en los últimos 5 minutos). `hooks`: los eventos con hooks en `~/.claude/settings.json` y cuántas órdenes tiene cada uno (solo los nombres). Solo lee: no copia ni envía nada |
| `/api/finanzas` | `forzar=1` (opcional: no usa lo guardado) | `configurado`, `ok`, `motivo` (si falla), `origen` (`hoja` o `fichero`), `filas` (`[etiqueta, valor]`, hasta 30, tal cual vienen; la cabecera se salta) y `leido` (hh:mm). Nunca escribe en la hoja. Estos datos no van a ningún modelo ni al MCP |
| `/api/configuracion` | | `capas` (`comun` y `equipo`), `revisiones` para detectar ediciones concurrentes y el estado booleano de la URL ICS (`ics`); nunca devuelve la URL |

El estado de las bóvedas se guarda en caché 20 segundos; `forzar` lo vuelve a leer.

### 3.4 Cambios (POST)

Los cambios sobre datos propios devuelven `{"ok": true, "panel": …}` con el modelo ya recalculado, más el campo de la tabla. Los que tocan ficheros de las bóvedas devuelven además `"estado": …`, ya releído, para el panel anterior.

| Ruta | Cuerpo | Respuesta (además de `ok` y `panel`) |
|---|---|---|
| `/api/foco` | `accion` (`iniciar`, `terminar` o `descartar`) y, al iniciar, `texto`, `area` y `minutos` (todos opcionales: «Sesión libre», `trabajo`, 25) | `sesion`: la sesión en marcha al iniciar; la sesión anotada al terminar (`null` si llevaba menos de 30 s o no había ninguna); `null` al descartar |
| `/api/habito` | `id` y `hecho` | `habito`, con su `racha`, `hoy` y `mes` |
| `/api/habito/nuevo` | `nombre`, `area` y `tipo` (`hacer` o `evitar`) | `habito` |
| `/api/habito/borrar` | `id` (el entreno no se borra) | `habito` con su `id` |
| `/api/area/objetivos` | `area`, `largo` y `objetivos` (lista completa, hasta 5) | `area` |
| `/api/area/objetivo` | `area`, `i` (posición del objetivo) y `actual` | `objetivo` |
| `/api/tarea/nueva` | `texto` y, opcionales, `area` (`personal`), `minutos` (25), `due`, `voz` y `prioridad` (2) | `tarea` |
| `/api/tarea/propia` | `id` y `hecha` | `tarea` |
| `/api/proyecto/nuevo` | `nombre`, `area` y `boveda` (`true`: crea la bóveda como `/api/boveda/crear`; si no, proyecto sin bóveda en `estado.json`) | `proyecto` o `boveda` |
| `/api/proyecto/editar` | `id` (de un proyecto sin bóveda) y los campos que cambien: `fase`, `avance` (0 a 100), `sig`, `repo`, `nota`, `tareas` (lista), `area` o `nombre` | `proyecto` |
| `/api/proyecto/borrar` | `id` (de un proyecto sin bóveda) | `proyecto` con su `id` |
| `/api/proyecto/a-boveda` | `id` (de un proyecto sin bóveda) | `boveda`. Crea `<Nombre>-vault` con CONTEXTO.md, enlaces y un STATUS con su fase, próxima acción, tareas y repo, y quita el proyecto sin bóveda |
| `/api/diario` | `respuestas` (lista de textos, una por pregunta, hasta 1000 caracteres; pueden ir vacías) y `animo` (1 a 5) | `diario` (como en el modelo, más `nota`). Escribe o reescribe `personal/diario/AAAA-MM-DD.md` en la bóveda de conocimiento y guarda el ánimo en `estado.json`. Nada se manda a ningún proveedor de IA |
| `/api/empezar-de-cero` | `deshacer` (opcional, `true` para volver a ver todo) | `corte` (la fecha del corte, o vacío tras deshacer). Oculta lo pendiente vencido, de las bóvedas y propio, sin tocar ningún fichero |
| `/api/tarea/energia` | `id` (de una tarea propia) y `energia` (`baja`, `media`, `alta` o vacío para quitarla) | `tarea`. Las casillas de las bóvedas la llevan con el campo de Dataview `[energia:: baja]`, y la duración con `[duracion:: 15]` (minutos) |
| `/api/energia` | `nivel`: la energía de hoy (`baja`, `media`, `alta` o vacío) | `energia_hoy`. «¿Qué hago ahora?» deja para el final lo que pide más energía de la que tienes |
| `/api/tarea/prioridad` | `id` (de una tarea propia) y `prioridad` (1 crítica, 2 importante, 3 si hay tiempo) | `tarea`. Las casillas de las bóvedas llevan la prioridad en su línea, con los emojis del plugin Tasks: 🔺 o ⏫ (1), 🔼 (2), 🔽 o ⏬ (3); sin emoji, 2 |
| `/api/apunte` | `texto` y, opcional, `area` (`personal`) | `apunte` |
| `/api/apunte/borrar` | `id` | `borrado`: `true` si existía |
| `/api/mappy/resolver` | `id`, `accion` (`tarea`, `apunte`, `obsidian` o `archivar`) y, opcionales, `titulo`, `area`, `fecha`, `energia` y `minutos` (por defecto los de la propuesta; `fecha` vacía = sin fecha) | `resultado` (texto) y `mappy` (la bandeja ya sin esa nota). Crea la tarea propia (origen «Mappy») o el apunte, o escribe `raw/inbox/<fecha>-<titulo>.md` en la bóveda de conocimiento (`fuente: mappy`), o solo la archiva; después saca la nota de la bandeja y lo apunta en `decisiones.jsonl` (`accion: "mappy"`) |
| `/api/semana/foco` | `items`: lista de 0 a 3 frases (hasta 140 caracteres cada una) para la semana en curso; vacía, lo borra | `foco_semana` (como en el modelo). Se guarda en `foco_semana` de `estado.json` con la semana ISO |
| `/api/trimestral` | `nota` (hasta 2000, puede ir vacía) | `trimestral` (como en el modelo). Cierra la revisión del trimestre que toca; si no toca, error con la fecha de la próxima |
| `/api/bloque/nuevo` | `fecha`, `ini` (`hh:mm`), `minutos` (1 a 240, 30 por defecto), `texto`, `area` y `tarea` (opcional) | `bloque`. Error si pisa otro bloque del mismo día o pasa de medianoche |
| `/api/vencimiento/nuevo` | `nombre`, `fecha` y, opcionales, `categoria`, `repeticion`, `aviso` (30 por defecto), `importe` y `area` (según la categoría si falta) | `vencimiento` |
| `/api/vencimiento/borrar` | `id` | `{"ok": true, "panel": …}` |
| `/api/vencimiento/renovar` | `id` | `vencimiento` con la fecha del siguiente periodo (por delante de hoy), o `null` si no se repetía y se ha quitado |
| `/api/vencimiento/tarea` | `id` | `tarea`: la tarea propia «Renovar: …» con la fecha del vencimiento. Error si ya la tenía |
| `/api/persona/nueva` | `nombre` y, opcionales, `relacion`, `cada` (0 a 365; por defecto, según la relación), `cumple` (mm-dd), `notas` y `proyecto` | `persona`. Error si ya hay alguien con ese nombre |
| `/api/persona/editar` | `id` y los campos que cambian (los mismos que al crearla) | `persona` |
| `/api/persona/borrar` | `id` | `{"ok": true, "panel": …}` |
| `/api/persona/contacto` | `id` y `nota` (opcional, hasta 200 caracteres) | `persona` con `ultimo` = hoy y la nota al principio del historial |
| `/api/desglosar` | `area`, `objetivo` (índice de un objetivo a 12 meses; si falta, la meta del área) y `local` (por defecto `true`: solo Ollama; `false`: la cadena de IA, tipo `documento`) | `desglose`: de 3 a 8 tareas con `minutos`, `energia` y `fecha` propuestas por el método MAP. Queda en Decidir; no se crea ninguna tarea. 503 si la IA está apagada, 502 si no responde o no da un desglose válido |
| `/api/desglose/aprobar` | `id` y `tareas` (las marcadas, de 1 a 8: `{texto, fecha, minutos, energia}` como las dejó el usuario) | `tareas` (las tareas propias creadas, origen «Desglose») y `nota` (el plan en `<conocimiento>/personal/planes/AAAA-MM-DD-….md`, o vacío si no se pudo escribir). El desglose se quita |
| `/api/desglose/descartar` | `id` | `{"ok": true, "panel": …}` |
| `/api/recurso/nuevo` | `url` (http o https) y `nota` (opcional, hasta 500) | `recurso`: `{id, nuevo, titulo}`. Escribe `<conocimiento>/raw/enlaces/AAAA-MM-DD-dominio-ruta.md` con `estado: por-ver`; si el enlace ya estaba, devuelve el que había (`nuevo: false`) |
| `/api/recurso/estado` | `id` (de `recursos.lista`) y `estado` (`por-ver`, `visto`, `util` o `descartado`) | `estado_recurso`. Cambia la cabecera de la nota y, la primera vez que deja de estar por ver, apunta `visto` con la fecha |
| `/api/recursos/proponer` | `{}` | `propuestos`: cuántos enlaces (hasta 5 sin resumen) han recibido `categoria` y `resumen` de Ollama, en local, a partir del enlace y la nota (la página no se descarga). 503 si Ollama está apagado |
| `/api/bloque/borrar` | `id` | `bloque` con su `id` |
| `/api/semana/equilibrio` | `puntos`: `{área: 1 a 10}` (sin Finanzas) para la semana en curso; `{}` la borra | `equilibrio` (como en el modelo) |
| `/api/capsula` | `carta` (hasta 20 000 caracteres) y, opcionales, `abrir` (`aaaa-mm-dd`, posterior a hoy y a menos de 10 años; por defecto el 31 de diciembre del año que viene si ya es diciembre, o el de este año) y `reescribir` (`true` para sustituir una cápsula aún sellada) | `capsula`: `abrir` y `nota`. Escribe `personal/capsula-AAAA.md` en la bóveda de conocimiento (con `-2`, `-3`… si ya existe otra nota con ese nombre) y la ficha `capsula` en `estado.json` |

| Ruta | Cuerpo | Respuesta (además de `ok`, `estado` y `panel`) |
|---|---|---|
| `/api/tarea` | `archivo`, `linea` y `texto` (la línea tal como la vio el panel) | Marca o desmarca la casilla. Si la nota cambió en el disco, 400 «la nota ha cambiado; recarga el panel» |
| `/api/decidir` | `id` y `ok`; solo al aprobar una edición, también `texto` y `revision` | `resultado`: `registrado`, `copiado a …` o `actualizado · original conservado en …`. Una edición aprobada se respalda antes de escribirse; en `_para_conocimiento/` se copia el borrador a `raw/inbox/` y se conserva la fuente. Un conflicto de versión devuelve 409; al rechazar nunca se guarda el borrador |
| `/api/decidir/resumen` | `id`, `texto` y `revision` | `resumen` generado con el Ollama configurado solo si la URL apunta a `localhost` o una dirección loopback. Comprueba que el original siga intacto; 409 si cambió |
| `/api/nota/guardar` | `archivo`, `texto` y `mtime` (el de `/api/nota`) | `mtime` nuevo. 400 si la nota cambió en el disco o hay una compilación en marcha |
| `/api/chats/recoger` | `{}` o `maximo` (1 a 50; por defecto 5) | `chats`: lo de `/api/chats` más `recogidas` y `quedan`. Cada sesión de Claude Code terminada se asigna a una bóveda por su carpeta de trabajo (una bóveda o el repositorio de un proyecto; si no, la principal), se destila con Ollama en local y se escribe `<bóveda>/chats/AAAA-MM-DD-título.md`. En las bóvedas de proyecto, las tareas y decisiones van a `revisar/` y los aprendizajes a `_para_conocimiento/` (los dos, a Decidir). El jsonl en bruto nunca se copia; lo recogido se apunta en `datos/chats.json` |
| `/api/raw/descartar` | `archivo` y, opcional, `deshacer` | Apunta (o quita) la marca de descartada; no toca el fichero |

| Ruta | Cuerpo | Respuesta |
|---|---|---|
| `/api/compilar` | `archivos` (lista de rutas de `raw/`; vacía: todo lo que esté por compilar) | `{"ok": true, "trabajo": …}`. Lanza Claude Code en la bóveda de conocimiento; necesita `claude.activo` |
| `/api/compilar/cancelar` | `{}` | `{"ok": true}`; 400 si no hay nada en marcha |
| `/api/poner-al-dia` | `{}` | `al_dia`: `bovedas` (por cada bóveda de proyecto: `id`, `contexto` `listo` o `revisar`, `estado` `propuesta`, `al_dia`, `pendiente`, `sin_status` o `error`, y `propuesta` con la ruta en Decidir), `propuestas` (cuántas nuevas) y `chats` (sesiones recogidas, o `null` si el recolector no está disponible). Recoge hasta 10 chats pendientes, prepara `CONTEXTO.md` y sus enlaces, y por cada bóveda con notas cambiadas después de su `00_STATUS_CLIENTE.md` escribe `<bóveda>/revisar/AAAA-MM-DD-poner-al-dia.md` (`bishop: status`), resumida con Ollama en local o, sin Ollama, con las casillas hechas. El STATUS no se toca hasta aprobarla en Decidir: entonces el bloque «Propuesta para el STATUS» sustituye el apartado «## Puesta al día» (o se añade al final), se cambia la «Última actualización» y se guarda una copia `.00_STATUS_CLIENTE.md.<fecha>.bak`. Si ya hay una propuesta sin decidir, no se hace otra |
| `/api/boveda/preparar` | `id` (una de `/api/bovedas`) | `{"ok": true, "boveda": …, "bovedas": …}`. Crea `CONTEXTO.md` de plantilla si falta y `CLAUDE.md`, `AGENTS.md` y `GEMINI.md` apuntando a él: enlaces simbólicos si el sistema los permite; si no (Windows sin modo de desarrollador), `@CONTEXTO.md` en CLAUDE.md y GEMINI.md y una copia en AGENTS.md que se refresca antes de cada llamada. Un fichero que no creó BISHOP no se toca y sale en `respetados` |
| `/api/boveda/crear` | `nombre` (2 a 60 caracteres) | `ok`, `estado`, `panel`, `boveda` y `bovedas`. Crea `<raiz>/<Nombre>-vault` con `00_STATUS_CLIENTE.md`, `CONTEXTO.md` y los enlaces, y la añade a `bovedas` en la capa que ya la define (la del equipo si está allí). Si no puede guardar la configuración, la bóveda queda creada y `boveda.aviso` lo explica |
| `/api/mappy/proponer` | `{}` o `id` | La bandeja (como `/api/mappy`) y `propuestas` (cuántas se calcularon). Sin `id`, hasta 10 notas sin propuesta. Propone Ollama en local (lo de la bandeja no sale del equipo); sin Ollama, unas reglas con confianza 40. Se guarda en `datos/mappy.json` |
| `/api/ollama` | `messages` (lista de `{role, content}`) y, opcional, `model` | `{"text": …}` |
| `/api/claude` | `prompt` | `{"text": …}`. Pasa por el enrutador solo con Claude, para que cuente en el uso |
| `/api/ia` | `prompt` y, opcionales, `tipo` (`general`, `codigo`, `documento` o `rapido`) y `proveedor` (`auto` o uno de `claude`, `chatgpt`, `antigravity` y `ollama`) y `boveda` (una de `/api/bovedas`: los CLI arrancan en ella y leen su contexto; Ollama recibe su `CONTEXTO.md` como mensaje de sistema) | `text`, `proveedor`, `nombre`, `motivo` (p. ej. «↪ Claude agotado hasta las 15:40 → responde ChatGPT», vacío si respondió el primero) y `saltados` (`proveedor` y `motivo` de cada uno que no respondió). Con `auto` se sigue `ia.cadena`, saltando lo no conectado, lo agotado y Claude si pasa de la reserva (salvo `codigo` y `documento`); con `rapido` se prueba antes Ollama. Si nadie responde, 502 con el resumen. Con un proveedor concreto, su propio error (503 apagado, 502 fallo o agotado, 504 tiempo) |
| `/api/configuracion` | `capa` (`comun` o `equipo`), `revision`, `valores` y, opcional, `borrar_ics` | `ok`, `reiniciar` y el editor actualizado; 409 si la capa cambió desde que se leyó |
| `/api/music` | `cmd` (`play`, `pause`, `next` o `prev`) y, opcional, `lista` | `{"pista": …}`. Solo en el Mac, con la app Música |
| `/api/apagar` | `{}` | `{"ok": true}` y el servidor se cierra (lo usa `--reiniciar`) |
| `/mcp` | Mensaje JSON-RPC | Ver el §5. Un GET da 405 |

`/api/foco` no admite `origen` ni `chat` del cliente: el panel no puede hacerse pasar por Telegram.

En **Decidir**, leer y editar no escriben en las bóvedas. Si cambia el borrador, Aprobar/Rechazar se bloquean hasta que **Actualizar resumen** responda; una edición posterior invalida la síntesis. Ollama debe estar configurado en el equipo, y un error conserva el borrador para reintentar. Solo Aprobar aplica la edición; el respaldo oculto `.original.bak` no vuelve a entrar en la cola de propuestas.

## 4. Modelos

### 4.1 `/api/panel`

Todo lo que pinta la pantalla principal, ya con la forma que necesita. Se calcula al vuelo y no escribe nada.

| Clave | Contenido |
|---|---|
| `fuente` | `real` o `demo` |
| `hoy`, `generado` | La fecha de hoy y el momento en que se generó |
| `areas` | Las seis áreas de `estado.json` |
| `habitos` | `id`, `n`, `ar`, `racha`, `hoy`, `mes` y, si los tienen, `entreno`, `meta_semana` y `tipo` (`evitar`) |
| `tareas` | Las abiertas y las hechas hoy: `id`, `x`, `p` (de dónde sale), `d` (etiqueta de fecha), `col`, `ar`, `min`, `voz`, `due`, `hecha`, `pri` (prioridad 1, 2 o 3) y, si se indica, `en` (energía que pide: `baja`, `media` o `alta`). En las casillas, `min` sale de `[duracion:: N]` o vale 25. `col` es `v` (vencida), `h` (hoy), `s` (esta semana) o `a` (más adelante o sin fecha); dentro de cada columna van antes las de prioridad 1. Cerrar una tarea de prioridad 1 suma 2 puntos más en la puntuación del día (con el mismo tope de 40). Las de las bóvedas traen `archivo`, `linea` y `texto`; las propias, `propia: true`; las de la factoría, `ro: true` y `est` (no se pueden marcar desde aquí) |
| `hechas_hoy` | Ids de las tareas hechas hoy |
| `ahora` | `tarea`, `pendientes` y `motivo`: la siguiente acción (lo vencido, lo más antiguo primero, y después lo de hoy) |
| `decidir` | Lo que espera tu visto bueno: `id`, `tipo`, `t`, `p`, `o` y `accion` |
| `bandeja` | Filas `[origen, color, texto, fecha]` de lo último que ha entrado (correo, capturas y propuestas) |
| `correo` | `ok`, `no_leidos` (el total de sin leer), `motivo`, `triado` y `items` (los últimos, sin cuerpo). El número de sin leer sale de `no_leidos`, no de contar `items` |
| `conocimiento` | `grupos`, `embudo`, `pendientes`, `ultima`, `boveda`, `trabajo` y `puede_compilar` |
| `biblia` | Los prompts guardados: `[id, título, texto]` |
| `notas` | Los apuntes, el más reciente primero |
| `eventos` | `{aaaa-mm-dd: [[título, hora, área]]}`; la hora es `hh:mm`, `todo el día` o `tarea` |
| `proyectos` | `id`, `ar`, `n`, `a`, `f`, `w`, `repo`, `b`, `c`, `hace`, `dias`, `sig`, `hitos`, `tareas` y `adr`. Los de las bóvedas y, detrás, los que no tienen bóveda (`ligero: true`, `b` vacío, `a` «sin bóveda») |
| `foco` | `hist_hoy`, `activo`, `min_hoy` y `sesiones_hoy`. `activo` suma `restante` (segundos) y nunca lleva `chat` |
| `puntuacion` | `total` sobre 100, repartido en `tareas` (8 por cada tarea hecha hoy, hasta 40), `foco` (un punto por cada 3 min, hasta 30), `hab` (4 por hábito, hasta 20) y `ent` (10 si hoy hay entreno) |
| `semana` | `titulo`, `kpis`, `heat` (actividad histórica en las bóvedas, conservada por compatibilidad), `heat_detail` (112 días con contadores de `trabajo`, `personal`, `tareas`, `entrenos` y minutos de `foco`), `scores`, `tareas_prev`, `foco_prev`, `tareas_ant`, `acum` y `resumen` |
| `foco_semana` | `semana` (la ISO de hoy), `items` (las frases de esta semana; vacío si aún no se ha fijado) y `anterior` (las de la semana pasada, como referencia mientras no hay nuevas) |
| `diario` | `activo`, `hora`, `preguntas`, `hecho` (si hoy ya está), `animo` (el de hoy o `null`), `semana` (`[{fecha, animo}]` de los últimos 7 días) `puede` (si existe la bóveda de conocimiento) y `cruce` (hábitos × ánimo de los últimos 90 días: `dias` con ánimo, `minimo` (14) y, si llega, `habitos` con `id`, `n`, `evitar`, `con` y `sin` (ánimo medio los días que se hizo y los que no) y `dias_con`) |
| `empezar_de_cero` | `fecha` (el corte, o vacío) y `ocultas` (cuántas pendientes con fecha anterior no se enseñan) |
| `energia_hoy` | La energía de hoy (`baja`, `media`, `alta`) o vacío si aún no la has dicho. «¿Qué hago ahora?» (`ahora`) propone antes las de prioridad 1; luego lo que no pide más energía que la de hoy; dentro, lo vencido, lo de 3 minutos o menos y el resto |
| `trimestral` | `toca` y `ultima` (`{trimestre, fecha}` o `null`). Si no toca, `proxima` (fecha). Si toca (última semana del trimestre y dos primeras del siguiente): `trimestre` (`aaaa-Tn`), `hasta`, `hecha` (fecha o vacío), `nota`, `objetivos` (de todas las áreas, con `ar`, `texto`, `actual`, `meta`, `unidad` y `pc`) y `equilibrio` (media de la rueda en el trimestre o `null`) |
| `vencimientos` | `lista` (ordenada por fecha; cada uno con lo guardado salvo `avisado`, más `falta` en días, `vencido` y `avisar`, si ya está en sus días de aviso), `avisar` (cuántos), `mensual` (lo que suman al mes los que se repiten y tienen importe), `categorias` y `repeticiones`. También salen en `eventos` como «Vence: …», todo el día |
| `personas` | `lista` (por nombre; cada una con lo guardado más `dias` desde el último contacto o `null`, `toca` si han pasado `cada` días o más, y `cumple_en`, días hasta el cumpleaños o `null`), `toca` (cuántas), `cumples` (`{id, nombre, en}` de los próximos 14 días), `relaciones` y `cada` (días por defecto de cada relación) |
| `desgloses` | Lo guardado en `estado.json` → `desgloses`, tal cual: lo pinta Decidir |
| `recursos` | `lista` (los enlaces de `<conocimiento>/raw/enlaces/`, los más nuevos primero: `id`, `url`, `titulo`, `nota`, `estado` (`por-ver`, `visto`, `util` o `descartado`), `fecha`, `visto`, `categoria`, `resumen`, `dias` y `viejo`, si lleva más de 14 días por ver), `cuenta` (por estado), `viejos` y `sin_propuesta` |
| `bloques` | `lista` (los bloques de ayer a 13 días vista) y `activo` (el bloque en curso ahora, con `restante` en segundos, o `null`) |
| `equilibrio` | `semana`, `actual` y `anterior` (`{área: 1 a 10}` de esta semana y de la pasada), `historico` (`[{semana, media}]`, las últimas 12) y `areas` (las que se puntúan) |
| `capsula` | `estado` (`sin_escribir`, `sellada` o `abierta`), `abrir`, `escrita`, `faltan` (días), `nota` y `puede` (si existe la bóveda de conocimiento). Solo cuando está `abierta` trae `carta` (el texto de la nota, o la copia de `estado.json` si la nota ya no está) y `entonces` (las metas de las seis áreas al escribirla: `ar`, `n`, `meta` y `prog`) |
| `stats` | Contadores de `conocimiento` y de la `bandeja`. `hoy` es una aproximación: cuenta las capturas pendientes con fecha de hoy |
| `fuentes` | `bovedas`, `gmail`, `calendario`, `ollama` y `claude` |
| `motores` | `[nombre, estado, detalle, color]` de Ollama, Claude, Gmail, el calendario y las bóvedas |

### 4.2 `/api/estado` (panel anterior)

Es lo que lee `/legado` y lo que imprime `--json`: `generado`, `hoy`, `fuentes`, `correo` (con `correos`), `columnas`, `tareas`, `proyectos`, `eventos`, `bandeja`, `decidir`, `conocimiento`, `biblia`, `recursos` (los enlaces guardados, §3.4 `/api/recurso/nuevo`), `inicio`, `semana` (con `cerrado`, `atascado` y `aprendido`) e `ia` (`motores`, `pipe`, `flujos` y `ordenes`). Las tareas de la columna `d` son las hechas en los últimos 7 días.

## 5. MCP

`/mcp` implementa MCP sobre HTTP (Streamable HTTP, respuestas JSON y sin sesiones). El servidor se presenta como `bishop`. Para añadirlo a Claude Code:

```
claude mcp add --transport http bishop http://127.0.0.1:8770/mcp
```

| Herramienta | Qué hace |
|---|---|
| `tareas_listar` | Tareas abiertas; `columna` opcional: `v`, `p`, `b` o `e` |
| `proyectos_estado` | Fase, avance, bloqueos y fechas de cada proyecto |
| `decidir_listar` | La cola de Decidir. Solo lectura |
| `calendario_hoy` | Los eventos de hoy |
| `correo_triado` | Correos sin leer: remitente, asunto y fecha, sin el cuerpo |
| `conocimiento_buscar` | Busca texto en `wiki/` y `raw/` (`consulta` y `limite`, de 1 a 30) |
| `ollama_preguntar` | Una pregunta al modelo local |
| `musica_control` | `orden` (`play`, `pause`, `next` o `prev`) y `lista` opcional |

A propósito no hay herramientas para resolver Decidir, crear tareas ni escribir en las bóvedas: una IA no aprueba sus propias acciones. El correo y las capturas de `raw/` son texto externo no fiable, y las descripciones de las herramientas lo avisan.

## 6. Telegram

Opcional y apagado por defecto. El bot pregunta a Telegram («long polling»): no abre ningún puerto. Solo contesta a los chats de `telegram.chat_ids`; un chat desconocido no recibe respuesta y la consola enseña su número para que lo añadas. El token no se escribe nunca en la consola ni en los errores, y tampoco el contenido de los mensajes.

| Mensaje | Respuesta |
|---|---|
| `/status` o «BISHOP, dime status» | La fecha, la puntuación del día, las tareas vencidas y de hoy, el próximo evento, las decisiones pendientes, los correos sin leer y los proyectos estancados. Solo cifras: ni títulos ni nada del correo |
| `/ahora` | La siguiente acción y por qué |
| `/foco [minutos] [texto]` | Empieza una sesión de foco (25 minutos por defecto, de 1 a 240) y avisa en el mismo chat cuando termina. Con otra en marcha, no empieza una segunda |
| `/foco parar` | Para la sesión y apunta los minutos reales (§2.1) |
| `/uso` | Cómo va cada proveedor de IA (listo, sin conectar o agotado hasta cuándo), las llamadas de hoy, el uso estimado de Claude en las últimas 5 h y la cadena |
| `/vence` o `/vence nombre dd/mm[/aaaa]` | Lo que vence en los próximos 30 días, o apunta un vencimiento (categoría y repetición por palabras clave) |
| `/personas` | Cumpleaños de hoy y con quién hace tiempo que no hablas |
| `/contacto Nombre [nota]` | Apunta que hoy has hablado con esa persona (sin distinguir mayúsculas ni tildes) |
| Un enlace (con o sin texto) | Lo guarda en `<conocimiento>/raw/enlaces/` como «por ver» (el texto va de nota) |

Cuando el enrutador marca un proveedor de IA como agotado, el bot avisa una vez a cada chat autorizado de hasta cuándo, y de que mientras responde el siguiente de la cadena.

Los lunes, desde las 9:00 y una sola vez, el bot manda el repaso de la semana: proyectos estancados (7 días o más sin cambios) y lo que vence en los próximos 30 días. Si no hay nada, no escribe.

El día que se abre la cápsula del tiempo (o en cuanto el bot vuelva a estar en marcha, si ese día estaba apagado), avisa una sola vez a cada chat autorizado. El aviso no lleva la carta, solo la fecha en que se escribió.

Las sesiones que empiezan por aquí llevan `origen: "telegram"` y el `chat` en `estado.json`. Con el bot en marcha el panel no se apaga por inactividad. No lo arranques en dos sitios con el mismo token: Telegram contesta con un 409.
