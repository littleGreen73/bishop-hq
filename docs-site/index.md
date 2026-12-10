---
title: Bishop HQ
description: Centro de mando personal en local. Bóvedas de Markdown, correo, calendario, tareas, foco e IA en un solo panel.
---
<div class="hero">
  <img src="assets/brujula-oscuro.svg" alt="Brújula">
  <div>
    <span class="pill">Beta local · v0.1.0 · Mac y Windows</span>
    <h1>Bishop HQ</h1>
    <p class="lead">Tu centro de mando personal, en local. Lee tus bóvedas de Markdown, tu correo y tu calendario, guarda aparte lo suyo y te lo enseña todo en un solo panel.</p>
    <div class="flow" aria-label="De dónde salen los datos">
      <span>Bóvedas</span><i>+</i><span>Correo</span><i>+</i><span>Calendario</span><i>→</i><span>Panel</span><i>→</i><span>Decidir</span>
    </div>
  </div>
</div>

<div class="cards">
  <a class="card" href="README.html"><b>README</b><small>Probarlo en un minuto, qué hay dentro, opciones, configuración, Telegram, pruebas y estructura del código.</small></a>
  <a class="card" href="GUIA-PILOTO.html"><b>Guía piloto</b><small>El día a día: arrancar, qué lee y qué escribe, Gmail, Calendar, Ollama y Claude, Syncthing, Telegram y arranque en el Mac Mini.</small></a>
  <a class="card" href="docs/ESQUEMA.html"><b>Esquema técnico</b><small>Todas las claves de configuración, los ficheros de datos, la API HTTP y las herramientas MCP.</small></a>
  <a class="card" href="TRASPASO.html"><b>Traspaso</b><small>Qué es, estado del MVP, decisiones de diseño que no se tocan, pantallas, arquitectura y siguientes pasos.</small></a>
  <a class="card" href="docs/MIGRACION.html"><b>Migración</b><small>Qué cambió de nombre y cómo pasar de la versión anterior en el PC y en el Mac Mini.</small></a>
  <a class="card" href="panel/"><b>Panel de demostración</b><small>El panel abierto sin servidor, con datos de ejemplo. El real se arranca en local con <code>python -m mother_hq</code>.</small></a>
</div>

## Empezar

Solo necesita **Python 3.9 o posterior**, sin nada que instalar. Para verlo con datos de ejemplo, sin tocar nada tuyo:

```
python -m mother_hq --demo
```

Abre `http://127.0.0.1:8770`. Para usarlo con tus bóvedas, crea `mother_hq.local.json` con la carpeta que las contiene y arráncalo con `python -m mother_hq`, `Abrir Mother HQ.bat` (Windows) o `abrir-mother-hq.command` (Mac):

```json
{ "raiz": "C:/ruta/a/tus/bovedas" }
```

Si algo no aparece, `python -m mother_hq --diagnostico` dice qué bóvedas encuentra y qué fuentes están activas. Los pasos completos están en la [guía piloto](GUIA-PILOTO.html).

## Qué tiene

- **El panel**: una sola página, oscura, con dock agrupado (Hoy, Trabajo, Información, IA, Sistema y Ajustes) y el hub de **Foco** con Pomodoro, Notas y Mapa.
- **Tus datos reales**: proyectos, tareas, calendario, correo, conocimiento y la cola de **Decidir**, leídos de tus bóvedas.
- **Lo propio de la app**: hábitos, tareas sueltas, apuntes y sesiones de foco, en `datos/estado.json`.
- **Telegram** (opcional): `/status`, `/ahora` y `/foco` desde el móvil.
- **MCP para Claude Code**: consulta tareas, proyectos, Decidir, calendario, correo y conocimiento, en solo lectura.

## Reglas de la casa

- Todo en local: el servidor solo escucha en `127.0.0.1` y comprueba `Host` y `Origin`.
- En tus bóvedas solo escribe lo que tú pides, y todo queda apuntado en `decisiones.jsonl`.
- Nada sale sin visto bueno: correos, PR, requisitos y gastos pasan por Decidir. Una IA no aprueba sus propias acciones.
- El correo se lee en solo lectura y no se marca nada como leído.

## Estado

Beta local y monousuario. El MVP está hecho: servidor en Python sin dependencias, panel conectado a las bóvedas, Telegram opcional y MCP de solo lectura. Lo que queda, en el [traspaso](TRASPASO.html).
