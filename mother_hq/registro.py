"""Registro de decisiones y acciones: un JSON por línea en la carpeta de datos."""
import json
import os
from datetime import datetime

MARCAS = ("raw_descartado", "raw_recuperado")


def leer(ctx):
    """Entradas válidas del registro; salta las líneas rotas o que no sean objetos."""
    ruta = ctx.ruta_registro
    if not ruta.exists():
        return []
    out = []
    for l in ruta.read_text(encoding="utf-8-sig", errors="replace").split("\n"):
        try:
            d = json.loads(l)
        except ValueError:
            continue
        if isinstance(d, dict):
            out.append(d)
    return out


def apuntar(ctx, **d):
    d["cuando"] = datetime.now().isoformat(timespec="seconds")
    linea = (json.dumps(d, ensure_ascii=False) + "\n").encode("utf-8")
    with ctx.candado_registro:
        ctx.datos.mkdir(parents=True, exist_ok=True)
        with ctx.ruta_registro.open("ab") as f:
            f.write(linea)


def quitar_marcas(ctx, archivo):
    """Borra del registro las marcas de descartado/recuperado de ese fichero; lo demás queda intacto."""
    ruta = ctx.ruta_registro
    with ctx.candado_registro:
        if not ruta.exists():
            return 0
        lineas, quitadas = [], 0
        for l in ruta.read_text(encoding="utf-8-sig", errors="replace").split("\n"):
            if not l.strip():
                continue
            try:
                d = json.loads(l)
            except ValueError:
                d = None
            if isinstance(d, dict) and d.get("accion") in MARCAS and d.get("archivo") == archivo:
                quitadas += 1
                continue
            lineas.append(l)
        tmp = ruta.with_name(".mother-hq-" + ruta.name + ".tmp")
        tmp.write_bytes(("\n".join(lineas) + ("\n" if lineas else "")).encode("utf-8"))
        os.replace(str(tmp), str(ruta))
    return quitadas
