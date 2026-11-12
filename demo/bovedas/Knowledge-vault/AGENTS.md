# AGENTS.md · Bóveda de conocimiento (ejemplo)

Bóveda ficticia de demostración. Las fuentes en bruto viven en `raw/` y no se editan; el conocimiento compilado vive en `wiki/`.

## Operación «Compilar»

1. Lee las fuentes de `raw/` que ninguna nota del wiki cita en `fuentes:`.
2. Crea o actualiza una nota del wiki por concepto, con `fecha`, `estado` y `fuentes`.
3. Actualiza `index.md` y añade una línea a `log.md` con el formato `AAAA-MM-DD · fuentes procesadas · notas creadas · notas actualizadas`.
4. Lo que no merezca nota se apunta en `revisar/` con el motivo.
