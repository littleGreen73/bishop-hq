"""Personas: un CRM personal ligero para no perder el hilo (clientes, club, trabajo, búsqueda de empleo, personal).

Viven en estado.json → `personas`: [{id, nombre, relacion, cada, ultimo, cumple, notas, proyecto, historial}].
- `cada`: cada cuántos días quieres hablar con esa persona (0 = sin aviso). Si han pasado más desde `ultimo`, «toca».
- `cumple`: mm-dd. Salen los de los próximos 14 días.
- «Registrar contacto» (panel o «/contacto Nombre nota» en Telegram) pone `ultimo` a hoy y apunta la nota en el historial.
Son datos privados: no salen hacia ningún modelo ni hacia el MCP. El bot avisa una vez al día (cumpleaños y a quién toca).
"""
import re
from datetime import date

from . import datos

RELACIONES = ("cliente", "club", "trabajo", "empleo", "personal")
CADA_DEF = {"cliente": 30, "club": 60, "trabajo": 45, "empleo": 14, "personal": 30}
MAX_PERSONAS, MAX_NOMBRE, MAX_NOTAS, MAX_NOTA, MAX_HISTORIAL, MAX_CADA = 300, 80, 1000, 200, 30, 365
DIAS_CUMPLE = 14
RE_CUMPLE = re.compile(r"^(\d{2})-(\d{2})$")


def _cumple(v):
    """mm-dd válido (el 29 de febrero vale) o ""."""
    m = RE_CUMPLE.match(v) if isinstance(v, str) else None
    if not m:
        return ""
    try:
        date(2000, int(m.group(1)), int(m.group(2)))
    except ValueError:
        return ""
    return v


def _historial(v):
    out = []
    for h in v if isinstance(v, list) else []:
        if isinstance(h, dict) and datos._fecha(h.get("fecha")):
            out.append({"fecha": h["fecha"], "nota": datos._texto(h.get("nota"), MAX_NOTA)})
    return sorted(out, key=lambda h: h["fecha"], reverse=True)[:MAX_HISTORIAL]


def _limpia(v):
    if not isinstance(v, dict) or not isinstance(v.get("id"), str) or not v["id"]:
        return None
    nombre = datos._texto(v.get("nombre"), MAX_NOMBRE)
    if not nombre:
        return None
    rel = v.get("relacion") if v.get("relacion") in RELACIONES else "personal"
    notas = v.get("notas") if isinstance(v.get("notas"), str) else ""
    return {"id": v["id"][:40], "nombre": nombre, "relacion": rel, "cada": datos._entero(v.get("cada"), 0, MAX_CADA, CADA_DEF[rel]),
            "ultimo": datos._fecha(v.get("ultimo")) or "", "cumple": _cumple(v.get("cumple")), "notas": notas.strip()[:MAX_NOTAS],
            "proyecto": datos._texto(v.get("proyecto"), 80), "historial": _historial(v.get("historial"))}


def lista(d):
    v = d.get("personas")
    out = [x for x in (_limpia(y) for y in (v if isinstance(v, list) else [])) if x]
    return sorted(out, key=lambda x: x["nombre"].lower())[:MAX_PERSONAS]


def _proximo_cumple(c, hoy):
    """Días hasta el próximo cumpleaños (0 = hoy). El 29 de febrero, en años no bisiestos, se celebra el 28."""
    mes, dia = int(c[:2]), int(c[3:])
    for anio in (hoy.year, hoy.year + 1):
        try:
            f = date(anio, mes, dia)
        except ValueError:
            f = date(anio, 2, 28)
        if f >= hoy:
            return (f - hoy).days
    return 366


def _fila(x, hoy):
    dias = (hoy - date.fromisoformat(x["ultimo"])).days if x["ultimo"] else None
    return dict(x, dias=dias, toca=bool(x["cada"] and dias is not None and dias >= x["cada"]),
                cumple_en=_proximo_cumple(x["cumple"], hoy) if x["cumple"] else None)


def ver(d, hoy):
    filas = [_fila(x, hoy) for x in lista(d)]
    cumples = sorted(({"id": x["id"], "nombre": x["nombre"], "en": x["cumple_en"]} for x in filas
                      if x["cumple_en"] is not None and x["cumple_en"] <= DIAS_CUMPLE), key=lambda c: (c["en"], c["nombre"].lower()))
    return {"lista": filas, "toca": sum(1 for x in filas if x["toca"]), "cumples": cumples, "relaciones": list(RELACIONES),
            "cada": dict(CADA_DEF)}


# ------------------------------------------------------------------ cambios

def _pedir_cada(v, rel):
    if v is None:
        return CADA_DEF[rel]
    if isinstance(v, bool) or not isinstance(v, int) or not 0 <= v <= MAX_CADA:
        raise ValueError("«Cada cuántos días» va de 0 (sin aviso) a %d." % MAX_CADA)
    return v


def _pedir_cumple(v):
    if v is None or v == "":
        return ""
    c = _cumple(v)
    if not c:
        raise ValueError("El cumpleaños tiene que ser mm-dd (por ejemplo, 03-15).")
    return c


def _pedir_notas(v):
    if v is None:
        return ""
    if not isinstance(v, str) or len(v.strip()) > MAX_NOTAS:
        raise ValueError("Las notas, como mucho %d caracteres." % MAX_NOTAS)
    return v.strip()


def _pedir_rel(v):
    if v is None or v == "":
        return "personal"
    if v not in RELACIONES:
        raise ValueError("La relación tiene que ser una de: %s." % ", ".join(RELACIONES))
    return v


def _pedir_proyecto(v):
    if v is None:
        return ""
    if not isinstance(v, str) or len(v.strip()) > 80:
        raise ValueError("Proyecto no válido.")
    return v.strip()


def _repetida(actuales, nombre, menos=None):
    if any(x["nombre"].lower() == nombre.lower() and x["id"] != menos for x in actuales):
        raise ValueError("Ya hay alguien que se llama %s." % nombre)


def nueva(ctx, nombre, relacion=None, cada=None, cumple=None, notas=None, proyecto=None):
    nombre = datos._pedir_texto(nombre, MAX_NOMBRE, "el nombre")
    rel = _pedir_rel(relacion)
    campos = {"nombre": nombre, "relacion": rel, "cada": _pedir_cada(cada, rel), "cumple": _pedir_cumple(cumple),
              "notas": _pedir_notas(notas), "proyecto": _pedir_proyecto(proyecto)}

    def cambiar(d):
        actuales = lista(d)
        if len(actuales) >= MAX_PERSONAS:
            raise ValueError("Ya hay %d personas." % MAX_PERSONAS)
        _repetida(actuales, nombre)
        x = dict(campos, id=datos._id_nuevo("p-", {y["id"] for y in actuales}, ctx.ahora()), ultimo="", historial=[])
        d["personas"] = actuales + [x]
        return _fila(x, ctx.hoy())
    return datos.actualizar(ctx, cambiar)


def _buscar(actuales, pid):
    x = next((y for y in actuales if y["id"] == pid), None) if isinstance(pid, str) else None
    if x is None:
        raise ValueError("Esa persona no existe.")
    return x


def editar(ctx, pid, cambios):
    if not isinstance(cambios, dict):
        raise ValueError("Cambios no válidos.")
    nuevos = {}
    if "nombre" in cambios:
        nuevos["nombre"] = datos._pedir_texto(cambios["nombre"], MAX_NOMBRE, "el nombre")
    if "relacion" in cambios:
        nuevos["relacion"] = _pedir_rel(cambios["relacion"])
    if "cada" in cambios:
        nuevos["cada"] = _pedir_cada(cambios["cada"], nuevos.get("relacion", "personal"))
    if "cumple" in cambios:
        nuevos["cumple"] = _pedir_cumple(cambios["cumple"])
    if "notas" in cambios:
        nuevos["notas"] = _pedir_notas(cambios["notas"])
    if "proyecto" in cambios:
        nuevos["proyecto"] = _pedir_proyecto(cambios["proyecto"])

    def cambiar(d):
        actuales = lista(d)
        x = _buscar(actuales, pid)
        if "nombre" in nuevos:
            _repetida(actuales, nuevos["nombre"], pid)
        x.update(nuevos)
        d["personas"] = actuales
        return _fila(x, ctx.hoy())
    return datos.actualizar(ctx, cambiar)


def borrar(ctx, pid):
    def cambiar(d):
        actuales = lista(d)
        x = _buscar(actuales, pid)
        d["personas"] = [y for y in actuales if y is not x]
    return datos.actualizar(ctx, cambiar)


def contacto(ctx, pid, nota=None):
    """Registra que has hablado hoy con esa persona (con una nota opcional para el historial)."""
    if nota is not None and (not isinstance(nota, str) or len(nota.strip()) > MAX_NOTA):
        raise ValueError("La nota, como mucho %d caracteres." % MAX_NOTA)
    hoy = ctx.hoy().isoformat()

    def cambiar(d):
        actuales = lista(d)
        x = _buscar(actuales, pid)
        x["ultimo"] = hoy
        x["historial"] = ([{"fecha": hoy, "nota": " ".join((nota or "").split())}] + x["historial"])[:MAX_HISTORIAL]
        d["personas"] = actuales
        return _fila(x, ctx.hoy())
    return datos.actualizar(ctx, cambiar)


# ------------------------------------------------------------------ Telegram

def buscar_nombre(d, texto):
    """Las personas cuyo nombre empieza por (o contiene) el texto, sin distinguir mayúsculas ni tildes."""
    quitar = str.maketrans("áéíóúüñ", "aeiouun")
    t = texto.strip().lower().translate(quitar)
    if not t:
        return []
    xs = lista(d)
    exactas = [x for x in xs if x["nombre"].lower().translate(quitar) == t]
    if exactas:
        return exactas
    empiezan = [x for x in xs if x["nombre"].lower().translate(quitar).startswith(t)]
    return empiezan or [x for x in xs if t in x["nombre"].lower().translate(quitar)]


def contacto_por_texto(ctx, texto):
    """«/contacto Ana café para lo del club»: la persona más larga que encaje al principio y el resto, nota. Devuelve la respuesta."""
    palabras = (texto or "").split()
    if not palabras:
        return "Escríbelo así: /contacto Nombre (y, si quieres, una nota)."
    d = datos.cargar(ctx)
    for n in range(len(palabras), 0, -1):
        xs = buscar_nombre(d, " ".join(palabras[:n]))
        if len(xs) == 1:
            x = contacto(ctx, xs[0]["id"], " ".join(palabras[n:])[:MAX_NOTA] or None)
            return "Apuntado: hoy has hablado con %s." % x["nombre"]
        if len(xs) > 1 and n == 1:
            return "Hay varias: %s. Escribe el nombre completo." % ", ".join(x["nombre"] for x in xs[:6])
    return "No encuentro a nadie que se llame así. Añádelo en el panel, en Personas."


def resumen(ctx):
    """Cumpleaños de hoy y a quién toca escribir, o "" si no hay nada."""
    v = ver(datos.cargar(ctx), ctx.hoy())
    lineas = ["Hoy es el cumpleaños de %s." % c["nombre"] for c in v["cumples"] if c["en"] == 0]
    toca = [x for x in v["lista"] if x["toca"]]
    if toca:
        lineas.append("Hace tiempo que no hablas con: %s." % ", ".join("%s (%d días)" % (x["nombre"], x["dias"]) for x in toca[:8]))
    return "\n".join(lineas)


def por_avisar(ctx):
    """El resumen del día si aún no se ha mandado hoy y hay algo que decir, o ""."""
    if datos.cargar(ctx).get("personas_avisado") == ctx.hoy().isoformat():
        return ""
    return resumen(ctx)


def avisado(ctx):
    def cambiar(d):
        d["personas_avisado"] = ctx.hoy().isoformat()
    return datos.actualizar(ctx, cambiar)
