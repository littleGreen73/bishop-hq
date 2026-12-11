# BISHOP

Tu centro de mando personal, en local. Lee tus bóvedas de Markdown (Obsidian), tu correo y tu calendario; guarda aparte lo suyo (hábitos, tareas sueltas, apuntes, sesiones de foco) y te lo enseña en un panel oscuro. Si quieres, también contesta por Telegram y se deja consultar desde Claude Code (MCP).

Solo usa Python 3.9 o posterior y su biblioteca estándar: no hay nada que instalar. BISHOP es a la vez el panel y el asistente; el paquete de Python se llama `bishop`.

## Probarlo en un minuto

```
python -m bishop --demo
```

Abre http://127.0.0.1:8770 con datos de ejemplo en una carpeta temporal: no lee ni escribe nada tuyo. Se para con Ctrl+C.

## Usarlo con tus bóvedas

1. Crea `bishop.local.json` (es solo tuyo y no se sube a git) con la carpeta que contiene tus bóvedas:
   ```json
   { "raiz": "C:/ruta/a/tus/bovedas" }
   ```
   `bishop.local.ejemplo.json` enseña todas las opciones de Gmail, Calendar, Claude y Telegram; copia solo las que uses. Si el repositorio está dentro de la carpeta de las bóvedas, no hace falta `raiz`.
2. Arráncalo con `python -m bishop` o con doble clic en `Abrir BISHOP.bat` (Windows) o `abrir-bishop.command` (Mac). Los dos reinician el servidor si ya estaba en marcha.
3. Si algo no aparece, `python -m bishop --diagnostico` dice qué bóvedas encuentra y qué fuentes están activas.

La guía completa, con Gmail, Calendar, Claude, Syncthing y el arranque automático en el Mac Mini, está en [GUIA-PILOTO.md](GUIA-PILOTO.md).

## Qué hay dentro

- **El panel** (`index.html`): estilo Graphite Data, solo oscuro, con selector de acento (Gris, Limón y tres combinaciones), Configuración desde Inicio o el dock, muestras de color y una paleta editable. Los acentos personalizados se guardan en el navegador. En Configuración → Aplicación puedes editar los JSON comunes y locales sin abrirlos a mano. En Inicio, el hueco del «¿Qué hago ahora?» es el **hub de Foco**: Pomodoro, Notas y Mapa (un mapa mental de tus notas). El dock agrupa las vistas en Hoy, Trabajo, Información, IA, Sistema y Ajustes; recuerda la última vista de cada grupo. La revisión semanal distingue Trabajo, Personal, Tareas, Entrenos y Foco con los colores de la paleta de acentos. Sistema y Salud muestran solo estados que ya informa el servidor. Terminal es informativa: no ejecuta comandos; Tailscale, Syncthing, monitorización y terminal segura siguen pendientes de integración.
- **Tus datos reales**: proyectos, tareas con 📅, calendario, correo, conocimiento (`raw/` y `wiki/`) y la cola de Decidir, leídos de tus bóvedas.
- **Lo propio de la app**: hábitos, tareas sueltas, apuntes y sesiones de foco, en `datos/estado.json`.
- **Telegram** (opcional): `/status`, `/ahora` y `/foco` desde el móvil.
- **MCP** para Claude Code: consulta tareas, proyectos, Decidir, calendario, correo y conocimiento. Es de solo lectura (salvo la música y Ollama).
- **El panel anterior**, que sigue en http://127.0.0.1:8770/legado (`bishop-legado.html`).

## Opciones

`python -m bishop [opciones]`

| Opción | Qué hace |
|---|---|
| *(ninguna)* | Arranca el panel en http://127.0.0.1:8770 y abre el navegador |
| `--demo` | Usa datos de ejemplo en una carpeta temporal. No se combina con `--raiz` ni con `--datos`, no controla la música y no arranca Telegram |
| `--diagnostico` | Comprueba rutas, bóvedas, motores, fuentes y Telegram |
| `--probar` | Con `--diagnostico`, hace una pregunta real a Claude |
| `--resumen` | Imprime el resumen corto del día (proyectos, tareas, Decidir y conocimiento) |
| `--chats` | Recoge las sesiones de Claude Code terminadas y las destila (con Ollama, en local) en notas de la bóveda de cada proyecto; para una tarea programada |
| `--migrar MAPA` | Informe de lo que pasaría de la carpeta `legacy` a las bóvedas según un mapa JSON (nuevos, iguales y colisiones). No copia nada |
| `--aplicar` | Con `--migrar`, copia de verdad: en una colisión gana el más reciente y lo que se sustituye queda en `datos/migracion-respaldo/` |
| `--json` | Imprime el estado completo en JSON |
| `--estatico` | Escribe `estado.js` para abrir `bishop-legado.html` sin servidor (solo lectura) |
| `--puerto N` | Usa otro puerto (por defecto el 8770; el 8765 lo usa `dashboard.py`) |
| `--no-abrir` | No abre el navegador |
| `--reiniciar` | Cierra el servidor que esté en marcha y arranca de nuevo |
| `--siempre` | No se apaga tras 60 minutos sin uso (se activa solo si el bot de Telegram está en marcha) |
| `--raiz RUTA` | Carpeta que contiene las bóvedas |
| `--datos RUTA` | Carpeta de los datos propios |
| `--version` | Muestra la versión |

## Configuración y datos

La configuración se mezcla por capas: valores por defecto, luego `bishop.json` (común, va en git) y luego `bishop.local.json` (tuya). Los dos ficheros se leen en cada petición, así que casi todo se aplica sin reiniciar; solo hay que reiniciar si cambias `raiz`, `puerto` o `telegram.activo`.

El panel permite editar ambas capas desde **Configuración → Aplicación**. La capa local prevalece sobre la común; el editor conserva campos que no cambies, avisa si detecta una edición concurrente y no muestra la URL privada del calendario. Las credenciales de Gmail y el token de Telegram se siguen gestionando por sus ficheros o variables de entorno. La paleta de color se gestiona por separado en **Configuración → Acentos**.

| Qué | Cómo se elige |
|---|---|
| Carpeta de las bóvedas | `--raiz`, la variable `BISHOP_RAIZ`, la clave `raiz` o, si no, la carpeta que contiene a la del programa |
| Carpeta de datos propios | `--datos`, la variable `BISHOP_DATOS` o `datos/` junto al programa |
| Clave de aplicación de Gmail | La variable `BISHOP_GMAIL_CLAVE` o el fichero `.gmail_clave` |
| Token del bot de Telegram | La variable `BISHOP_TELEGRAM_TOKEN` o el fichero `.telegram_token` |

En `datos/` viven `estado.json` (con su copia `.bak`) y `decisiones.jsonl`. Si `estado.json` se rompe, el programa lo aparta con su nombre y fecha, no borra nada y recupera la última copia buena. Todas las claves, el formato de los ficheros y la API están en [docs/ESQUEMA.md](docs/ESQUEMA.md).

## Telegram

Es opcional y viene apagado. Para activarlo: crea un bot con @BotFather, guarda su token en `.telegram_token`, pon `"telegram": {"activo": true, "chat_ids": [...]}` en `bishop.local.json` y reinicia. Solo contestan los chats de `chat_ids`; el primer mensaje de un desconocido muestra su número en la consola para que lo añadas. Pasos y avisos en el apartado 10 de [GUIA-PILOTO.md](GUIA-PILOTO.md).

## Pruebas

```
python -m unittest discover -s tests -t .
```

Ejecuta todo, incluidas las pruebas de la interfaz si Node.js está instalado. Para solo la interfaz: `node --test tests/ui`. El programa tiene que seguir funcionando con Python 3.9, así que conviene repetir la orden con ese intérprete (`python3.9 -m unittest discover -s tests -t .`). Los datos de las pruebas son los de `demo/` y `tests/golden/`.

## Estructura

```
bishop/        el programa (paquete de Python): CLI, servidor, datos, Telegram, MCP…
index.html        el panel
bishop-legado.html    el panel anterior (/legado)
bishop.json    configuración común
demo/             bóvedas, correo y datos de ejemplo para --demo y las pruebas
tests/            pruebas (unittest) y tests/ui (node:test)
docs/             ESQUEMA.md (configuración, datos, API y MCP)
docs-site/        la web de documentación (GitHub Pages)
datos/            lo que guarda la app (se crea sola; fuera de git)
```

## Más documentación

Todas las guías se pueden leer también en la web: https://littlegreen73.github.io/bishop-hq/ (se genera desde `docs-site/`).

- [GUIA-PILOTO.md](GUIA-PILOTO.md): uso diario, fuentes, Syncthing y arranque en el Mac Mini.
- [TRASPASO.md](TRASPASO.md): decisiones de diseño, estado del MVP y siguientes pasos.
- [docs/ESQUEMA.md](docs/ESQUEMA.md): configuración, ficheros de datos, API HTTP y herramientas MCP.

## Privacidad y seguridad

- El servidor solo escucha en `127.0.0.1`, comprueba `Host` y `Origin` (contra DNS rebinding) y no admite cuerpos de más de 4 MiB.
- Las claves, el token, `bishop.local.json`, `datos/` y `estado.js` están en `.gitignore`.
- En tus bóvedas solo escribe lo que tú pides: marcar una casilla con 📅, aprobar una propuesta, guardar una nota del wiki o compilar. Todo queda apuntado en `decisiones.jsonl`.
- El MCP no puede resolver Decidir, crear tareas ni escribir en las bóvedas: una IA no aprueba sus propias acciones.
- El correo se lee en modo solo lectura y no se marca nada como leído.
