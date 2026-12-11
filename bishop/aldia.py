"""«Poner al día»: revisa todas las bóvedas de proyecto y propone, por Decidir, cómo actualizar su 00_STATUS_CLIENTE.md.

Por cada bóveda de `bovedas`:

1. **Contexto**: prepara CONTEXTO.md y los ficheros que apuntan a él (lo que escribió otro no se toca).
2. **Novedades**: las notas que cambiaron después del STATUS (salvo revisar/, _para_conocimiento/, archivo/ y los ficheros de
   contexto) y las casillas marcadas como hechas en ellas.
3. **Propuesta**: con Ollama, en local, un resumen corto (estado, hecho, siguiente, bloqueos); sin Ollama, la lista tal cual.
   Se escribe en `<bóveda>/revisar/AAAA-MM-DD-poner-al-dia.md` con `bishop: status`.

El STATUS nunca se escribe aquí. Solo al aprobar la propuesta en Decidir (`aplicar`): el bloque sustituye el apartado
«## Puesta al día» (o se añade al final) y se cambia la «Última actualización». Antes se guarda una copia del STATUS.
"""
import json
import re
from datetime import datetime

from . import bovedas, datos, ia, registro
from .md import frontmatter, leer, titulo

STATUS = "00_STATUS_CLIENTE.md"
MARCA = "status"
APARTADO = "## Puesta al día"
PROPUESTA = "## Propuesta para el STATUS"
SALTAR_CARPETAS = {"revisar", "_para_conocimiento", "archivo", "_archivos", "chats_raw"}
SALTAR_FICHEROS = {STATUS, bovedas.CONTEXTO} | set(bovedas.ENLACES)
MAX_NOTAS = 30
MAX_TEXTO = 12000
RE_HECHA = re.compile(r"^\s*[-*]\s+\[[xX]\]\s+(.+)$", re.M)
RE_ACTUALIZADO = re.compile(r"^(\*\*Última actualización:\*\*\s*).*$", re.M)


def _proyectos(ctx):
    kb = ctx.conf.get("conocimiento")
    return [b for b in ctx.conf.get("bovedas", []) if isinstance(b, str) and b and b != kb]


def _pendiente(ctx, b, decididos):
    """Ruta relativa de una propuesta de «Poner al día» que aún espera en Decidir, o None."""
    for p in sorted((b / "revisar").glob("*-poner-al-dia*.md")):
        rid = p.relative_to(ctx.raiz).as_posix()
        if rid not in decididos and frontmatter(leer(p))[0].get("bishop") == MARCA:
            return rid
    return None


def novedades(ctx, b):
    """Notas cambiadas después del STATUS: [{ruta, titulo, texto, hechas}] (las más recientes primero)."""
    st = b / STATUS
    desde = st.stat().st_mtime if st.is_file() else 0
    out = []
    for p in b.rglob("*.md"):
        partes = p.relative_to(b).parts
        if (any(x.startswith(".") for x in partes) or partes[0] in SALTAR_CARPETAS or p.name in SALTAR_FICHEROS
                or p.is_symlink()):
            continue
        try:
            m = p.stat().st_mtime
        except OSError:
            continue
        if m <= desde:
            continue
        cuerpo = frontmatter(leer(p))[1]
        out.append({"ruta": p.relative_to(b).as_posix(), "titulo": titulo(cuerpo, p.stem), "m": m,
                    "texto": " ".join(cuerpo.split())[:600],
                    "hechas": [" ".join(h.split())[:200] for h in RE_HECHA.findall(cuerpo)][:10]})
    out.sort(key=lambda n: (-n["m"], n["ruta"]))
    return out[:MAX_NOTAS]


def _lista(v):
    if not isinstance(v, list):
        return []
    return [" ".join(str(x).split())[:240] for x in v if isinstance(x, (str, int, float)) and str(x).strip()][:8]


def _vinetas(xs):
    return "\n".join("- " + x for x in xs) if xs else "- (nada)"


def resumir(ctx, nombre, notas):
    """{estado, hecho, siguiente, bloqueos, destilado}. Solo Ollama: el contenido de las bóvedas no sale del equipo."""
    hechas = [h for n in notas for h in n["hechas"]]
    minimo = {"estado": "", "hecho": hechas[:8], "siguiente": [], "bloqueos": [], "destilado": False}
    material = "\n\n".join("### %s (%s)\n%s" % (n["titulo"], n["ruta"], n["texto"]) for n in notas)[:MAX_TEXTO]
    prompt = ("Estas son las notas que han cambiado en el proyecto %s desde la última actualización de su STATUS. Responde SOLO con "
              "un objeto JSON con las claves: estado (2 o 3 frases en español sobre cómo va), hecho, siguiente y bloqueos (listas de "
              "frases cortas; vacías si no hay). No inventes nada que no esté en las notas.\n\n%s" % (nombre, material))
    mensajes = [{"role": "user", "content": prompt}]
    contexto = bovedas.texto_contexto(ctx, nombre)
    if contexto:
        mensajes.insert(0, {"role": "system", "content": contexto})
    try:
        r = ia.preguntar_ollama(ctx, mensajes)
        m = re.search(r"\{.*\}", r, re.S)
        d = json.loads(m.group(0)) if m else None
    except (ia.MotorApagado, RuntimeError, ValueError, OSError):
        d = None
    if not isinstance(d, dict) or not isinstance(d.get("estado"), str) or not d["estado"].strip():
        return minimo
    return {"estado": " ".join(d["estado"].split())[:800], "hecho": _lista(d.get("hecho")),
            "siguiente": _lista(d.get("siguiente")), "bloqueos": _lista(d.get("bloqueos")), "destilado": True}


def _bloque(hoy, r, notas):
    estado = r["estado"] or "Sin resumen (Ollama no estaba disponible): revisa las notas de abajo."
    return ("**Fecha:** %s\n\n%s\n\n### Hecho\n%s\n\n### Siguiente\n%s\n\n### Bloqueos\n%s\n"
            % (hoy, estado, _vinetas(r["hecho"]), _vinetas(r["siguiente"]), _vinetas(r["bloqueos"])))


def proponer(ctx, nombre, decididos=()):
    """Escribe la propuesta de una bóveda. Devuelve {id, estado: propuesta|al_dia|pendiente|sin_status, ...}."""
    b = bovedas.ruta(ctx, nombre)
    if not (b / STATUS).is_file():
        return {"id": nombre, "estado": "sin_status"}
    previa = _pendiente(ctx, b, set(decididos))
    if previa:
        return {"id": nombre, "estado": "pendiente", "propuesta": previa}
    notas = novedades(ctx, b)
    if not notas:
        return {"id": nombre, "estado": "al_dia"}
    hoy = ctx.hoy().isoformat()
    r = resumir(ctx, nombre, notas)
    carpeta = b / "revisar"
    carpeta.mkdir(parents=True, exist_ok=True)
    p, n = carpeta / ("%s-poner-al-dia.md" % hoy), 1
    while p.exists():
        n += 1
        p = carpeta / ("%s-poner-al-dia-%d.md" % (hoy, n))
    cuerpo = ("---\nbishop: %s\nboveda: %s\nfecha: %s\ndestilado: %s\n---\n\n# Poner al día: %s\n\n"
              "Si lo apruebas, el bloque de abajo sustituye el apartado «Puesta al día» de %s (o se añade al final) y cambia la "
              "fecha de última actualización. Puedes editarlo antes de aprobar.\n\n%s\n\n%s\n## De dónde sale\n%s\n"
              % (MARCA, nombre, hoy, "sí" if r["destilado"] else "no", nombre, STATUS, PROPUESTA, _bloque(hoy, r, notas),
                 _vinetas(["[[%s]]" % n["ruta"][:-3] for n in notas])))
    datos._escribir(p, cuerpo.encode("utf-8"))
    return {"id": nombre, "estado": "propuesta", "propuesta": p.relative_to(ctx.raiz).as_posix(), "notas": len(notas),
            "destilado": r["destilado"]}


def poner_al_dia(ctx, decididos=()):
    """Todas las bóvedas de proyecto: contexto preparado y propuesta de STATUS. Un fallo en una no para las demás."""
    out = []
    for nombre in _proyectos(ctx):
        fila = {"id": nombre}
        try:
            prep = bovedas.preparar(ctx, nombre)
            fila["contexto"] = "listo" if prep["listo"] else "revisar"
            fila.update(proponer(ctx, nombre, decididos))
        except (ValueError, OSError) as e:
            fila.update(estado="error", error=str(e)[:200])
        out.append(fila)
    return {"bovedas": out, "propuestas": sum(1 for f in out if f.get("estado") == "propuesta")}


# ------------------------------------------------------------------ al aprobar en Decidir

def es_propuesta(p):
    return frontmatter(leer(p))[0].get("bishop") == MARCA


def _extraer(texto):
    """El bloque bajo «## Propuesta para el STATUS» (hasta el siguiente ## o el final)."""
    i = texto.find(PROPUESTA)
    if i < 0:
        raise ValueError("La propuesta no tiene el apartado «Propuesta para el STATUS».")
    resto = texto[i + len(PROPUESTA):]
    m = re.search(r"^##\s", resto, re.M)
    bloque = (resto[:m.start()] if m else resto).strip()
    if not bloque:
        raise ValueError("La propuesta está vacía.")
    return bloque


def aplicar(ctx, p, partes):
    """Lleva la propuesta aprobada al STATUS de su bóveda. Devuelve (texto para el registro, función que lo deshace)."""
    b = ctx.raiz / partes[0]
    st = b / STATUS
    if not st.is_file():
        raise ValueError("La bóveda ya no tiene %s." % STATUS)
    bloque = _extraer(leer(p))
    crudo = st.read_bytes()
    texto = crudo.decode("utf-8-sig", "replace").replace("\r\n", "\n")
    hoy = ctx.hoy().isoformat()
    nuevo_apartado = "%s\n\n%s\n" % (APARTADO, bloque)
    m = re.search(r"^%s\s*$" % re.escape(APARTADO), texto, re.M)
    if m:
        fin = re.search(r"^##\s", texto[m.end():], re.M)
        texto = texto[:m.start()] + nuevo_apartado + ("\n" + texto[m.end() + fin.start():] if fin else "")
    else:
        texto = texto.rstrip("\n") + "\n\n" + nuevo_apartado
    texto = RE_ACTUALIZADO.sub(lambda x: x.group(1) + hoy, texto, count=1)
    if b"\r\n" in crudo:
        texto = texto.replace("\n", "\r\n")
    datos_nuevos = (b"\xef\xbb\xbf" if crudo.startswith(b"\xef\xbb\xbf") else b"") + texto.encode("utf-8")
    copia = b / (".%s.%s.bak" % (STATUS, datetime.now().strftime("%Y%m%d%H%M%S")))
    datos._escribir(copia, crudo)
    datos._escribir(st, datos_nuevos)

    def deshacer():
        datos._escribir(st, crudo)
        copia.unlink()
    return "STATUS actualizado · copia en %s" % ctx.relativa(copia), deshacer


def decididos(ctx):
    return {r.get("id") for r in registro.leer(ctx) if r.get("accion") == "decision"}
