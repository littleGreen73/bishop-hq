"""Bóveda de conocimiento: lectura de raw/ y wiki/, notas, descartes y búsqueda."""
import os
import re

from . import registro
from .md import fecha_de, frontmatter, leer, listar, mdate, rel, titulo

MAX_NOTA = 400000
MAX_RAW = 12000
RE_LOG = re.compile(r"^(\d{4}-\d{2}-\d{2})\s*·\s*(.+)$")
RE_BIBLIA = re.compile(r"^###\s+([A-Z]{2,4}-\d+)\s*·\s*(.+?)\n+```[^\n]*\n(.*?)```", re.M | re.S)


def boveda(ctx, b):
    """Resumen de la bóveda de conocimiento b: capturas por compilar, notas del wiki, log y biblia de prompts."""
    raw = listar(b / "raw", "*.md", True) if (b / "raw").exists() else []
    wiki = listar(b / "wiki", "*.md", True) if (b / "wiki").exists() else []
    compiladas, grupos, notas_wiki = set(), {}, []
    for p in wiki:
        props, cuerpo = frontmatter(leer(p))
        fuentes = props.get("fuentes")
        for f in fuentes if isinstance(fuentes, list) else []:
            compiladas.add(f.strip().replace("\\", "/"))
        g = p.parent.name.capitalize()
        f = str(props.get("fecha") or mdate(p) or "")
        notas_wiki.append({"t": titulo(cuerpo, p.stem), "g": g, "fecha": f, "archivo": rel(ctx.raiz, p)})
        grupos.setdefault(g, []).append([titulo(cuerpo, p.stem), props.get("estado", "wiki"), f[:10], 1, rel(ctx.raiz, p)])
    descartadas = {r.get("archivo") for r in registro.leer(ctx) if r.get("accion") == "raw_descartado"}
    pendientes = []
    for p in raw:
        r = str(p.relative_to(b)).replace("\\", "/")
        if "/chats/" in r:
            continue
        props, cuerpo = frontmatter(leer(p))
        if r not in compiladas and rel(ctx.raiz, p) not in descartadas:
            pendientes.append({"t": titulo(cuerpo, p.stem), "origen": r.split("/")[1],
                               "fecha": str(props.get("fecha") or fecha_de(p.name) or mdate(p) or ""), "archivo": rel(ctx.raiz, p)})
    pendientes.sort(key=lambda x: x["fecha"], reverse=True)
    log = []
    for l in leer(b / "log.md").splitlines():
        m = RE_LOG.match(l.strip())
        if m:
            log.append({"fecha": m[1], "t": m[2][:180]})
    log.sort(key=lambda x: x["fecha"], reverse=True)
    biblia = []
    candidatos = listar(b / "raw", "*biblia-de-prompts*.md", True) if (b / "raw").exists() else []
    if candidatos:
        for m in RE_BIBLIA.finditer(leer(candidatos[-1])):
            biblia.append([m[1], m[2].strip(), m[3].strip()])
    return {"raw": len(raw), "wiki": len(wiki), "pendientes": pendientes, "grupos": grupos, "log": log,
            "biblia": biblia, "notas_wiki": notas_wiki, "nombre": b.name}


def _base(ctx):
    return (ctx.raiz / ctx.conf["conocimiento"]).resolve()


def ruta_raw(ctx, archivo):
    """Comprueba que la ruta es un .md de raw/ de la bóveda de conocimiento."""
    kb = _base(ctx)
    p = ctx.ruta_segura(archivo)
    if (kb / "raw") not in p.parents or p.suffix.lower() != ".md":
        raise ValueError("solo se aceptan ficheros .md de raw/ de la bóveda de conocimiento")
    return p


def ver_raw(ctx, archivo):
    p = ruta_raw(ctx, archivo)
    txt = leer(p)
    return {"archivo": archivo, "texto": txt[:MAX_RAW], "cortado": len(txt) > MAX_RAW, "bytes": len(txt.encode("utf-8"))}


def ruta_nota(ctx, archivo, escribir=False):
    """Una nota .md de wiki/ (leer y escribir) o de raw/ (solo leer) de la bóveda de conocimiento."""
    kb = _base(ctx)
    p = ctx.ruta_segura(archivo)
    carpetas = [kb / "wiki"] if escribir else [kb / "wiki", kb / "raw"]
    if p.suffix.lower() != ".md" or not any(f in p.parents for f in carpetas):
        raise ValueError("solo se pueden guardar notas de wiki/ (raw/ no se edita)" if escribir
                         else "solo se pueden abrir notas .md de wiki/ y raw/ de la bóveda de conocimiento")
    if not p.is_file():
        raise ValueError("esa nota ya no existe")
    return p


def ver_nota(ctx, archivo):
    p = ruta_nota(ctx, archivo)
    txt = p.read_bytes().decode("utf-8-sig", errors="replace")
    cortado = len(txt) > MAX_NOTA
    return {"archivo": archivo, "texto": txt.replace("\r\n", "\n")[:MAX_NOTA], "cortado": cortado,
            "mtime": str(p.stat().st_mtime_ns), "editable": (_base(ctx) / "wiki") in p.parents and not cortado}


def guardar_nota(ctx, archivo, texto, mtime):
    if ctx.trabajo.get("estado") == "corriendo":
        raise ValueError("Hay una compilación en marcha: espera a que termine para guardar.")
    if not isinstance(texto, str) or len(texto) > 2000000:
        raise ValueError("texto no válido")
    p = ruta_nota(ctx, archivo, escribir=True)
    if str(p.stat().st_mtime_ns) != str(mtime):
        raise ValueError("La nota ha cambiado en el disco desde que la abriste. Ciérrala sin guardar y vuelve a abrirla.")
    antes = p.read_bytes()
    data = texto.replace("\r\n", "\n")
    if b"\r\n" in antes:
        data = data.replace("\n", "\r\n")
    cuerpo = data.encode("utf-8")
    if antes.startswith(b"\xef\xbb\xbf"):
        cuerpo = b"\xef\xbb\xbf" + cuerpo
    tmp = p.with_name(".mother-hq-" + p.name + ".tmp")
    try:
        tmp.write_bytes(cuerpo)
        os.replace(str(tmp), str(p))
    finally:
        if tmp.exists():
            tmp.unlink()
    registro.apuntar(ctx, accion="nota_editada", archivo=ctx.relativa(p))
    return str(p.stat().st_mtime_ns)


def descartar_raw(ctx, archivo, deshacer=False):
    """Marca una captura de raw/ como descartada del wiki, o quita la marca."""
    p = ruta_raw(ctx, archivo)
    clave = ctx.relativa(p)
    if deshacer:
        registro.quitar_marcas(ctx, clave)
    else:
        registro.apuntar(ctx, accion="raw_descartado", archivo=clave)


def buscar_conocimiento(ctx, consulta, limite=10):
    q = str(consulta or "").strip().lower()
    if len(q) < 2:
        raise ValueError("la consulta necesita al menos 2 caracteres")
    kb = ctx.raiz / ctx.conf["conocimiento"]
    limite = max(1, min(int(limite or 10), 30))
    res = []
    for carpeta in ("wiki", "raw"):                         # primero lo compilado
        if not (kb / carpeta).is_dir():
            continue
        for p in listar(kb / carpeta, "*.md", True):
            txt = leer(p)
            i = txt.lower().find(q)
            if i >= 0:
                res.append({"archivo": rel(ctx.raiz, p), "titulo": titulo(txt, p.stem), "origen": carpeta,
                            "extracto": " ".join(txt[max(0, i - 80):i + 160].split())})
                if len(res) >= limite:
                    return res
    return res
