"""Cápsula del tiempo: una carta para ti mismo que se sella y no se vuelve a ver hasta la fecha de apertura.

La carta vive como nota en la bóveda de conocimiento (`personal/capsula-AAAA.md`, con `abrir:` en el frontmatter) para que
sea tuya y se pueda leer en Obsidian; `estado.json` guarda en `capsula` dónde está, cuándo se abre, una copia de la carta
por si la nota desaparece y las metas de las seis áreas tal como estaban al escribirla. Mientras está sellada, el panel
solo sabe cuántos días faltan: la carta no sale por la API hasta el día de apertura. El bot de Telegram avisa ese día.
"""
import re
from datetime import date, timedelta

from . import datos
from .md import frontmatter, leer

CARPETA = "personal"
MAX_CARTA = 20000
MAX_AÑOS = 10
RE_FECHA = re.compile(r"^\d{4}-\d{2}-\d{2}$")
SECCION_OBJETIVOS = "## Objetivos de entonces"


def abrir_por_defecto(hoy):
    """El 31 de diciembre del año que viene si ya es diciembre; si no, el de este año."""
    return date(hoy.year + 1 if hoy.month == 12 else hoy.year, 12, 31)


def _fecha(v):
    if not isinstance(v, str) or not RE_FECHA.match(v):
        return None
    try:
        return date.fromisoformat(v)
    except ValueError:
        return None


def _guardada(d):
    """La cápsula de estado.json si está bien formada (lectura tolerante), o None."""
    c = d.get("capsula")
    if not isinstance(c, dict) or not isinstance(c.get("nota"), str) or not c["nota"]:
        return None
    abrir, escrita = _fecha(c.get("abrir")), _fecha(c.get("escrita"))
    if abrir is None or escrita is None:
        return None
    return {"nota": c["nota"], "abrir": abrir, "escrita": escrita, "carta": c.get("carta") if isinstance(c.get("carta"), str) else "",
            "objetivos": [o for o in c.get("objetivos", []) if isinstance(o, dict)] if isinstance(c.get("objetivos"), list) else [],
            "avisada": c.get("avisada") is True}


def _boveda(ctx):
    b = ctx.raiz / ctx.conf["conocimiento"]
    return b if b.is_dir() else None


def _carta_de_la_nota(ctx, c):
    """El texto de la nota (puede haberse editado en Obsidian), sin frontmatter ni la sección de objetivos que se generó."""
    b = _boveda(ctx)
    p = b / c["nota"] if b else None
    texto = leer(p) if p and p.is_file() else ""
    if not texto.strip():
        return c["carta"]
    _, cuerpo = frontmatter(texto)
    cuerpo = cuerpo.split("\n" + SECCION_OBJETIVOS, 1)[0]
    cuerpo = re.sub(r"^\s*# .*\n", "", cuerpo, count=1)
    return cuerpo.strip() or c["carta"]


def ver(ctx, d):
    """Lo que pinta el panel. Sellada: solo fechas. Abierta: la carta y las metas de entonces."""
    hoy = ctx.hoy()
    c = _guardada(d)
    if c is None:
        abrir = abrir_por_defecto(hoy)
        return {"estado": "sin_escribir", "abrir": abrir.isoformat(), "escrita": "", "faltan": (abrir - hoy).days,
                "nota": "", "puede": _boveda(ctx) is not None}
    base = {"abrir": c["abrir"].isoformat(), "escrita": c["escrita"].isoformat(), "faltan": max(0, (c["abrir"] - hoy).days),
            "nota": ctx.conf["conocimiento"] + "/" + c["nota"], "puede": _boveda(ctx) is not None}
    if hoy < c["abrir"]:
        return dict(base, estado="sellada")
    entonces = [{"ar": str(o.get("ar", "")), "n": str(o.get("n", "")), "meta": str(o.get("meta", "")),
                 "prog": o["prog"] if isinstance(o.get("prog"), int) and not isinstance(o.get("prog"), bool) else 0}
                for o in c["objetivos"]]
    return dict(base, estado="abierta", carta=_carta_de_la_nota(ctx, c), entonces=entonces)


def _pedir_carta(v):
    if not isinstance(v, str) or not v.strip():
        raise ValueError("Escribe la carta.")
    t = v.replace("\r\n", "\n").strip()
    if len(t) > MAX_CARTA:
        raise ValueError("Máximo %d caracteres." % MAX_CARTA)
    return t


def _pedir_abrir(v, hoy):
    if v is None or v == "":
        return abrir_por_defecto(hoy)
    f = _fecha(v)
    if f is None:
        raise ValueError("La fecha tiene que ser aaaa-mm-dd.")
    if f <= hoy:
        raise ValueError("La fecha de apertura tiene que ser posterior a hoy.")
    if f > hoy + timedelta(days=366 * MAX_AÑOS):
        raise ValueError("Como mucho, %d años." % MAX_AÑOS)
    return f


def _texto_nota(carta, abrir, escrita, areas):
    meses = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre",
             "noviembre", "diciembre")
    larga = "%d de %s de %d" % (abrir.day, meses[abrir.month - 1], abrir.year)
    objetivos = "\n".join("- **%s**: %s (%d %%)" % (a["n"], a["meta"], a["prog"]) for a in areas)
    return ("---\ntipo: capsula\nescrita: %s\nabrir: %s\n---\n\n# Cápsula del tiempo · se abre el %s\n\n%s\n\n%s\n\n%s\n"
            % (escrita.isoformat(), abrir.isoformat(), larga, carta, SECCION_OBJETIVOS, objetivos))


def _nombre_libre(b, abrir, actual):
    """personal/capsula-AAAA.md; si ya existe y no es la de la cápsula actual, -2, -3…"""
    n = 1
    while True:
        rel = "%s/capsula-%d%s.md" % (CARPETA, abrir.year, "" if n == 1 else "-%d" % n)
        if rel == actual or not (b / rel).exists():
            return rel
        n += 1


def escribir(ctx, carta, abrir=None, reescribir=False):
    """Sella una cápsula nueva. Si hay una sellada, solo se sustituye con reescribir=True; una ya abierta deja escribir otra."""
    texto = _pedir_carta(carta)
    hoy = ctx.hoy()
    f = _pedir_abrir(abrir, hoy)
    if not isinstance(reescribir, bool):
        raise ValueError("«reescribir» tiene que ser verdadero o falso.")
    b = _boveda(ctx)
    if b is None:
        raise ValueError("No encuentro la bóveda de conocimiento (%s): la cápsula se guarda allí." % ctx.conf["conocimiento"])

    def cambiar(d):
        c = _guardada(d)
        sellada = c is not None and hoy < c["abrir"]
        if sellada and not reescribir:
            raise ValueError("Ya tienes una cápsula sellada hasta el %s." % c["abrir"].strftime("%d/%m/%Y"))
        rel = _nombre_libre(b, f, c["nota"] if sellada else None)
        areas = [{"ar": a["id"], "n": a["n"], "meta": a["meta"], "prog": a["prog"]} for a in d["areas"]]
        p = b / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        datos._escribir(p, _texto_nota(texto, f, hoy, areas).encode("utf-8"))
        if sellada and c["nota"] != rel:
            viejo = b / c["nota"]
            if viejo.is_file():
                viejo.unlink()
        d["capsula"] = {"nota": rel, "abrir": f.isoformat(), "escrita": hoy.isoformat(), "carta": texto,
                        "objetivos": areas, "avisada": False}
        return {"abrir": f.isoformat(), "nota": ctx.conf["conocimiento"] + "/" + rel}
    return datos.actualizar(ctx, cambiar)


def por_avisar(ctx):
    """La cápsula abierta de la que el bot aún no ha avisado, o None."""
    d = datos.cargar(ctx)
    c = _guardada(d)
    if c is None or c["avisada"] or ctx.hoy() < c["abrir"]:
        return None
    return {"escrita": c["escrita"].isoformat(), "abrir": c["abrir"].isoformat()}


def avisada(ctx):
    def cambiar(d):
        if isinstance(d.get("capsula"), dict):
            d["capsula"]["avisada"] = True
    return datos.actualizar(ctx, cambiar)
