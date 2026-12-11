"""Vencimientos: que nada caduque sin aviso (ITV, seguros, suscripciones, documentos, revisiones médicas).

Viven en estado.json → `vencimientos`: [{id, nombre, categoria, fecha, repeticion, aviso, importe, area, tarea, avisado}].
- Salen en el calendario de BISHOP (todo el día) y en Áreas, ordenados por fecha.
- «Renovado» mueve la fecha al siguiente periodo (o quita el vencimiento si no se repite).
- «A tareas» crea una tarea propia con esa fecha (una vez por fecha).
- El bot de Telegram avisa una vez por vencimiento y fecha cuando entra en sus días de aviso, y entiende «/vence ITV 15/03».
"""
import calendar
import re
from datetime import date, timedelta

from . import datos

CATEGORIAS = ("vehiculo", "seguro", "suscripcion", "documento", "salud", "otro")
REPETICIONES = {"ninguna": 0, "mensual": 1, "trimestral": 3, "semestral": 6, "anual": 12}
AREA_DE = {"vehiculo": "personal", "seguro": "personal", "suscripcion": "finanzas", "documento": "personal", "salud": "salud",
           "otro": "personal"}
MAX_VENCIMIENTOS, MAX_NOMBRE, MAX_AVISO, AVISO_DEF = 100, 80, 365, 30
PALABRAS = ((r"\bitv\b|coche|moto|neum[aá]tic", "vehiculo", "anual"), (r"seguro", "seguro", "anual"),
            (r"suscrip|netflix|spotify|hbo|disney|amazon|icloud|google one|dominio|hosting", "suscripcion", "anual"),
            (r"\bdni\b|pasaporte|carn[eé]|permiso|tarjeta sanitaria|nie\b", "documento", "ninguna"),
            (r"m[eé]dic|dentista|revisi[oó]n|vacuna|botiqu[ií]n|an[aá]lisis", "salud", "ninguna"))
RE_FECHA = re.compile(r"(\d{1,2})[/.-](\d{1,2})(?:[/.-](\d{2,4}))?$")


def _sumar_meses(f, n):
    m = f.month - 1 + n
    a, m = f.year + m // 12, m % 12 + 1
    return date(a, m, min(f.day, calendar.monthrange(a, m)[1]))


def _numero(v):
    if isinstance(v, bool) or not isinstance(v, (int, float)) or v != v or v < 0 or v > 1e7:
        return None
    return round(float(v), 2)


def _limpio(v):
    """Un vencimiento leído de estado.json (editado a mano o no): se arregla o se descarta (None)."""
    if not isinstance(v, dict) or not isinstance(v.get("id"), str) or not v["id"]:
        return None
    f = datos._fecha(v.get("fecha"))
    nombre = datos._texto(v.get("nombre"), MAX_NOMBRE)
    if not f or not nombre:
        return None
    cat = v.get("categoria") if v.get("categoria") in CATEGORIAS else "otro"
    return {"id": v["id"][:40], "nombre": nombre, "categoria": cat, "fecha": f,
            "repeticion": v.get("repeticion") if v.get("repeticion") in REPETICIONES else "ninguna",
            "aviso": datos._entero(v.get("aviso"), 0, MAX_AVISO, AVISO_DEF), "importe": _numero(v.get("importe")),
            "area": v.get("area") if v.get("area") in datos.AREAS else AREA_DE[cat],
            "tarea": datos._texto(v.get("tarea"), 40), "avisado": datos._fecha(v.get("avisado")) or ""}


def lista(d):
    v = d.get("vencimientos")
    out = [x for x in (_limpio(y) for y in (v if isinstance(v, list) else [])) if x]
    return sorted(out, key=lambda x: (x["fecha"], x["nombre"].lower()))[:MAX_VENCIMIENTOS]


def _falta(x, hoy):
    return (date.fromisoformat(x["fecha"]) - hoy).days


def ver(d, hoy):
    """Para el panel: la lista con los días que faltan y si toca avisar, y el gasto al mes de lo que se repite."""
    filas = []
    for x in lista(d):
        n = _falta(x, hoy)
        filas.append(dict({k: v for k, v in x.items() if k != "avisado"}, falta=n, vencido=n < 0, avisar=n <= x["aviso"]))
    mensual = sum(x["importe"] / REPETICIONES[x["repeticion"]] for x in filas if x["importe"] and REPETICIONES[x["repeticion"]])
    return {"lista": filas, "avisar": sum(1 for x in filas if x["avisar"]), "mensual": round(mensual, 2),
            "categorias": list(CATEGORIAS), "repeticiones": list(REPETICIONES)}


def eventos(d):
    """[(fecha, título, área)] para el calendario."""
    return [(x["fecha"], "Vence: " + x["nombre"], x["area"]) for x in lista(d)]


# ------------------------------------------------------------------ cambios

def _pedir(nombre, fecha, categoria, repeticion, aviso, importe, area):
    nombre = datos._pedir_texto(nombre, MAX_NOMBRE, "el vencimiento")
    f = datos._pedir_fecha(fecha)
    if not f:
        raise ValueError("Falta la fecha del vencimiento.")
    if categoria not in CATEGORIAS:
        raise ValueError("La categoría tiene que ser una de: %s." % ", ".join(CATEGORIAS))
    if repeticion not in REPETICIONES:
        raise ValueError("La repetición tiene que ser una de: %s." % ", ".join(REPETICIONES))
    if isinstance(aviso, bool) or not isinstance(aviso, int) or not 0 <= aviso <= MAX_AVISO:
        raise ValueError("Los días de aviso van de 0 a %d." % MAX_AVISO)
    if importe is not None and _numero(importe) is None:
        raise ValueError("El importe tiene que ser un número positivo.")
    ar = datos._pedir_area(area or AREA_DE[categoria], AREA_DE[categoria])
    return {"nombre": nombre, "categoria": categoria, "fecha": f, "repeticion": repeticion, "aviso": aviso,
            "importe": _numero(importe) if importe is not None else None, "area": ar}


def nuevo(ctx, nombre, fecha, categoria="otro", repeticion="ninguna", aviso=AVISO_DEF, importe=None, area=None):
    campos = _pedir(nombre, fecha, categoria, repeticion, aviso, importe, area)

    def cambiar(d):
        actuales = lista(d)
        if len(actuales) >= MAX_VENCIMIENTOS:
            raise ValueError("Ya hay %d vencimientos: borra alguno." % MAX_VENCIMIENTOS)
        x = dict(campos, id=datos._id_nuevo("v-", {y["id"] for y in actuales}, ctx.ahora()), tarea="", avisado="")
        d["vencimientos"] = actuales + [x]
        return dict(x)
    return datos.actualizar(ctx, cambiar)


def _buscar(actuales, vid):
    x = next((y for y in actuales if y["id"] == vid), None) if isinstance(vid, str) else None
    if x is None:
        raise ValueError("Ese vencimiento no existe.")
    return x


def borrar(ctx, vid):
    def cambiar(d):
        actuales = lista(d)
        x = _buscar(actuales, vid)
        d["vencimientos"] = [y for y in actuales if y is not x]
    return datos.actualizar(ctx, cambiar)


def renovar(ctx, vid):
    """Pasa al siguiente periodo (desde la fecha que tenía, hasta que quede por delante de hoy). Sin repetición, se quita."""
    hoy = ctx.hoy()

    def cambiar(d):
        actuales = lista(d)
        x = _buscar(actuales, vid)
        meses = REPETICIONES[x["repeticion"]]
        if not meses:
            d["vencimientos"] = [y for y in actuales if y is not x]
            return None
        f = date.fromisoformat(x["fecha"])
        f = _sumar_meses(f, meses)
        while f < hoy:
            f = _sumar_meses(f, meses)
        x.update(fecha=f.isoformat(), tarea="", avisado="")
        d["vencimientos"] = actuales
        return dict(x)
    return datos.actualizar(ctx, cambiar)


def a_tarea(ctx, vid):
    """Crea la tarea propia «Renovar: …» con la fecha del vencimiento (una sola vez por fecha)."""
    x = _buscar(lista(datos.cargar(ctx)), vid)
    if x["tarea"]:
        raise ValueError("Ya tiene su tarea.")
    t = datos.tarea_nueva(ctx, "Renovar: " + x["nombre"], x["area"], due=x["fecha"], origen="Vencimientos")

    def cambiar(d):
        actuales = lista(d)
        _buscar(actuales, vid)["tarea"] = t["id"]
        d["vencimientos"] = actuales
    datos.actualizar(ctx, cambiar)
    return t


# ------------------------------------------------------------------ Telegram

def por_avisar(ctx):
    """Los que han entrado en sus días de aviso y de los que aún no se avisó para esa fecha."""
    hoy = ctx.hoy()
    return [x for x in lista(datos.cargar(ctx)) if _falta(x, hoy) <= x["aviso"] and x["avisado"] != x["fecha"]]


def avisados(ctx, ids):
    def cambiar(d):
        actuales = lista(d)
        for x in actuales:
            if x["id"] in ids:
                x["avisado"] = x["fecha"]
        d["vencimientos"] = actuales
    return datos.actualizar(ctx, cambiar)


def cuando(x, hoy):
    n = _falta(x, hoy)
    f = date.fromisoformat(x["fecha"]).strftime("%d/%m/%Y")
    if n < 0:
        return "venció el %s" % f
    return "vence hoy" if n == 0 else "mañana" if n == 1 else "en %d días (%s)" % (n, f)


def de_texto(texto, hoy):
    """«ITV 15/03» o «Seguro del coche 2/5/2027» → campos para nuevo(). Sin año: la próxima vez que llegue esa fecha."""
    partes = (texto or "").strip().rsplit(None, 1)
    if len(partes) != 2 or not RE_FECHA.match(partes[1]):
        raise ValueError("Escríbelo así: /vence ITV 15/03 (o con año: 15/03/2027).")
    nombre, (dia, mes, anio) = partes[0].strip(), RE_FECHA.match(partes[1]).groups()
    try:
        if anio:
            a = int(anio) + (2000 if len(anio) == 2 else 0)
            f = date(a, int(mes), int(dia))
        else:
            f = date(hoy.year, int(mes), int(dia))
            if f < hoy:
                f = date(hoy.year + 1, int(mes), int(dia))
    except ValueError:
        raise ValueError("Esa fecha no existe.")
    cat, rep = "otro", "ninguna"
    for patron, c, r in PALABRAS:
        if re.search(patron, nombre, re.I):
            cat, rep = c, r
            break
    return {"nombre": nombre, "fecha": f.isoformat(), "categoria": cat, "repeticion": rep}


def texto_proximos(ctx, dias=30):
    hoy = ctx.hoy()
    xs = [x for x in lista(datos.cargar(ctx)) if _falta(x, hoy) <= dias]
    if not xs:
        return "No vence nada en los próximos %d días." % dias
    return "Vencimientos (próximos %d días):\n%s" % (dias, "\n".join("· %s: %s" % (x["nombre"], cuando(x, hoy)) for x in xs))
