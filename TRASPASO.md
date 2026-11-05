# Madre CG — traspaso a Claude Code

> Contexto para continuar en Claude Code. Copia este fichero y `index.html` a la raíz del repo `madre-cg` (o pásale este texto a Claude Code al empezar).

## Qué es

Madre CG (antes "Roboti HQ" / "Roboti CG") es el centro de mando personal de Luis Miguel: correo, trabajo, tareas, calendario, conocimiento e IA. **Roboti** es el asistente que vive detrás. Corre en el **Mac Mini M4 (16 GB)**, con entrada por **Telegram** cuando no está en casa.

## Estado actual

- Prototipo navegable de una sola página: `index.html` (HTML + CSS + JS vanilla, sin dependencias ni build). Datos de ejemplo y acciones simuladas.
- Versión publicada: https://claude.ai/artifact/KBDJwpiRMuHM9kmXkWqSJg
- El diseño visual está **aprobado**. No hay que rediseñar, solo conectarlo a datos reales.

## Decisiones de diseño (no cambiar sin preguntar)

- Tema oscuro, minimalista tipo Apple, por widgets (rejilla bento). Sin melocotón como acento. Acentos: azul (por defecto), turquesa, lila, gris y **Onyx** (negro puro con acento limón).
- **Sin scroll vertical de página** en escritorio: como mucho, scroll dentro de las tarjetas. Aprovechar el ancho. Excepción: en ventanas bajas (menos de unos 700 px), si una pantalla no cabe, se desplaza el contenido en vez de aplastar o solapar las tarjetas.
- Las tarjetas miden lo que su contenido, sin estirarse para llenar la pantalla. En Inicio se muestran pocos elementos y el detalle queda en cada pantalla.
- Navegación con **dock** abajo, nunca con panel lateral. Los lanzadores (Biblia de prompts, skills) también van en dock.
- Botón central del dock: **"¿Qué hago?"**. Mientras hay una sesión de foco, muestra la cuenta atrás.
- Nada sale sin visto bueno: correos, PR, requisitos y gastos pasan por **Decidir**.
- Todo en español.

## Pantallas

| Pantalla | Contenido |
|---|---|
| Inicio | Barra de días + puntuación del día, correo y proyectos estancados; carrusel de las 6 áreas; bento con Hoy (grande), Te toca decidir, ¿Qué hago ahora? y Bandeja CG |
| Tareas | Columnas Vencidas / Hoy / Esta semana / Algún día, filtro por área, botón "Pasar a hoy" |
| Calendario | Mes y semana, eventos por área, panel del día |
| Correo | Gmail triado en Responder / Revisar / Archivar; borradores que solo salen con "Aprobar y enviar" |
| Proyectos | Tarjetas con área, próxima acción obligatoria y aviso de **estancado** (≥7 días sin cambios y no pausado); ficha con hitos, tareas y ADR |
| Áreas | 6 áreas → meta → hábitos con racha, proyectos y tareas; desglose de la puntuación |
| Conocimiento | Embudo captado → revisado → útil → wiki; notas por revisar |
| Decidir | Cola de validación (incluye "Traspaso" de lo vencido) |
| Semana | Revisión semanal, mapa de constancia, foco y puntuación media |
| La IA | Estado de Ollama/Claude/Whisper/n8n/Mac, sesiones de Claude Code que esperan, ejecuciones en directo, flujos n8n, servidor MCP, órdenes de Telegram, dock de skills |
| Prompt | Chat con Auto / Ollama / Claude, contexto, "Guardar en", dock con Biblia y skills |
| Foco | Pomodoro 25/5, 50/10, 15/3 (largo cada 4), sonido ambiente generado, brillo según la hora, tarea elegida, historial |

Extras: buscador ⌘K, tecla **A** = ¿Qué hago ahora?, espacio = pausar foco, minirreproductor de **Apple Music** (botón Música del dock).

## Modelo de áreas

Trabajo · Clientes · Salud · Estudio · Personal · **Finanzas (pendiente)**. Cada tarea, hábito y proyecto lleva `ar` (id del área).

**Puntuación del día (0–100):** tareas cerradas (8 c/u, máx. 40) + foco (1 punto cada 3 min, máx. 30) + hábitos (4 c/u, máx. 20) + entreno (10).

## Arquitectura prevista

- `estado.json` = **fuente de verdad**; el Markdown de las bóvedas es la vista (idea tomada del Jarvis de Sid Bharath).
- Bóvedas de Obsidian: Knowledge-vault y Hodie-vault, con Bases y Dataview. Tareas como casillas de Markdown con campos dentro de la línea.
- Cerebro: **Ollama local** (`qwen2.5:7b`, contexto 64K) para lo rápido y privado; **Claude Code con la cuenta Pro** (`claude -p`) para lo difícil. Sin API de pago.
- **Un solo servidor, `roboti_cg.py`, en `http://127.0.0.1:8770`.** Sin Docker: Música y Ollama con GPU tienen que ejecutarse en el Mac.
  - Para el panel: `/madre` (`index.html`), `POST /api/claude` → `{text}`, `POST /api/ollama` → `{text}` y `POST /api/music` con `{cmd: play|pause|next|prev, lista}` → `{pista}`.
  - Para Claude Code: `POST /mcp` con `tareas_listar`, `proyectos_estado`, `decidir_listar`, `calendario_hoy`, `correo_triado`, `conocimiento_buscar`, `ollama_preguntar` y `musica_control`.
  - A propósito no hay herramientas MCP para resolver Decidir, crear tareas ni escribir en las bóvedas: una IA no debe aprobar sus propias acciones. `claude -p` tampoco se expone por MCP.
- Telegram con long polling (no exponer el Mac). Comandos: `Roboti, dime status`, `/ahora`, `/foco`, notas de voz con Whisper.
- Automatizaciones: resumen de las 7:30, Gmail → bandeja cada 15 min, Ollama revisa `raw/` a las 03:00, **traspaso de lo vencido a las 23:59** (lo aprueba Decidir).
- Integración con la Software Factory (spec-writer → builder → reviewer).

## Pendiente

- **Finanzas:** aparcado. Antes hay que repensar cómo está organizado Notion y cómo encaja con las bóvedas y las páginas de Obsidian.
- Descartado: reproductor de YouTube; Kanban, finanzas y notas propios (ya los cubren Proyectos, Notion y Obsidian).
- Opcional más adelante: resumen del correo de las últimas 24 h, revisión mensual y trimestral, vencimientos (entregas y facturas) en el calendario, energía del 1 al 10 para "¿Qué hago?".

## Siguientes pasos propuestos (en este orden)

1. Definir el esquema de `estado.json` (tareas, proyectos, áreas, hábitos, decidir, correo, foco).
2. Lector: script que llene `estado.json` desde las bóvedas, Gmail y Calendar, y que `index.html` lo lea en lugar de los datos de ejemplo.
3. ~~Puente local~~ y ~~servidor MCP de Madre CG~~: ya están en `roboti_cg.py`. Falta probar Música y launchd en el Mac Mini.
4. Conectar la pantalla La IA a datos reales.
5. Bot de Telegram (BotFather) con `/status`, `/ahora` y `/foco`.
6. Whisper para notas de voz.

## Referencias

Life OS (Wolfgangrush), Edi Life OS (Focus, áreas y metas, MCP), JARVIS de ethanplusai (runs en directo), Jarvis de Sid Bharath (¿qué hago ahora?, estancados, JSON + Markdown), Command Center y Pinax para Obsidian, HORIZON (bordes finos, latido lento). Lista completa en la nota `referencias-paneles-de-control.md` de la bóveda.
