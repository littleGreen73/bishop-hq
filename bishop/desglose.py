"""Meta → tareas: desglosa una meta de un área en 5 a 8 tareas atómicas (método MAP) que esperan tu visto bueno.

1. **Desglosar**: la meta del área (o su largo plazo, o uno de sus objetivos a 12 meses) va a la IA con el método MAP. Por defecto solo Ollama,
   en local; si lo pides, la cadena de IA (Claude, ChatGPT…), que para un plan largo razona mejor.
2. **Propuesta**: se guarda en estado.json → `desgloses` y sale en Decidir. Nada se crea todavía.
3. **Aprobar**: solo las tareas que marques (y como las dejes) se crean como tareas propias, con su fecha, duración y
   energía. El plan entero se guarda como nota en la bóveda de conocimiento (`<conocimiento>/personal/planes/`).
"""
import json
import re
from datetime import timedelta

from . import datos, enrutador

MAX_DESGLOSES, MIN_TAREAS, MAX_TAREAS, MAX_DIAS = 10, 3, 8, 365
ENERGIAS = ("baja", "media", "alta")

PROMPT = """Aplica el método MAP (árbol de problemas): descompón esta meta en acciones atómicas, cada una se puede hacer de una
sentada y empieza por un verbo. Meta del área «{area}»: {meta}
{extra}
Responde SOLO con un objeto JSON: {{"raiz": "la meta reformulada en una frase", "ramas": ["2 a 4 subobjetivos"],
"tareas": [{{"texto": "...", "minutos": 25, "energia": "baja|media|alta", "dias": 0}}]}}.
Entre 5 y 8 tareas, en el orden en que hay que hacerlas. «dias» es en cuántos días desde hoy conviene hacerla (0 a 90).
En español y sin inventar datos que no estén en la meta."""


def _lista(d):
    v = d.get("desgloses")
    return [x for x in v if isinstance(x, dict) and isinstance(x.get("id"), str) and isinstance(x.get("tareas"), list)] \
        if isinstance(v, list) else []


def ver(d):
    return [{"id": x["id"], "area": x.get("area", "personal"), "meta": x.get("meta", ""), "fecha": x.get("fecha", ""),
             "proveedor": x.get("proveedor", ""), "raiz": x.get("raiz", ""), "ramas": x.get("ramas", []),
             "tareas": x["tareas"]} for x in _lista(d)]


def _tarea(t, hoy):
    if not isinstance(t, dict):
        return None
    texto = datos._texto(t.get("texto"), datos.MAX_TEXTO)
    if not texto:
        return None
    dias = datos._entero(t.get("dias"), 0, 90, 0)
    return {"texto": texto, "minutos": datos._entero(t.get("minutos"), 5, datos.TAREA_MAX, 25),
            "energia": t.get("energia") if t.get("energia") in ENERGIAS else "media",
            "fecha": (hoy + timedelta(days=dias)).isoformat()}


def _meta_de(d, area, objetivo):
    a = next((x for x in d["areas"] if x["id"] == area), None)
    if a is None:
        raise ValueError("Área no válida.")
    if objetivo is None:
        meta = a.get("meta", "") if a.get("meta") not in ("", "Por definir") else a.get("largo", "")
        if not meta:
            raise ValueError("Esa área aún no tiene meta: escríbela antes de desglosarla.")
        return a, meta
    if isinstance(objetivo, bool) or not isinstance(objetivo, int) or not 0 <= objetivo < len(a.get("objetivos", [])):
        raise ValueError("Ese objetivo no existe.")
    o = a["objetivos"][objetivo]
    return a, "%s (ahora %s de %s %s)" % (o["texto"], o["actual"], o["meta"], o["unidad"])


def desglosar(ctx, area, objetivo=None, local=True):
    """Pide el desglose a la IA y lo deja como propuesta. Lanza si la IA no responde o no da tareas válidas."""
    if not isinstance(local, bool):
        raise ValueError("«local» tiene que ser verdadero o falso.")
    d = datos.cargar(ctx)
    if len(_lista(d)) >= MAX_DESGLOSES:
        raise ValueError("Ya hay %d desgloses esperando en Decidir: resuelve alguno antes." % MAX_DESGLOSES)
    a, meta = _meta_de(d, area, objetivo)
    extra = "Contexto del área: %s." % a["n"] if a.get("n") else ""
    prompt = PROMPT.format(area=a.get("n", area), meta=meta, extra=extra)
    r = enrutador.preguntar(ctx, prompt, "documento", "auto", solo_local=local)
    m = re.search(r"\{.*\}", r["text"], re.S)
    try:
        j = json.loads(m.group(0)) if m else None
    except ValueError:
        j = None
    hoy = ctx.hoy()
    tareas = [t for t in (_tarea(x, hoy) for x in (j.get("tareas") if isinstance(j, dict) and isinstance(j.get("tareas"), list) else []))
              if t][:MAX_TAREAS]
    if len(tareas) < MIN_TAREAS:
        raise RuntimeError("La IA no ha devuelto un desglose que se pueda usar. Prueba otra vez o con la cadena de IA.")
    ramas = [datos._texto(x, 140) for x in (j.get("ramas") if isinstance(j.get("ramas"), list) else []) if datos._texto(x, 140)][:4]

    def cambiar(dd):
        actuales = _lista(dd)
        x = {"id": datos._id_nuevo("d-", {y["id"] for y in actuales}, ctx.ahora()), "area": a["id"], "meta": meta[:200],
             "fecha": hoy.isoformat(), "proveedor": r.get("nombre", ""), "raiz": datos._texto(j.get("raiz"), 200) or meta[:200],
             "ramas": ramas, "tareas": tareas}
        dd["desgloses"] = actuales + [x]
        return dict(x)
    return datos.actualizar(ctx, cambiar)


def _buscar(actuales, did):
    x = next((y for y in actuales if y["id"] == did), None) if isinstance(did, str) else None
    if x is None:
        raise ValueError("Ese desglose ya no existe.")
    return x


def descartar(ctx, did):
    def cambiar(d):
        actuales = _lista(d)
        x = _buscar(actuales, did)
        d["desgloses"] = [y for y in actuales if y is not x]
    return datos.actualizar(ctx, cambiar)


def _slug(t):
    s = re.sub(r"[^a-z0-9]+", "-", t.lower().translate(str.maketrans("áéíóúüñ", "aeiouun"))).strip("-")
    return s[:50] or "plan"


def aprobar(ctx, did, elegidas):
    """Crea las tareas elegidas: [{texto, fecha, minutos, energia}] (las que el usuario marcó y como las dejó)."""
    if not isinstance(elegidas, list) or not elegidas or len(elegidas) > MAX_TAREAS:
        raise ValueError("Marca entre 1 y %d tareas." % MAX_TAREAS)
    x = _buscar(_lista(datos.cargar(ctx)), did)
    limpias = []
    for t in elegidas:
        if not isinstance(t, dict):
            raise ValueError("Tarea no válida.")
        texto = datos._pedir_texto(t.get("texto"), datos.MAX_TEXTO, "la tarea")
        f = datos._pedir_fecha(t.get("fecha"))
        m = datos._pedir_minutos(t.get("minutos"), 25, datos.TAREA_MAX)
        en = datos._pedir_energia(t.get("energia"))
        limpias.append({"texto": texto, "fecha": f, "minutos": m, "energia": en})
    creadas = [datos.tarea_nueva(ctx, t["texto"], x["area"], t["minutos"], t["fecha"] or None, "Desglose", energia=t["energia"] or None)
               for t in limpias]
    nota = _guardar_plan(ctx, x, limpias)
    descartar(ctx, did)
    return {"tareas": creadas, "nota": nota}


def _guardar_plan(ctx, x, limpias):
    """Nota del plan en la bóveda de conocimiento. Si no se puede escribir, las tareas ya están creadas: se devuelve ""."""
    try:
        carpeta = ctx.raiz / ctx.conf["conocimiento"] / "personal" / "planes"
        carpeta.mkdir(parents=True, exist_ok=True)
        p, n = carpeta / ("%s-%s.md" % (x["fecha"], _slug(x["raiz"]))), 1
        while p.exists():
            n += 1
            p = carpeta / ("%s-%s-%d.md" % (x["fecha"], _slug(x["raiz"]), n))
        cuerpo = ("---\nfuente: bishop-desglose\narea: %s\nfecha: %s\nia: %s\n---\n\n# %s\n\nMeta: %s\n\n## Ramas\n%s\n\n## Tareas aprobadas\n%s\n"
                  % (x["area"], x["fecha"], x["proveedor"] or "?", x["raiz"], x["meta"],
                     "\n".join("- " + r for r in x["ramas"]) or "- (sin ramas)",
                     "\n".join("- %s%s · %d min%s" % (t["texto"], " · para el %s" % t["fecha"] if t["fecha"] else "", t["minutos"],
                                                       " · energía %s" % t["energia"] if t["energia"] else "") for t in limpias)))
        datos._escribir(p, cuerpo.encode("utf-8"))       # viñetas sin casilla: las tareas ya viven en BISHOP, no se duplican
        return p.relative_to(ctx.raiz).as_posix()
    except OSError:
        return ""
