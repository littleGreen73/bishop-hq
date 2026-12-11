"""Migración de documentación vieja (la carpeta `legacy`) a las bóvedas, con informe previo de colisiones.

Un mapa JSON dice qué carpeta va a qué sitio, con rutas relativas a la raíz de las bóvedas o absolutas:

    {"pasos": [
      {"origen": "../legacy/backup-consultoria/wiki", "destino": "Knowledge-vault/wiki"},
      {"origen": "../legacy/backup-consultoria/_kit", "destino": "Knowledge-vault/_archivos"},
      {"origen": "../legacy/app-macros", "destino": "Hodie-vault/app-macros"}
    ]}

Sin `--aplicar` solo se escribe el informe (`datos/migracion-AAAAMMDD-HHMM.md`): qué es nuevo, qué es igual y qué choca.
Con `--aplicar` se copia. En una colisión gana el más reciente (decidido): si gana el de `legacy`, lo que había en la bóveda
se guarda antes en `datos/migracion-respaldo/<fecha>/`. El origen nunca se toca ni se borra. Solo se copia documentación
(Markdown, texto, PDF, imágenes, lienzos de Obsidian, CSV); nada de código, `.git` ni dependencias.
"""
import hashlib
import json
import os
import shutil
from datetime import datetime
from pathlib import Path

EXTENSIONES = {".md", ".markdown", ".txt", ".pdf", ".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp", ".heic", ".canvas",
               ".csv", ".docx", ".xlsx", ".pptx"}
IGNORAR = {".git", ".obsidian", ".trash", "node_modules", "__pycache__", ".venv", "venv", ".DS_Store", ".idea", ".vscode"}
MARGEN = 2.0          # segundos: dos copias con la misma fecha (redondeos de FAT/OneDrive/Syncthing) cuentan como iguales


def leer_mapa(ruta):
    try:
        d = json.loads(Path(ruta).read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as e:
        raise ValueError("No puedo leer el mapa %s: %s" % (ruta, e))
    pasos = d.get("pasos") if isinstance(d, dict) else None
    if not isinstance(pasos, list) or not pasos:
        raise ValueError("El mapa debe tener una lista «pasos» con {origen, destino}.")
    for p in pasos:
        if not isinstance(p, dict) or not all(isinstance(p.get(k), str) and p[k].strip() for k in ("origen", "destino")):
            raise ValueError("Cada paso necesita «origen» y «destino» (textos).")
    return pasos


def _ruta(ctx, r):
    p = Path(r.strip()).expanduser()
    return (p if p.is_absolute() else ctx.raiz / p).resolve()


def _hash(p):
    h = hashlib.sha256()
    with p.open("rb") as f:
        for bloque in iter(lambda: f.read(1 << 20), b""):
            h.update(bloque)
    return h.hexdigest()


def _ficheros(origen):
    for raiz, carpetas, ficheros in os.walk(str(origen)):
        carpetas[:] = sorted(c for c in carpetas if c not in IGNORAR and not c.startswith("."))
        for f in sorted(ficheros):
            p = Path(raiz) / f
            if f in IGNORAR or f.startswith(".") or p.suffix.lower() not in EXTENSIONES or p.is_symlink():
                continue
            yield p


def planificar(ctx, pasos):
    """Lista de {paso, origen, destino, rel, estado, gana, motivo}. Estados: nuevo, igual, choca, error."""
    out = []
    bovedas = [(ctx.raiz / b).resolve() for b in list(ctx.conf.get("bovedas", [])) + [ctx.conf.get("conocimiento", "")] if b]
    destinos = {}
    for i, paso in enumerate(pasos, 1):
        o, d = _ruta(ctx, paso["origen"]), _ruta(ctx, paso["destino"])
        if not o.is_dir():
            out.append({"paso": i, "origen": str(o), "destino": str(d), "rel": "", "estado": "error", "gana": "",
                        "motivo": "no existe la carpeta de origen"})
            continue
        if not any(d == b or b in d.parents for b in bovedas):
            out.append({"paso": i, "origen": str(o), "destino": str(d), "rel": "", "estado": "error", "gana": "",
                        "motivo": "el destino no está dentro de una bóveda de la configuración"})
            continue
        if d == o or o in d.parents or d in o.parents:
            out.append({"paso": i, "origen": str(o), "destino": str(d), "rel": "", "estado": "error", "gana": "",
                        "motivo": "origen y destino se solapan"})
            continue
        for f in _ficheros(o):
            rel = f.relative_to(o).as_posix()
            t = d / rel
            fila = {"paso": i, "origen": str(f), "destino": str(t), "rel": rel, "gana": "", "motivo": ""}
            previo = destinos.get(str(t).lower())       # dos pasos al mismo fichero: el segundo se compara con el primero
            if previo is not None:
                fila.update(estado="error", motivo="otro paso (%d) ya escribe aquí" % previo)
            elif not t.exists():
                fila.update(estado="nuevo", gana="legacy")
            elif not t.is_file():
                fila.update(estado="error", motivo="en el destino hay una carpeta con ese nombre")
            elif t.stat().st_size == f.stat().st_size and _hash(t) == _hash(f):
                fila.update(estado="igual")
            else:
                mo, md = f.stat().st_mtime, t.stat().st_mtime
                gana = "legacy" if mo > md + MARGEN else "boveda"
                fila.update(estado="choca", gana=gana, motivo="legacy %s · bóveda %s" % (
                    datetime.fromtimestamp(mo).strftime("%Y-%m-%d %H:%M"), datetime.fromtimestamp(md).strftime("%Y-%m-%d %H:%M")))
            destinos.setdefault(str(t).lower(), i)
            out.append(fila)
    return out


def informe(ctx, plan, aplicado=False):
    cuenta = {k: sum(1 for x in plan if x["estado"] == k) for k in ("nuevo", "igual", "choca", "error")}
    ganan = sum(1 for x in plan if x["estado"] == "choca" and x["gana"] == "legacy")
    lineas = ["# Migración desde legacy · %s" % ctx.ahora().strftime("%Y-%m-%d %H:%M"), "",
              "%s. Nuevos: %d · iguales: %d · colisiones: %d (gana legacy en %d, la bóveda en %d) · errores: %d." % (
                  "Aplicada" if aplicado else "Solo informe (no se ha copiado nada; repite con --aplicar)",
                  cuenta["nuevo"], cuenta["igual"], cuenta["choca"], ganan, cuenta["choca"] - ganan, cuenta["error"]), "",
              "En una colisión gana el más reciente. Si gana legacy, lo que había en la bóveda se guarda en "
              "`datos/migracion-respaldo/`. El origen no se toca.", ""]
    for titulo, estado in (("Colisiones", "choca"), ("Errores", "error"), ("Nuevos", "nuevo")):
        filas = [x for x in plan if x["estado"] == estado]
        if not filas:
            continue
        lineas += ["## %s (%d)" % (titulo, len(filas)), ""]
        for x in filas[:2000]:
            if estado == "choca":
                lineas.append("- `%s` → gana **%s** (%s)" % (x["destino"], "legacy" if x["gana"] == "legacy" else "la bóveda", x["motivo"]))
            elif estado == "error":
                lineas.append("- paso %d · `%s`: %s" % (x["paso"], x["destino"] if x["rel"] else x["origen"], x["motivo"]))
            else:
                lineas.append("- `%s`" % x["destino"])
        if len(filas) > 2000:
            lineas.append("- … y %d más" % (len(filas) - 2000))
        lineas.append("")
    return "\n".join(lineas), cuenta


def aplicar(ctx, plan):
    """Copia lo nuevo y las colisiones que gana legacy (con respaldo). Devuelve cuántos ficheros se copiaron."""
    sello = ctx.ahora().strftime("%Y%m%d-%H%M%S")
    respaldo = ctx.datos / "migracion-respaldo" / sello
    n = 0
    for x in plan:
        if not (x["estado"] == "nuevo" or (x["estado"] == "choca" and x["gana"] == "legacy")):
            continue
        o, d = Path(x["origen"]), Path(x["destino"])
        if x["estado"] == "choca":
            try:
                rel = d.relative_to(ctx.raiz.resolve())
            except ValueError:
                rel = Path(d.name)
            (respaldo / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(str(d), str(respaldo / rel))
        d.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(str(o), str(d))       # conserva la fecha: así la próxima pasada lo ve igual
        n += 1
    return n


def migrar(ctx, mapa, aplicar_cambios=False):
    """Planifica, aplica si se pide y escribe el informe. Devuelve {informe (ruta), cuenta, copiados}."""
    plan = planificar(ctx, leer_mapa(mapa))
    copiados = aplicar(ctx, plan) if aplicar_cambios else 0
    texto, cuenta = informe(ctx, plan, aplicar_cambios)
    ctx.datos.mkdir(parents=True, exist_ok=True)
    ruta = ctx.datos / ("migracion-%s.md" % ctx.ahora().strftime("%Y%m%d-%H%M%S"))
    ruta.write_text(texto + "\n", encoding="utf-8")
    return {"informe": str(ruta), "cuenta": cuenta, "copiados": copiados}
