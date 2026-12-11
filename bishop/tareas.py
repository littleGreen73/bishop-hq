"""Casillas con fecha (📅) de las notas: listarlas y marcarlas o desmarcarlas sin tocar nada más."""
import os
import re

from . import registro
from .md import leer, limpia, listar, rel

RE_CASILLA = re.compile(r"^(\s*[-*]\s+\[)([ xX])(\]\s+)(.*)$")
RE_DUE = re.compile("\U0001f4c5\\s*(\\d{4}-\\d{2}-\\d{2})")
RE_SELLO = re.compile("\u2705\\s*\\d{4}-\\d{2}-\\d{2}")
RE_SELLO_ESPACIO = re.compile("\\s*" + RE_SELLO.pattern)
# Prioridad con los emojis del plugin Tasks de Obsidian: 🔺 ⏫ crítica (1) · 🔼 importante (2) · 🔽 ⏬ si hay tiempo (3)
PRIORIDADES = (("\U0001f53a", 1), ("\u23eb", 1), ("\U0001f53c", 2), ("\U0001f53d", 3), ("\u23ec", 3))
RE_PRIORIDAD = re.compile("\\s*(?:%s)\ufe0f?" % "|".join(e for e, _ in PRIORIDADES))
PRIORIDAD_DEF = 2
RE_ENERGIA = re.compile(r"\[energia::\s*(baja|media|alta)\s*\]", re.I)
RE_DURACION = re.compile(r"\[duracion::\s*(\d{1,3})\s*(?:min|m)?\s*\]", re.I)
EXCLUIDAS = ("/tasks/", "/specs/", "/raw/", "/archivo/")


def prioridad(texto):
    """1, 2 o 3 según el emoji de prioridad de la casilla; 2 si no lleva."""
    return next((n for e, n in PRIORIDADES if e in (texto or "")), PRIORIDAD_DEF)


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
                en, dur = RE_ENERGIA.search(m[4]), RE_DURACION.search(m[4])
                sin_campos = RE_DURACION.sub("", RE_ENERGIA.sub("", m[4]))
                out.append({"id": "%s:%d" % (r, i),
                            "x": re.sub(r"\s#[\w\-/]+", "", limpia(RE_PRIORIDAD.sub("", RE_DUE.sub("", RE_SELLO.sub("", sin_campos))))).strip(),
                            "en": en[1].lower() if en else "", "dur": min(480, int(dur[1])) if dur and int(dur[1]) else 0,
                            "pri": prioridad(m[4]),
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
    tmp = p.with_name(".bishop-" + p.name + ".tmp")
    try:
        tmp.write_bytes((b"\xef\xbb\xbf" if bom else b"") + cuerpo)
        os.replace(str(tmp), str(p))
    finally:
        if tmp.exists():
            tmp.unlink()
    registro.apuntar(ctx, accion="casilla", archivo=ctx.relativa(p), hecha=not hecha, texto=resto[:120])
