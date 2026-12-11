"""Revisión trimestral de los objetivos anuales (método NorthPlanner).

Toca en la última semana del trimestre y en las dos primeras del siguiente (para el que acaba de terminar).
Enseña el progreso de los objetivos a 12 meses de cada área y la media de la rueda de equilibrio del trimestre;
se cierra con una nota corta. El bot de Telegram avisa una vez cuando empieza a tocar. Todo vive en estado.json.
"""
from datetime import date, timedelta

from . import datos

DIAS_ANTES, DIAS_DESPUES, MAX_NOTA, MAX_GUARDADAS = 7, 14, 2000, 12


def _inicio(a, q):
    return date(a, 3 * q - 2, 1)


def _fin(a, q):
    return (_inicio(a + 1, 1) if q == 4 else _inicio(a, q + 1)) - timedelta(days=1)


def _anterior(a, q):
    return (a - 1, 4) if q == 1 else (a, q - 1)


def clave(a, q):
    return "%d-T%d" % (a, q)


def periodo(hoy):
    """(año, trimestre) que toca revisar hoy, o None."""
    a, q = hoy.year, (hoy.month - 1) // 3 + 1
    if hoy >= _fin(a, q) - timedelta(days=DIAS_ANTES - 1):
        return a, q
    if hoy < _inicio(a, q) + timedelta(days=DIAS_DESPUES):
        return _anterior(a, q)
    return None


def _proxima(hoy):
    a, q = hoy.year, (hoy.month - 1) // 3 + 1
    return _fin(a, q) - timedelta(days=DIAS_ANTES - 1)


def _guardadas(d):
    t = d.get("trimestral")
    return {k: v for k, v in t.items() if isinstance(k, str) and isinstance(v, dict)} if isinstance(t, dict) else {}


def _media_equilibrio(d, a, q):
    """Media de la rueda de equilibrio en las semanas del trimestre, o None si no se puntuó ninguna."""
    ini, fin = _inicio(a, q), _fin(a, q)
    semanas = {datos.semana_de(ini + timedelta(days=i)) for i in range((fin - ini).days + 1)}
    medias = [sum(v.values()) / float(len(v)) for k, v in datos._rueda(d.get("equilibrio")).items() if k in semanas]
    return round(sum(medias) / len(medias), 1) if medias else None


def ver(d, hoy):
    """Lo que necesita el panel: si toca, de qué trimestre, si ya está hecha y el progreso de los objetivos."""
    p = periodo(hoy)
    guardadas = _guardadas(d)
    hechas = sorted(k for k, v in guardadas.items() if v.get("fecha"))
    ultima = {"trimestre": hechas[-1], "fecha": guardadas[hechas[-1]]["fecha"]} if hechas else None
    if p is None:
        return {"toca": False, "trimestre": "", "proxima": _proxima(hoy).isoformat(), "ultima": ultima}
    k = clave(*p)
    g = guardadas.get(k, {})
    objetivos = []
    for a in d["areas"]:
        for o in a.get("objetivos", []):
            objetivos.append({"ar": a["id"], "texto": o["texto"], "actual": o["actual"], "meta": o["meta"], "unidad": o["unidad"],
                              "pc": min(100, int(round(100.0 * o["actual"] / o["meta"])))})
    return {"toca": True, "trimestre": k, "hasta": (_fin(*p) + timedelta(days=DIAS_DESPUES)).isoformat(),
            "hecha": g.get("fecha", ""), "nota": g.get("nota", ""), "objetivos": objetivos,
            "equilibrio": _media_equilibrio(d, *p), "ultima": ultima}


def cerrar(ctx, nota):
    """Da por hecha la revisión del trimestre que toca, con una nota (puede estar vacía). Repetirla la actualiza."""
    if nota is not None and not isinstance(nota, str):
        raise ValueError("La nota tiene que ser texto.")
    texto = (nota or "").strip()
    if len(texto) > MAX_NOTA:
        raise ValueError("La nota, como mucho %d caracteres." % MAX_NOTA)
    p = periodo(ctx.hoy())
    if p is None:
        raise ValueError("Ahora no toca revisión trimestral: la próxima empieza el %s." % _proxima(ctx.hoy()).strftime("%d/%m/%Y"))
    k = clave(*p)

    def cambiar(d):
        g = _guardadas(d)
        g[k] = dict(g.get(k, {}), fecha=ctx.hoy().isoformat(), nota=texto)
        d["trimestral"] = dict(sorted(g.items())[-MAX_GUARDADAS:])
        return ver(d, ctx.hoy())
    return datos.actualizar(ctx, cambiar)


def por_avisar(ctx):
    """El trimestre que toca revisar y del que el bot aún no ha avisado (ni está hecho), o None."""
    p = periodo(ctx.hoy())
    if p is None:
        return None
    k = clave(*p)
    g = _guardadas(datos.cargar(ctx)).get(k, {})
    return None if g.get("avisada") or g.get("fecha") else k


def avisada(ctx, k):
    def cambiar(d):
        g = _guardadas(d)
        g[k] = dict(g.get(k, {}), avisada=True)
        d["trimestral"] = dict(sorted(g.items())[-MAX_GUARDADAS:])
    return datos.actualizar(ctx, cambiar)
