"""Casillas con fecha (📅) de las notas: listarlas y marcarlas o desmarcarlas sin tocar nada más."""
import os
import re

from . import registro
from .md import leer, limpia, listar, rel

RE_CASILLA = re.compile(r"^(\s*[-*]\s+\[)([ xX])(\]\s+)(.*)$")
RE_DUE = re.compile("\U0001f4c5\\s*(\\d{4}-\\d{2}-\\d{2})")
RE_SELLO = re.compile("\u2705\\s*\\d{4}-\\d{2}-\\d{2}")
RE_SELLO_ESPACIO = re.compile("\\s*" + RE_SELLO.pattern)
EXCLUIDAS = ("/tasks/", "/specs/", "/raw/", "/archivo/")


def casillas(ctx, bovedas):
    out = []
    for b in bovedas:
        for p in listar(b, "*.md", True):
            r = rel(ctx.raiz, p)
            if any(x in r for x in EXCLUIDAS):
                continue
            for i, l in enumerate(leer(p).split("\n")):
                m = RE_CASILLA.match(l)
                d = RE_DUE.search(m[4]) if m else None
                if not d:
                    continue
                out.append({"id": "%s:%d" % (r, i), "x": re.sub(r"\s#[\w\-/]+", "", limpia(RE_DUE.sub("", RE_SELLO.sub("", m[4])))).strip(),
                            "due": d[1], "hecha": m[2].lower() == "x", "archivo": r, "linea": i,
                            "texto": l, "voz": "#voz" in m[4], "p": p.stem, "nota": False})
    return out


def alternar(ctx, archivo, linea, texto):
    """Marca (con ✅ y la fecha de hoy) o desmarca la casilla de esa línea. Cambia solo esa línea:
    conserva los saltos de línea de cada renglón y la marca BOM, y escribe de forma atómica."""
    p = ctx.ruta_segura(archivo)
    if p.suffix.lower() != ".md" or not p.is_file():
        raise ValueError("ruta no permitida")
    if isinstance(linea, bool) or not isinstance(linea, int) or not isinstance(texto, str):
        raise ValueError("línea o texto no válidos")
    crudo = p.read_bytes()
    bom = crudo.startswith(b"\xef\xbb\xbf")
    try:
        txt = (crudo[3:] if bom else crudo).decode("utf-8")
    except UnicodeDecodeError:
        raise ValueError("la nota no está en UTF-8; no la toco")
    lineas = txt.split("\n")
    if not 0 <= linea < len(lineas) or lineas[linea].rstrip("\r") != texto.rstrip("\r"):
        raise ValueError("la nota ha cambiado; recarga el panel")
    m = RE_CASILLA.match(lineas[linea].rstrip("\r"))
    if not m:
        raise ValueError("esa línea ya no es una casilla")
    hecha = m[2].lower() == "x"
    resto = RE_SELLO_ESPACIO.sub("", m[4])
    nueva = m[1] + (" " if hecha else "x") + m[3] + resto + ("" if hecha else " \u2705 " + ctx.hoy().isoformat())
    lineas[linea] = nueva + ("\r" if lineas[linea].endswith("\r") else "")
    cuerpo = "\n".join(lineas).encode("utf-8")
    tmp = p.with_name(".mother-hq-" + p.name + ".tmp")
    try:
        tmp.write_bytes((b"\xef\xbb\xbf" if bom else b"") + cuerpo)
        os.replace(str(tmp), str(p))
    finally:
        if tmp.exists():
            tmp.unlink()
    registro.apuntar(ctx, accion="casilla", archivo=ctx.relativa(p), hecha=not hecha, texto=resto[:120])
