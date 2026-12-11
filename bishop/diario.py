"""Cierre del día: cinco preguntas cortas y el ánimo del 1 al 5.

Las respuestas van a una nota de la bóveda de conocimiento (`personal/diario/AAAA-MM-DD.md`) y el ánimo a `estado.json`
(`animo`: {fecha: 1-5}) para que Semana pueda cruzarlo con los hábitos. Se escribe desde el panel o desde Telegram, que
pregunta una a una a la hora de `diario.hora`. Todo se queda en local: nada de esto se manda a ningún proveedor de IA.
"""
import re
from datetime import timedelta

from . import datos

PREGUNTAS_DEF = ("¿Qué ha ido bien hoy?", "¿De qué estás agradecido?", "¿Qué te ha costado?", "¿Qué aprendes de hoy?",
                 "¿Cuál es tu intención para mañana?")
MAX_RESPUESTA, MAX_PREGUNTAS, MAX_DIAS_ANIMO = 1000, 8, 400
RE_HORA = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
CARPETA = "personal/diario"
ESPERA_MAX = 30 * 60        # segundos: si no contestas en Telegram, el cierre se abandona sin insistir


def _conf(ctx):
    c = ctx.conf.get("diario")
    return c if isinstance(c, dict) else {}


def activo(ctx):
    return _conf(ctx).get("activo", True) is not False


def hora(ctx):
    h = _conf(ctx).get("hora")
    return h if isinstance(h, str) and RE_HORA.match(h) else "21:30"


def preguntas(ctx):
    """Las preguntas de diario.preguntas (separadas por «|») o las cinco de siempre."""
    p = _conf(ctx).get("preguntas")
    lista = [" ".join(x.split()) for x in p.split("|")] if isinstance(p, str) else []
    lista = [x[:200] for x in lista if x][:MAX_PREGUNTAS]
    return lista or list(PREGUNTAS_DEF)


def _boveda(ctx):
    b = ctx.raiz / ctx.conf["conocimiento"]
    return b if b.is_dir() else None


def _animos(d):
    a = d.get("animo")
    out = {}
    for k, v in (a.items() if isinstance(a, dict) else []):
        if datos._fecha(k) and isinstance(v, int) and not isinstance(v, bool) and 1 <= v <= 5:
            out[k] = v
    return dict(sorted(out.items())[-MAX_DIAS_ANIMO:])


def animos(d):
    """{aaaa-mm-dd: 1-5} limpio (lo usan Semana y el cruce con los hábitos)."""
    return _animos(d)


def ver(ctx, d):
    hoy = ctx.hoy()
    a = _animos(d)
    semana = [(hoy - timedelta(days=i)).isoformat() for i in range(6, -1, -1)]
    return {"activo": activo(ctx), "hora": hora(ctx), "preguntas": preguntas(ctx), "hecho": hoy.isoformat() in a,
            "animo": a.get(hoy.isoformat()), "semana": [{"fecha": f, "animo": a.get(f)} for f in semana],
            "puede": _boveda(ctx) is not None, "cruce": cruce(d, hoy)}


MIN_DIAS_CRUCE, DIAS_CRUCE = 14, 90


def cruce(d, hoy):
    """Hábitos × ánimo de los últimos 90 días: por hábito, el ánimo medio los días que se cumplió y los que no.
    Sin al menos 14 días con ánimo, solo dice cuántos hay (sin sacar conclusiones de pocos datos)."""
    desde = (hoy - timedelta(days=DIAS_CRUCE - 1)).isoformat()
    a = {k: v for k, v in _animos(d).items() if desde <= k <= hoy.isoformat()}
    out = {"dias": len(a), "minimo": MIN_DIAS_CRUCE, "habitos": []}
    if len(a) < MIN_DIAS_CRUCE:
        return out
    media = lambda xs: round(sum(xs) / float(len(xs)), 1) if xs else None
    for h in d["habitos"]:
        hechos = set(h["dias"])
        con = [v for k, v in a.items() if k in hechos]
        sin = [v for k, v in a.items() if k not in hechos]
        out["habitos"].append({"id": h["id"], "n": h["n"], "evitar": h.get("tipo") == "evitar",
                               "con": media(con), "sin": media(sin), "dias_con": len(con)})
    return out


def _nota(fecha, pares, animo):
    lineas = ["---", "fecha: %s" % fecha, "animo: %d" % animo, "tipo: diario", "---", "", "# Diario · %s" % fecha, ""]
    for p, r in pares:
        lineas += ["## " + p, "", r or "—", ""]
    lineas += ["**Ánimo:** %d / 5" % animo, ""]
    return "\n".join(lineas)


def guardar(ctx, respuestas, animo):
    """Escribe (o reescribe) la nota de hoy con las respuestas y guarda el ánimo. Las respuestas pueden ir vacías."""
    qs = preguntas(ctx)
    if not isinstance(respuestas, list) or len(respuestas) > len(qs) or not all(isinstance(r, str) for r in respuestas):
        raise ValueError("Las respuestas son una lista de textos, una por pregunta.")
    limpias = [r.strip() for r in respuestas] + [""] * (len(qs) - len(respuestas))
    if any(len(r) > MAX_RESPUESTA for r in limpias):
        raise ValueError("Cada respuesta, como mucho %d caracteres." % MAX_RESPUESTA)
    if isinstance(animo, bool) or not isinstance(animo, int) or not 1 <= animo <= 5:
        raise ValueError("El ánimo es un entero del 1 al 5.")
    b = _boveda(ctx)
    if b is None:
        raise ValueError("No encuentro la bóveda de conocimiento (%s): el diario se guarda allí." % ctx.conf["conocimiento"])
    fecha = ctx.hoy().isoformat()
    rel = "%s/%s.md" % (CARPETA, fecha)

    def cambiar(d):
        p = b / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        datos._escribir(p, _nota(fecha, list(zip(qs, limpias)), animo).encode("utf-8"))
        a = _animos(d)
        a[fecha] = animo
        d["animo"] = dict(sorted(a.items())[-MAX_DIAS_ANIMO:])
        return dict(ver(ctx, d), nota=ctx.conf["conocimiento"] + "/" + rel)
    return datos.actualizar(ctx, cambiar)


def toca_preguntar(ctx):
    """True si ya es la hora del cierre, no está hecho y el bot aún no ha preguntado hoy."""
    if not activo(ctx) or _boveda(ctx) is None:
        return False
    ahora = ctx.ahora()
    if ahora.strftime("%H:%M") < hora(ctx):
        return False
    d = datos.cargar(ctx)
    hoy = ahora.date().isoformat()
    return hoy not in _animos(d) and d.get("diario_preguntado") != hoy


def preguntado(ctx):
    def cambiar(d):
        d["diario_preguntado"] = ctx.hoy().isoformat()
    return datos.actualizar(ctx, cambiar)
