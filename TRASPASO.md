# BISHOP — traspaso a Claude Code

> Contexto para continuar en Claude Code. Este fichero está en la raíz del repo `bishop-hq`: pásale este texto a Claude Code al empezar. La guía de uso es `GUIA-PILOTO.md` y el detalle técnico (configuración, datos, rutas HTTP, MCP y Telegram), `docs/ESQUEMA.md`.

## Qué es

BISHOP es el centro de mando personal de Luis Miguel: correo, trabajo, tareas, calendario, conocimiento e IA. El asistente que vive detrás se llama igual. Corre en el **Mac Mini M4 (16 GB)**, con entrada por **Telegram** cuando no está en casa.

## Estado actual

- **MVP en `main`.** El servidor es el paquete `bishop/` (`python -m bishop`; solo biblioteca estándar, Python 3.9 o posterior). El panel es `index.html`: una sola página, HTML + CSS + JS vanilla, sin dependencias ni build, que pinta lo que calcula `/api/panel`.
- Lo propio del panel (tareas creadas ahí, hábitos, notas rápidas y sesiones de foco) se guarda en `datos/estado.json`, junto al programa; el Markdown de las bóvedas solo se toca cuando se aprueba o se marca algo.
- Sin servidor, o con `python -m bishop --demo`, el panel usa datos de ejemplo y lo avisa junto al buscador.
- Bot de Telegram real y opcional (`/status`, `/ahora`, `/foco`), apagado por defecto.
- Pruebas: `python -m unittest discover -s tests -t .` y `node --test tests/ui`.
- Prototipo original (diseño anterior, solo con datos de ejemplo): https://claude.ai/artifact/KBDJwpiRMuHM9kmXkWqSJg
- El diseño visual **Graphite Data está aprobado**. No hay que rediseñar, solo seguir conectándolo a datos reales.

## Decisiones de diseño (no cambiar sin preguntar)

- **Graphite Data, solo tema oscuro** (no hay tema claro): minimalista, por widgets (rejilla bento). Sin melocotón como acento. Configuración separa **Acentos** y **Aplicación**. Acentos ofrece Gris `#E5E7EB`, Limón `#E6F06A` (por defecto), tres tríos de colores y paleta editable; lo personalizado se persiste en `localStorage['bishop-acentos']`. Aplicación permite editar `bishop.json` y `bishop.local.json` con validación y revisión de concurrencia; las credenciales se mantienen fuera de esos JSON. El icono de Inicio y el dock abren Configuración.
- **Sin scroll vertical de página** en escritorio: como mucho, scroll dentro de las tarjetas. Aprovechar el ancho. Excepción: en ventanas bajas (menos de unos 700 px), si una pantalla no cabe, se desplaza el contenido en vez de aplastar o solapar las tarjetas.
- Las tarjetas miden lo que su contenido, sin estirarse para llenar la pantalla. En Inicio se muestran pocos elementos y el detalle queda en cada pantalla.
- Navegación con **dock agrupado** abajo, nunca con panel lateral: Hoy (Inicio y Calendario), Trabajo (Tareas, Proyectos, Áreas, Decidir y Semana), Información (Correo, Notas, Mapa, Mappy y Conocimiento), IA (Prompt y La IA), Sistema (Sistema, Salud y Terminal) y Ajustes (Configuración). Cada grupo conserva la última vista visitada y las pestañas de cabecera permiten cambiar entre sus pantallas. La cápsula central conserva el acceso a Foco; Música sigue siendo un control independiente. Los lanzadores van también en un dock dentro de Prompt: la Biblia de prompts (y, solo con datos de ejemplo, unas skills de muestra).
- **Foco · Notas · Mapa.** El hueco que antes ocupaba «¿Qué hago ahora?» (tarjeta de Inicio y botón central del dock) es ahora un centro de foco. En Inicio, la tarjeta **Foco** tiene tres pestañas (Pomodoro, Notas y Mapa); la cápsula central del dock abre Foco y, mientras hay una sesión en marcha, muestra la cuenta atrás. Notas y Mapa están en el grupo Información. «¿Qué hago ahora?» sigue en la tecla **A**, en ⌘K, en la pantalla Tareas y dentro de la pestaña Pomodoro.
- Nada sale sin visto bueno: correos, PR, requisitos y gastos pasan por **Decidir**.
- Todo en español.

## Pantallas

| Pantalla | Contenido |
|---|---|
| Inicio | Barra de días + puntuación del día, correo y proyectos estancados; banda que recorre las 6 áreas (meta y avance); bento con Hoy (grande), Te toca decidir, la tarjeta **Foco · Notas · Mapa** y Bandeja CG |
| Tareas | Columnas Vencidas / Hoy / Esta semana / Algún día, filtro por área, formulario "Nueva tarea" y «¿Qué hago ahora?». Con servidor: las casillas con 📅 de las notas, las tareas propias y las de la factoría (estas, solo de lectura y en «Algún día») |
| Calendario | Mes y semana, eventos por área, panel del día |
| Correo | Gmail triado en Responder / Revisar / Archivar; con servidor salen los no leídos y se puede crear una tarea desde un correo; los borradores solo salen con "Aprobar y enviar" |
| Proyectos | Tarjetas con área, próxima acción obligatoria y aviso de **estancado** (≥7 días sin cambios y no pausado); ficha con hitos, tareas y ADR |
| Áreas | 6 áreas → meta → hábitos con racha, proyectos y tareas; desglose de la puntuación |
| Conocimiento | Embudo captado → revisado → útil → wiki; notas por revisar; compilar y revisar una a una |
| Decidir | Cola de validación (`revisar/` y `_para_conocimiento/`; en la demo, también "Traspaso" de lo vencido) |
| Semana | Revisión semanal (lo cerrado, lo atascado y lo aprendido), puntuación media y mapa diario de 16 semanas: Trabajo, Personal, Tareas, Entrenos y Foco; cada actividad tiene un color estable de la paleta de acentos y la intensidad muestra su cantidad o los minutos de foco. Debajo de «Planificar», la **cápsula del tiempo**: una carta que se sella hasta la fecha elegida (por defecto el 31 de diciembre del año que viene), se guarda en `personal/capsula-AAAA.md` de la bóveda de conocimiento y, ese día, sale en Inicio y en Semana con las metas de entonces y las de ahora; el bot de Telegram avisa |
| La IA | Con servidor, el estado real de Ollama, Claude, Gmail, Calendar y las bóvedas; sin servidor, además, sesiones de Claude Code, ejecuciones, flujos n8n, servidor MCP y órdenes de Telegram de ejemplo |
| Prompt | Chat con Auto / Ollama / Claude, contexto, "Guardar en", dock con la Biblia de prompts |
| Sistema | Fuentes y bóvedas informadas por el modelo; equipos, Syncthing, Tailscale, n8n y métricas se muestran como pendientes hasta que exista una fuente conectada |
| Salud | Estados observables de las fuentes disponibles; Telegram, n8n, Whisper, Syncthing y copias no se presentan como monitorizados ni tienen acciones de reinicio |
| Terminal | Estado informativo, sin ejecución de comandos. La integración ttyd + tmux requiere un servicio local autenticado y controles de acceso explícitos |
| Foco | Pomodoro de 15, 25, 50 o 90 minutos (el servidor admite de 1 a 240), sonido ambiente generado, brillo según la hora, tarea elegida, historial de hoy. Sin pausa: se empieza, se termina (apunta los minutos que llevabas, sin pasar de los previstos) o se descarta |
| Notas | Apuntes rápidos por área, con filtro y buscador; cada uno se puede ver en el mapa o borrar |
| Mapa | Mapa mental de esas notas: una rama por área, alrededor de lo que tienes en foco; al pulsar una nota se abre en Notas |

Extras: buscador ⌘K, tecla **A** = ¿Qué hago ahora?, espacio = empezar foco, minirreproductor de **Apple Music** (botón Música del dock).

## Modelo de áreas

Trabajo · Clientes · Salud · Estudio · Personal · **Finanzas (pendiente)**. Cada tarea, hábito y proyecto lleva `ar` (id del área).

**Puntuación del día (0–100):** tareas cerradas (8 c/u, máx. 40) + foco (1 punto cada 3 min, máx. 30) + hábitos (4 c/u, máx. 20) + entreno (10).

## Arquitectura

- **Dos orígenes de datos.** El Markdown de las bóvedas (casillas con 📅, `00_STATUS_CLIENTE.md`, `tasks/`, `wiki/`, `raw/`, `revisar/`) sigue siendo la fuente de lo que ya vivía allí: el programa lo lee en cada petición y solo lo escribe cuando se lo pides. Lo propio del panel (hábitos, tareas creadas en él, notas rápidas y sesiones de foco) va en `datos/estado.json`, con escritura atómica y copia `.bak`. El modelo que pinta el panel (`/api/panel`) se calcula al momento con las dos cosas. (La idea inicial era que `estado.json` fuese la única fuente de verdad y el Markdown solo la vista, tomada del Jarvis de Sid Bharath; cambió para no duplicar lo que ya vive en las bóvedas.)
- Bóvedas de Obsidian: Knowledge-vault y Hodie-vault, con Bases y Dataview. Tareas como casillas de Markdown con campos dentro de la línea.
- Cerebro: **Ollama local** (`qwen2.5:7b`, contexto 64K) para lo rápido y privado; **Claude Code con la cuenta Pro** (`claude -p`) para lo difícil. Sin API de pago.
- **Enrutador único de IA** (`bishop/enrutador.py`, Fase 4): cadena Claude → ChatGPT (`codex exec`, solo lectura) → Antigravity (`agy -p`) → Ollama, configurable en `ia.cadena`; Ollama siempre el último. Salta lo no conectado y lo agotado (aviso de límite del CLI; hasta la hora que diga o 1 h, Antigravity hasta el día siguiente), y a partir del 80 % de uso estimado de Claude en 5 h lo reserva para código y documentos. Registro de uso en `datos/uso.sqlite`. Rutas `POST /api/ia` y `GET /api/uso`; `/uso` y aviso al agotarse por Telegram. Codex y agy usan la sesión de la suscripción que guarda cada CLI (macOS y Windows); BISHOP nunca ve tokens.
- **Mappy** (`bishop/mappy.py`, Fase 2): bandeja de notas capturadas fuera de BISHOP. Lee una carpeta de `.md`/`.txt` y fotos (`mappy.carpeta`, en Mac y Windows) y, solo en macOS, la carpeta «Bandeja» de Notas de Apple por AppleScript. Ollama propone acción, área, título y fecha en local (sin Ollama, reglas con confianza baja); nada se aplica sin elegirlo: tarea, apunte, `raw/inbox/` de la bóveda de conocimiento o archivar. Lo resuelto pasa a `Procesadas` y se apunta en `decisiones.jsonl`. Rutas `GET /api/mappy`, `POST /api/mappy/proponer` y `POST /api/mappy/resolver`; pantalla **Mappy** en el grupo Información (lista de la bandeja y, a la derecha, la nota con su propuesta, título, área y fecha editables y los botones Tarea, Apunte, A Obsidian y Archivar). Al entrar relee la bandeja y pide propuesta para las que no la tienen. La demo trae cuatro notas en `fuentes/mappy` y nunca lee las Notas de verdad.
- **Contexto de IA por bóveda** (`bishop/bovedas.py`, Fase 2): cada bóveda tiene un solo `CONTEXTO.md` y `CLAUDE.md`, `AGENTS.md` y `GEMINI.md` apuntando a él. En macOS son enlaces simbólicos; en Windows sin modo de desarrollador, `@CONTEXTO.md` en CLAUDE.md y GEMINI.md y una copia en AGENTS.md que BISHOP refresca antes de cada llamada. Nunca se pisa un fichero ajeno. En Proyectos: «Preparar contexto IA» en la ficha y «Crear bóveda» (crea `<Nombre>-vault` y la añade a `bovedas`). En Prompt, el selector «Bóveda» hace que los CLI arranquen en ella (`/api/ia` con `boveda`) y Ollama recibe su CONTEXTO.md.
- **Recolector de chats** (`bishop/chats.py`, Fase 2, primero Claude Code): las sesiones terminadas de `~/.claude/projects` (también en Windows) se asignan a una bóveda por su carpeta de trabajo, se destilan con Ollama en local y quedan en `<bóveda>/chats/`. Tareas y decisiones van a `revisar/` y aprendizajes a `_para_conocimiento/`, es decir, a Decidir. Botón «Recoger chats» en Conocimiento y `python -m bishop --chats` para la pasada programada. Pendientes: Codex y Antigravity, hook SessionEnd y la tarea de las 03:00.
- **Migración desde `legacy`** (`bishop/migracion.py`, Fase 2): `python -m bishop --migrar mapa.json` escribe un informe en `datos/migracion-*.md` (nuevos, iguales, colisiones y errores) sin copiar nada; con `--aplicar` copia. En una colisión gana el más reciente y lo sustituido queda en `datos/migracion-respaldo/`. El origen no se toca y solo pasa documentación (nada de código ni `.git`). El mapa (qué carpeta de legacy va a qué bóveda; plantilla en `migracion.ejemplo.json`) se escribe en el Mac, donde están las carpetas: lo decidido es consultoría completa (wiki + raw) a la de conocimiento con `_kit` → `_archivos`, la app de macros a Hodie-vault y Autoría como proyecto aparte.
- **Fotos a un modelo con visión** (`bishop/vision.py`, Fase 4): con imágenes, el enrutador prueba primero Ollama con `ollama.modelo_vision` (local), luego ChatGPT (`codex exec --image`) y luego Claude (lee la ruta). Los HEIC se convierten con `sips` en el Mac. Mappy lee las fotos de su carpeta solo con el modelo local y guarda lo transcrito.
- **Prioridad 1/2/3** (Fase 5c, método NorthPlanner): las casillas de las bóvedas la llevan con los emojis del plugin Tasks (🔺/⏫ 1, 🔼 2, 🔽/⏬ 3; sin emoji, 2) y las tareas propias con el campo `prioridad` (círculo que se cambia con un clic y selector al crearla). Dentro de cada columna van antes las de prioridad 1, «¿Qué hago ahora?» las propone primero y cerrar una suma 2 puntos más.
- **Foco de la semana** (Fase 5c): de 1 a 3 frases por semana ISO, guardadas en `estado.json` (`foco_semana`). Se escriben en Semana (si aún no hay, se recuerda el de la semana anterior) y se ven en la barra de semana de Inicio y bajo la cabecera de Tareas. Ruta `POST /api/semana/foco`.
- **Objetivos a 12 meses y hábitos «a evitar»** (Fase 5c): cada área guarda en `estado.json` un `largo` plazo y hasta 5 `objetivos` con `actual` / `meta` / `unidad`. En Áreas se ven con barra y botón +1 y se editan en la propia tarjeta. Los hábitos pueden ser `tipo: evitar`: se marca el día en que se hace y la racha cuenta los días seguidos sin hacerlo; no puntúan ni entran en la constancia. Desde Áreas se añaden hábitos (hacer o evitar) y se borran con dos pulsaciones (el entreno no). Rutas `POST /api/area/objetivos`, `/api/area/objetivo`, `/api/habito/nuevo` y `/api/habito/borrar`.
- **Rueda de equilibrio** (Fase 5c): en Semana, autoevaluación del 1 al 10 de las cinco áreas (Finanzas sale solo de lectura) con una rueda que compara con la semana pasada y la media de las últimas semanas. Se guarda en `estado.json` → `equilibrio` (`{semana ISO: {área: puntos}}`, 104 semanas). Ruta `POST /api/semana/equilibrio`.
- **Vista Día con bloques** (Fase 5c): en Calendario, el modo «Día» tiene franjas de 30 min de 07:00 a 23:00 con los eventos del día. Para crear un bloque se arrastra una tarea a una franja, o se pulsa la tarea y luego la franja. Los bloques viven solo en `estado.json` → `bloques` y nunca se escriben en un calendario. Mientras hay un bloque en curso, el botón central del dock enseña la tarea y los minutos que quedan, y Foco ofrece empezar una sesión con él. Rutas `POST /api/bloque/nuevo` y `/api/bloque/borrar`.
- **Revisión trimestral** (Fase 5c, `bishop/trimestral.py`): toca en la última semana del trimestre y en las dos primeras del siguiente. Mientras toca, Inicio avisa con un chip y Semana enseña una tarjeta con el progreso de los objetivos a 12 meses, la media de la rueda del trimestre y una nota para cerrarla. El bot de Telegram avisa una vez por trimestre. Se guarda en `estado.json` → `trimestral`. Ruta `POST /api/trimestral`.
- **Energía y duración de las tareas** (Fase 5c): las tareas propias llevan `energia` (baja, media o alta), que se cambia con un clic en la etiqueta ⚡. Las casillas de las bóvedas usan los campos de Dataview `[energia:: baja]` y `[duracion:: 15]`. La energía de hoy se elige en Tareas o en «¿Qué hago ahora?», y caduca al día siguiente. El orden de «¿Qué hago ahora?» (también `/ahora` por Telegram) es: prioridad 1, luego lo que no pide más energía de la que tienes, lo vencido, lo de 3 minutos o menos («despejar») y el resto. Rutas `POST /api/energia` y `/api/tarea/energia`. Pendiente: que Ollama proponga energía y duración al capturar.
- **Empezar de cero**: en Tareas, el botón de la columna Vencidas (hay que pulsarlo dos veces) oculta toda tarea pendiente con fecha anterior a hoy, de las bóvedas y propia. No borra nada ni toca ninguna nota: guarda la fecha de corte en `estado.json` → `empezar_de_cero`. Bajo la cabecera se ve cuántas quedan ocultas, con «Deshacer». Ruta `POST /api/empezar-de-cero`.
- **Cierre del día** (`bishop/diario.py`, Fase 5c): cinco preguntas, configurables en `diario.preguntas`, y el ánimo del 1 al 5. Las respuestas van a `personal/diario/AAAA-MM-DD.md` de la bóveda de conocimiento y el ánimo a `estado.json` → `animo`. Se hace desde la tarjeta de Semana (Inicio avisa a partir de `diario.hora`) o por Telegram: a esa hora el bot pregunta una a una, `/cierre` lo empieza a mano y, si no contestas en 30 min, lo deja sin insistir. Nada de esto sale del equipo. Ruta `POST /api/diario`.
- **Hábitos × ánimo** (Fase 5c): en Semana, el ánimo medio de cada hábito los días que se hizo frente a los que no, en los últimos 90 días. Solo sale con 14 días o más de ánimo; antes dice cuántos faltan. Viene en el modelo como `diario.cruce`.
- **Proyectos sin bóveda** (`bishop/ligeros.py`, decisión del 11 dic): en Proyectos, «Sin bóveda» crea un proyecto ligero en `estado.json` → `proyectos_ligeros`. Su ficha se edita ahí mismo: fase, avance, repo, próxima acción, tareas y lo último hecho. Cuando crece, «Pasar a bóveda» crea `<Nombre>-vault` con su STATUS relleno y CONTEXTO.md. «Con bóveda» es lo de antes. Rutas `POST /api/proyecto/nuevo`, `/editar`, `/borrar` y `/a-boveda`.
- **Poner al día** (`bishop/aldia.py`, decisión del 11 dic): botón en Proyectos. Recoge hasta 10 chats, prepara CONTEXTO.md y sus enlaces en todas las bóvedas de proyecto y, en cada una con notas cambiadas después del STATUS, deja `revisar/AAAA-MM-DD-poner-al-dia.md` (`bishop: status`) resumida con Ollama en local. El STATUS solo cambia al aprobarla en Decidir: sustituye «## Puesta al día» y la «Última actualización», con copia `.bak`. Ruta `POST /api/poner-al-dia`.
- **Vencimientos** (`bishop/vencimientos.py`, idea 5 del Segundo Cerebro): en Áreas, tarjeta para apuntar ITV, seguros, suscripciones, documentos… (`estado.json` → `vencimientos`). Salen en el calendario como «Vence: …». «Renovado» pasa al siguiente periodo, «A tareas» crea «Renovar: …» con esa fecha. El bot avisa una vez por fecha al entrar en los días de aviso (desde las 9:00) y entiende `/vence` y `/vence ITV 15/03`. Pendiente: flujo n8n de los lunes y gastos recurrentes de Finanzas.
- **Personas** (`bishop/personas.py`, idea 4): vista nueva en Información. Lista con filtro por relación, ficha editable (cada cuántos días hablar, cumpleaños mm-dd, proyecto, notas), «Registrar contacto» con nota e historial. Arriba salen los cumpleaños de los próximos 14 días y con quién toca hablar. Bot: `/personas`, `/contacto Nombre nota` y un resumen al día desde las 9:00. Datos privados: no van a ningún modelo ni al MCP. Pendiente: importar de Contactos de Apple (necesita el Mac).
- **Un solo servidor, el paquete `bishop/`, en `http://127.0.0.1:8770`** (`python -m bishop`). Sin Docker: Música y Ollama con GPU tienen que ejecutarse en el Mac.
  - Para el panel: `/` (`index.html`; también responde en `/panel`), `/legado` (el panel anterior), `GET /api/panel`, `POST /api/foco`, `POST /api/habito`, `POST /api/tarea/nueva`, `POST /api/tarea/propia`, `POST /api/apunte`, `POST /api/claude` → `{text}`, `POST /api/ollama` → `{text}` y `POST /api/music` con `{cmd: play|pause|next|prev, lista}` → `{pista}`. Todas las rutas están en `docs/ESQUEMA.md`.
  - Para Claude Code: `POST /mcp` con `tareas_listar`, `proyectos_estado`, `decidir_listar`, `calendario_hoy`, `correo_triado`, `conocimiento_buscar`, `ollama_preguntar` y `musica_control`.
  - A propósito no hay herramientas MCP para resolver Decidir, crear tareas ni escribir en las bóvedas: una IA no debe aprobar sus propias acciones. `claude -p` tampoco se expone por MCP.
- **Telegram** con long polling (no se expone el Mac). El bot ya existe (`bishop/telegram.py`), es opcional y viene apagado. Comandos: `/status`, `/ahora`, `/foco` y «BISHOP, dime status». Las notas de voz con Whisper quedan para más adelante.
- Automatizaciones previstas, todavía sin hacer: resumen de las 7:30, Gmail → bandeja cada 15 min, Ollama revisa `raw/` a las 03:00, **traspaso de lo vencido a las 23:59** (lo aprueba Decidir).
- Integración con la Software Factory (spec-writer → builder → reviewer).

## Pendiente

- **Probar en el Mac Mini:** Música, el arranque automático con launchd (`bishop.plist`) y el emparejamiento con un bot de Telegram de verdad.
- **Decisiones por defecto aprobadas por Luis Miguel el 2026-12-02** (las specs de la bóveda `Bishop-vault` siguen en Borrador y hay que trasladar esta aprobación a ellas): terminar una sesión de foco antes de tiempo apunta los minutos que llevaba; `/status` solo da números; el tope de 240 minutos; rechazar un segundo `/foco` mientras hay una sesión en marcha; ignorar lo escrito al bot mientras estaba apagado; cada equipo con su propio `datos/`; el Pomodoro no tiene pausa; y que «Mapa» sea un mapa mental de las notas.
- **Finanzas:** aparcado. Antes hay que repensar cómo está organizado Notion y cómo encaja con las bóvedas y las páginas de Obsidian.
- Descartado: reproductor de YouTube; Kanban, finanzas y notas propios (ya los cubren Proyectos, Notion y Obsidian).
- Opcional más adelante: resumen del correo de las últimas 24 h, revisión mensual (descartada: solo trimestral), vencimientos (entregas y facturas) en el calendario, energía del 1 al 10 para "¿Qué hago?".

## Siguientes pasos propuestos (en este orden)

1. ~~Definir el esquema de `estado.json`~~: hecho, está en `docs/ESQUEMA.md`.
2. ~~Lector~~: hecho. `bishop/` llena el modelo desde las bóvedas, Gmail y Calendar, y `index.html` lo lee de `/api/panel` en lugar de los datos de ejemplo.
3. ~~Puente local~~ y ~~servidor MCP de BISHOP~~: ya están en `bishop/`. Falta probar Música y launchd en el Mac Mini.
4. Conectar del todo la pantalla La IA a datos reales: con servidor ya enseña los motores, las fuentes y las bóvedas; faltan las sesiones de Claude Code, las ejecuciones en directo y los flujos n8n.
5. ~~Bot de Telegram (BotFather) con `/status`, `/ahora` y `/foco`~~: hecho. Falta emparejarlo con un bot real en el Mac Mini.
6. Whisper para notas de voz.

## Referencias

Life OS (Wolfgangrush), Edi Life OS (Focus, áreas y metas, MCP), JARVIS de ethanplusai (runs en directo), Jarvis de Sid Bharath (¿qué hago ahora?, estancados, JSON + Markdown), Command Center y Pinax para Obsidian, HORIZON (bordes finos, latido lento). Lista completa en la nota `referencias-paneles-de-control.md` de la bóveda.
