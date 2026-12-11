"""Datos propios de BISHOP: hábitos, tareas sueltas, apuntes, sesiones de foco y metas por área.

Viven en un único JSON (`estado.json`, en la carpeta de datos). Lo demás (casillas de las notas, proyectos,
correo, conocimiento) se sigue leyendo de las bóvedas: aquí solo está lo que no tiene otro sitio donde vivir.
Leer nunca escribe (salvo reparar un archivo roto) y cada escritura es atómica y deja la anterior en `.bak`.
"""
import copy
import json
import math
import os
import re
import shutil
import time
from datetime import date, datetime, timedelta

ARCHIVO = "estado.json"
VERSION = 1
AREAS = ("trabajo", "cliente", "salud", "estudio", "personal", "finanzas")
AREAS_DEF = (("trabajo", "Trabajo", "PROFESIONAL"), ("cliente", "Clientes", "PROFESIONAL"), ("salud", "Salud", "PERSONAL"),
             ("estudio", "Estudio", "PERSONAL"), ("personal", "Personal", "PERSONAL"), ("finanzas", "Finanzas", "PENDIENTE"))
TIPOS = ("PROFESIONAL", "PERSONAL", "PENDIENTE")
HABITOS_DEF = ((1, "Entreno", "salud"), (2, "Macros apuntadas", "salud"), (3, "30 min de estudio", "estudio"),
               (4, "Revisar Decidir", "trabajo"), (5, "Vaciar la bandeja CG", "personal"),
               (6, "Llamar o escribir a un cliente", "cliente"))
META_ENTRENOS = 4
CLAVES = ("version", "areas", "habitos", "tareas", "foco", "notas")

MAX_NOTA = 500
MAX_TEXTO = 200
PRIORIDAD_DEF = 2               # 1 crítica · 2 importante · 3 si hay tiempo (método NorthPlanner)
MAX_ELEMENTOS = 2000
MAX_HIST = 3000
MAX_DIAS = 366
MAX_HABITOS = 30
ENERGIAS = ("baja", "media", "alta")
MAX_LARGO, MAX_OBJETIVOS, MAX_OBJ_TEXTO, MAX_OBJ_UNIDAD = 200, 5, 120, 20
FOCO_MAX = 240
TAREA_MAX = 480
VENTANA_AVISO = 30              # minutos: una sesión terminada hace más no se avisa (el bot acaba de arrancar)
FMT_MOMENTO = "%Y-%m-%dT%H:%M:%S"
FMT_NOTA = "%Y-%m-%dT%H:%M"
RE_FECHA = re.compile(r"^\d{4}-\d{2}-\d{2}$")
RE_HORA = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
RE_FECHAS = re.compile(r'\[\s*("\d{4}-\d{2}-\d{2}"(?:\s*,\s*"\d{4}-\d{2}-\d{2}")*)\s*\]')
BASE36 = "0123456789abcdefghijklmnopqrstuvwxyz"


def ruta(ctx):
    return ctx.datos / ARCHIVO


# ---------------------------------------------------------------- valores sueltos

def _limpio(v):
    return " ".join(v.split()) if isinstance(v, str) else ""


def _texto(v, tope, defecto=""):
    """Texto de un archivo editado a mano: se limpia y se recorta, nunca falla."""
    return _limpio(v)[:tope] or defecto


def _entero(v, minimo, maximo, defecto):
    if isinstance(v, bool) or not isinstance(v, (int, float)) or (isinstance(v, float) and not math.isfinite(v)):
        return defecto
    return max(minimo, min(maximo, int(v)))


def _fecha(v):
    """aaaa-mm-dd válido o None."""
    if isinstance(v, str) and RE_FECHA.match(v):
        try:
            date.fromisoformat(v)
        except ValueError:
            return None
        return v
    return None


def _momento(v):
    if isinstance(v, str):
        for formato in (FMT_MOMENTO, FMT_NOTA):
            try:
                return datetime.strptime(v, formato)
            except ValueError:
                continue
    return None


def _en(valor, lista, defecto):
    return valor if isinstance(valor, str) and valor in lista else defecto


def _base36(n):
    s = ""
    while True:
        n, r = divmod(n, 36)
        s = BASE36[r] + s
        if n == 0:
            return s


def _id_nuevo(prefijo, ocupados, cuando):
    nid = prefijo + _base36(int(cuando.timestamp() * 1000))
    while nid in ocupados:
        nid += "x"
    return nid


# ---------------------------------------------------------------- lo que pide quien llama (se rechaza, no se recorta)

def _pedir_texto(v, tope, que):
    t = _limpio(v)
    if not t:
        raise ValueError("Escribe %s." % que)
    if len(t) > tope:
        raise ValueError("Máximo %d caracteres." % tope)
    return t


def _pedir_area(v, defecto):
    if v is None or v == "":
        return defecto
    if not isinstance(v, str) or v not in AREAS:
        raise ValueError("Área no válida.")
    return v


def _pedir_prioridad(v):
    if v is None:
        return PRIORIDAD_DEF
    if isinstance(v, bool) or not isinstance(v, int) or v not in (1, 2, 3):
        raise ValueError("La prioridad tiene que ser 1 (crítica), 2 (importante) o 3 (si hay tiempo).")
    return v


def _pedir_energia(v):
    if v is None or v == "":
        return ""
    if v not in ENERGIAS:
        raise ValueError("La energía tiene que ser baja, media o alta.")
    return v


def _pedir_minutos(v, defecto, maximo):
    if v is None:
        return defecto
    if isinstance(v, bool) or not isinstance(v, int) or not 1 <= v <= maximo:
        raise ValueError("Los minutos tienen que ser un entero entre 1 y %d." % maximo)
    return v


def _pedir_fecha(v):
    if v is None or v == "":
        return ""
    f = _fecha(v)
    if f is None:
        raise ValueError("La fecha tiene que ser aaaa-mm-dd.")
    return f


# ---------------------------------------------------------------- normalización

def _areas(lista):
    previas = {}
    for a in lista if isinstance(lista, list) else []:
        if isinstance(a, dict) and isinstance(a.get("id"), str) and a["id"] in AREAS:
            previas.setdefault(a["id"], a)
    out = []
    for id_, nombre, tipo in AREAS_DEF:
        a = previas.get(id_, {})
        out.append({"id": id_, "n": _texto(a.get("n"), 40, nombre), "tipo": _en(a.get("tipo"), TIPOS, tipo),
                    "meta": _texto(a.get("meta"), 140, "Por definir"), "prog": _entero(a.get("prog"), 0, 100, 0),
                    "plazo": _texto(a.get("plazo"), 40, "—"), "largo": _texto(a.get("largo"), MAX_LARGO),
                    "objetivos": _objetivos(a.get("objetivos"))})
    return out


def _numero(v, defecto=None):
    """Número finito de 0 a 1e9 (redondeado a 2 decimales) o el defecto."""
    if isinstance(v, bool) or not isinstance(v, (int, float)) or (isinstance(v, float) and not math.isfinite(v)):
        return defecto
    if not 0 <= v <= 1e9:
        return defecto
    v = round(float(v), 2)
    return int(v) if v.is_integer() else v


def _objetivos(lista):
    out = []
    for o in lista if isinstance(lista, list) else []:
        if not isinstance(o, dict):
            continue
        texto, meta = _texto(o.get("texto"), MAX_OBJ_TEXTO), _numero(o.get("meta"))
        if not texto or not meta:
            continue
        out.append({"texto": texto, "actual": min(_numero(o.get("actual"), 0), meta * 10), "meta": meta,
                    "unidad": _texto(o.get("unidad"), MAX_OBJ_UNIDAD)})
    return out[:MAX_OBJETIVOS]


def _dias(v):
    fechas = {f for f in (_fecha(x) for x in (v if isinstance(v, list) else [])) if f}
    return sorted(fechas)[-MAX_DIAS:]


def _habitos(lista):
    items, ocupados, entreno = [], set(), False
    for h in lista if isinstance(lista, list) else []:
        n = _texto(h.get("n"), 80) if isinstance(h, dict) else ""
        if not n:
            continue
        hid = h.get("id")
        if isinstance(hid, bool) or not isinstance(hid, (int, str)) or hid == "" or str(hid) in ocupados:
            hid = None
        else:
            ocupados.add(str(hid))
        item = {"id": hid, "n": n, "ar": _en(h.get("ar"), AREAS, "personal"), "dias": _dias(h.get("dias"))}
        if h.get("entreno") is True and not entreno:
            entreno = item["entreno"] = True
        meta = _entero(h.get("meta_semana"), 1, 7, 0)
        if meta:
            item["meta_semana"] = meta
        if h.get("tipo") == "evitar" and not item.get("entreno"):
            item.pop("meta_semana", None)
            item["tipo"] = "evitar"
            item["desde"] = _fecha(h.get("desde")) or (item["dias"][0] if item["dias"] else "")
        items.append(item)
    siguiente = max([int(i) for i in ocupados if i.isdigit()] or [0]) + 1
    for item in items:
        if item["id"] is None:
            item["id"] = siguiente
            siguiente += 1
    return items


def _habitos_defecto():
    out = [{"id": i, "n": n, "ar": ar, "dias": []} for i, n, ar in HABITOS_DEF]
    out[0].update(entreno=True, meta_semana=META_ENTRENOS)
    return out


def _tareas(lista):
    out, vistos = [], set()
    for t in lista if isinstance(lista, list) else []:
        x = _texto(t.get("x"), MAX_TEXTO) if isinstance(t, dict) else ""
        tid = t.get("id") if x else None
        if not isinstance(tid, str) or not tid or tid in vistos:
            continue
        vistos.add(tid)
        hecha = t.get("hecha") is True
        out.append({"id": tid, "x": x, "p": _texto(t.get("p"), 60, "BISHOP"), "ar": _en(t.get("ar"), AREAS, "personal"),
                    "min": _entero(t.get("min"), 1, TAREA_MAX, 25), "due": _fecha(t.get("due")) or "", "hecha": hecha,
                    "hecha_en": (_fecha(t.get("hecha_en")) or "") if hecha else "", "voz": t.get("voz") is True,
                    "creada": _fecha(t.get("creada")) or "", "prioridad": _entero(t.get("prioridad"), 1, 3, PRIORIDAD_DEF)})
        if t.get("energia") in ENERGIAS:
            out[-1]["energia"] = t["energia"]
    return out[-MAX_ELEMENTOS:]


def _chat(v):
    """El chat de Telegram que empezó una sesión: un entero (un booleano no vale); None si no hay."""
    return v if isinstance(v, int) and not isinstance(v, bool) else None


def _sesion(h):
    """Una sesión de foco terminada; None si le falta la fecha."""
    fecha = _fecha(h.get("fecha")) if isinstance(h, dict) else None
    if not fecha:
        return None
    hora = h.get("h") if isinstance(h.get("h"), str) and RE_HORA.match(h["h"]) else "00:00"
    e = {"t": _texto(h.get("t"), MAX_TEXTO, "Sesión libre"), "ar": _en(h.get("ar"), AREAS, AREAS[0]),
         "min": _entero(h.get("min"), 1, FOCO_MAX, 25), "fecha": fecha, "h": hora}
    origen = _texto(h.get("origen"), 20, "panel")
    if origen != "panel":
        e["origen"] = origen
    if _chat(h.get("chat")) is not None:
        e["chat"] = h["chat"]
    if h.get("avisado") is True:
        e["avisado"] = True
    return e


def _activa(a):
    if not isinstance(a, dict):
        return None
    ini, fin = _momento(a.get("ini")), _momento(a.get("fin"))
    if not ini or not fin or fin <= ini:
        return None
    s = {"t": _texto(a.get("t"), MAX_TEXTO, "Sesión libre"), "ar": _en(a.get("ar"), AREAS, AREAS[0]),
         "min": _entero(a.get("min"), 1, FOCO_MAX, 25), "ini": ini.strftime(FMT_MOMENTO), "fin": fin.strftime(FMT_MOMENTO),
         "origen": _texto(a.get("origen"), 20, "panel")}
    if _chat(a.get("chat")) is not None:
        s["chat"] = a["chat"]
    return s


def _foco(v):
    v = v if isinstance(v, dict) else {}
    hist = [s for s in (_sesion(h) for h in (v.get("hist") if isinstance(v.get("hist"), list) else [])) if s]
    return {"hist": hist[-MAX_HIST:], "activo": _activa(v.get("activo"))}


def _notas(lista):
    out, vistos = [], set()
    for n in lista if isinstance(lista, list) else []:
        if not isinstance(n, dict):
            continue
        t, nid, c = _texto(n.get("t"), MAX_NOTA), n.get("id"), _momento(n.get("c"))
        if not t or not isinstance(nid, str) or not nid or nid in vistos or c is None:
            continue
        vistos.add(nid)
        out.append({"id": nid, "t": t, "ar": _en(n.get("ar"), AREAS, "personal"), "c": c.strftime(FMT_NOTA)})
    return out[-MAX_ELEMENTOS:]


def normalizar(crudo):
    """Datos limpios a partir de lo que haya en el archivo: lo inválido se descarta y lo desconocido se conserva."""
    d = {"version": VERSION, "areas": _areas(crudo.get("areas")),
         "habitos": _habitos(crudo["habitos"]) if "habitos" in crudo else _habitos_defecto(),
         "tareas": _tareas(crudo.get("tareas")), "foco": _foco(crudo.get("foco")), "notas": _notas(crudo.get("notas"))}
    for k, v in crudo.items():
        if k not in CLAVES:
            d[k] = v
    return d


def _cerrar_sesion(d, a, momento, minutos=None):
    """Anota una sesión de foco como terminada en ese momento (con los minutos previstos si no se dice otra cosa)."""
    s = {"t": a["t"], "ar": a["ar"], "min": a["min"] if minutos is None else minutos,
         "fecha": momento.date().isoformat(), "h": momento.strftime("%H:%M")}
    if a.get("origen", "panel") != "panel":
        s["origen"] = a["origen"]
    if "chat" in a:
        s["chat"] = a["chat"]
    d["foco"]["hist"] = (d["foco"]["hist"] + [s])[-MAX_HIST:]
    return s


def consolidar(d, ahora):
    """Si la sesión de foco en marcha ya habría terminado, la pasa al historial. Devuelve la sesión cerrada o None."""
    a = d["foco"]["activo"]
    fin = datetime.strptime(a["fin"], FMT_MOMENTO) if a else None
    if not a or fin > ahora:
        return None
    d["foco"]["activo"] = None
    return _cerrar_sesion(d, a, fin)


# ---------------------------------------------------------------- archivo

def _parsear(crudo):
    try:
        d = json.loads(crudo.decode("utf-8-sig"))
    except ValueError as e:         # incluye UnicodeDecodeError
        raise ValueError("no es JSON válido (%s)" % str(e)[:80])
    if not isinstance(d, dict):
        raise ValueError("no es un objeto JSON")
    return d


def _serializar(d):
    """JSON legible a mano: sangrado de 2 y las listas de fechas en una sola línea."""
    texto = json.dumps(d, ensure_ascii=False, indent=2)
    return RE_FECHAS.sub(lambda m: "[" + re.sub(r"\s+", " ", m.group(1)) + "]", texto) + "\n"


def _reemplazar(origen, destino):
    for intento in range(5):
        try:
            os.replace(str(origen), str(destino))
            return
        except PermissionError:     # Windows: un antivirus o el indexador lo tiene abierto un instante
            if intento == 4:
                raise
            time.sleep(0.05 * (intento + 1))


def _escribir(destino, crudo):
    tmp = destino.with_name(".bishop-" + destino.name + ".tmp")
    try:
        with open(str(tmp), "wb") as f:
            f.write(crudo)
            f.flush()
            os.fsync(f.fileno())
        _reemplazar(tmp, destino)
    finally:
        if tmp.exists():
            tmp.unlink()


def _reparar(ctx, p, motivo):
    """El archivo está roto: se aparta con su nombre y fecha (nada se borra) y se recupera la última copia buena."""
    destino = p.with_name("estado.corrupto-%s.json" % ctx.ahora().strftime("%Y%m%d-%H%M%S"))
    n = 1
    while destino.exists():
        n += 1
        destino = p.with_name("estado.corrupto-%s-%d.json" % (ctx.ahora().strftime("%Y%m%d-%H%M%S"), n))
    try:
        _reemplazar(p, destino)
    except OSError as e:
        raise RuntimeError("%s está roto (%s) y no puedo apartarlo: %s" % (p.name, motivo, e))
    bak = p.with_name(p.name + ".bak")
    try:
        crudo = bak.read_bytes()
        d = _parsear(crudo)
    except (OSError, ValueError):
        return {}
    _escribir(p, crudo)
    return d


def _cargar(ctx):
    p = ruta(ctx)
    try:
        crudo = p.read_bytes()
    except FileNotFoundError:
        return normalizar({})
    try:
        d = _parsear(crudo)
    except ValueError as e:
        d = _reparar(ctx, p, str(e))
    return normalizar(d)


def cargar(ctx):
    """Datos al día de ahora, sin escribir nada: la sesión de foco vencida ya aparece como terminada."""
    with ctx.candado_datos:
        d = _cargar(ctx)
        consolidar(d, ctx.ahora())
        return d


def guardar(ctx, d):
    with ctx.candado_datos:
        ctx.datos.mkdir(parents=True, exist_ok=True)
        p = ruta(ctx)
        try:
            actual = p.read_bytes()
            _parsear(actual)
            _escribir(p.with_name(p.name + ".bak"), actual)     # la copia es siempre la última versión válida
        except (OSError, ValueError):
            pass
        _escribir(p, _serializar(d).encode("utf-8"))


def actualizar(ctx, cambiar):
    """cargar → cambiar(d) → guardar, todo bajo el mismo candado. Solo escribe si algo ha cambiado."""
    with ctx.candado_datos:
        d = _cargar(ctx)
        base = json.dumps(d, sort_keys=True)
        consolidar(d, ctx.ahora())
        resultado = cambiar(d)
        if json.dumps(d, sort_keys=True) != base:
            guardar(ctx, d)
        return resultado


# ---------------------------------------------------------------- hábitos

def _estadisticas_evitar(h, hoy):
    """Hábito a eliminar: «dias» son los días en que se hizo. Racha = días seguidos sin hacerlo (hoy incluido)."""
    dias = sorted(x for x in h["dias"] if x <= hoy.isoformat())
    hecho = hoy.isoformat() in dias
    inicio = _fecha(h.get("desde"))
    inicio = date.fromisoformat(inicio) if inicio else None
    if dias:
        tras = date.fromisoformat(dias[-1]) + timedelta(days=1)
        inicio = max(inicio, tras) if inicio else tras
    racha = 0 if hecho or inicio is None or inicio > hoy else (hoy - inicio).days + 1
    caidas = set(dias)
    validos = [hoy - timedelta(days=i) for i in range(30)]
    mes = sum(1 for x in validos if x.isoformat() not in caidas and (h.get("desde") or "") <= x.isoformat())
    return {"racha": racha, "hoy": hecho, "mes": mes}


def estadisticas(h, hoy):
    """Racha (días seguidos hasta hoy, o hasta ayer si hoy aún no), si hoy está hecho y cuántos de los últimos 30 días."""
    if h.get("tipo") == "evitar":
        return _estadisticas_evitar(h, hoy)
    dias = set(h["dias"])
    hecho = hoy.isoformat() in dias
    d, racha = (hoy if hecho else hoy - timedelta(days=1)), 0
    while d.isoformat() in dias:
        racha += 1
        d -= timedelta(days=1)
    mes = sum(1 for i in range(30) if (hoy - timedelta(days=i)).isoformat() in dias)
    return {"racha": racha, "hoy": hecho, "mes": mes}


def _habito(d, hid):
    h = None
    if isinstance(hid, (int, str)) and not isinstance(hid, bool):
        h = next((x for x in d["habitos"] if str(x["id"]) == str(hid)), None)
    if h is None:
        raise ValueError("Ese hábito no existe.")
    return h


def habito_marcar(ctx, hid, hecho):
    """Marca o desmarca el hábito de hoy. Repetirlo no cambia nada."""
    if not isinstance(hecho, bool):
        raise ValueError("«hecho» tiene que ser verdadero o falso.")

    def cambiar(d):
        h = _habito(d, hid)
        dias = set(h["dias"])
        (dias.add if hecho else dias.discard)(ctx.hoy().isoformat())
        h["dias"] = sorted(dias)[-MAX_DIAS:]
        return dict(h, **estadisticas(h, ctx.hoy()))
    return actualizar(ctx, cambiar)


def habito_nuevo(ctx, nombre, area=None, tipo="hacer"):
    """Hábito nuevo; «evitar» es uno que se quiere eliminar (se marca el día que se hace y la racha cuenta días sin él)."""
    n = _pedir_texto(nombre, 80, "el hábito")
    ar = _pedir_area(area, "personal")
    if tipo not in ("hacer", "evitar"):
        raise ValueError("El tipo tiene que ser «hacer» o «evitar».")

    def cambiar(d):
        if len(d["habitos"]) >= MAX_HABITOS:
            raise ValueError("Hay demasiados hábitos: borra alguno.")
        if any(x["n"].lower() == n.lower() for x in d["habitos"]):
            raise ValueError("Ya hay un hábito con ese nombre.")
        h = {"id": max([int(x["id"]) for x in d["habitos"] if str(x["id"]).isdigit()] or [0]) + 1, "n": n, "ar": ar, "dias": []}
        if tipo == "evitar":
            h.update(tipo="evitar", desde=ctx.hoy().isoformat())
        d["habitos"].append(h)
        return dict(h, **estadisticas(h, ctx.hoy()))
    return actualizar(ctx, cambiar)


def habito_borrar(ctx, hid):
    def cambiar(d):
        h = _habito(d, hid)
        if h.get("entreno"):
            raise ValueError("El entreno no se borra: cuenta en la puntuación.")
        d["habitos"].remove(h)
        return {"id": h["id"]}
    return actualizar(ctx, cambiar)


# ---------------------------------------------------------------- objetivos anuales y largo plazo por área

def _pedir_numero(v, que, cero=True):
    n = _numero(v)
    if n is None or (not cero and n == 0):
        raise ValueError("%s tiene que ser un número%s." % (que, " mayor que 0" if not cero else " de 0 en adelante"))
    return n


def area_objetivos(ctx, area, largo, objetivos):
    """Sustituye el «largo plazo» y los objetivos a 12 meses de un área (hasta 5, con actual / meta y unidad)."""
    ar = _pedir_area(area, None)
    if ar is None:
        raise ValueError("Falta el área.")
    lp = _limpio(largo) if largo is not None else ""
    if len(lp) > MAX_LARGO:
        raise ValueError("El largo plazo, como mucho %d caracteres." % MAX_LARGO)
    if not isinstance(objetivos, list) or len(objetivos) > MAX_OBJETIVOS:
        raise ValueError("Hasta %d objetivos por área." % MAX_OBJETIVOS)
    lista = []
    for o in objetivos:
        if not isinstance(o, dict):
            raise ValueError("Cada objetivo es {texto, actual, meta, unidad}.")
        lista.append({"texto": _pedir_texto(o.get("texto"), MAX_OBJ_TEXTO, "el objetivo"),
                      "actual": _pedir_numero(o.get("actual", 0), "«actual»"),
                      "meta": _pedir_numero(o.get("meta"), "La meta", cero=False),
                      "unidad": _pedir_texto(o.get("unidad"), MAX_OBJ_UNIDAD, "") if _limpio(o.get("unidad")) else ""})

    def cambiar(d):
        a = next(x for x in d["areas"] if x["id"] == ar)
        a["largo"], a["objetivos"] = lp, _objetivos(lista)
        return copy.deepcopy(a)
    return actualizar(ctx, cambiar)


def objetivo_avance(ctx, area, indice, actual):
    """Cambia solo el valor actual de un objetivo."""
    ar = _pedir_area(area, None)
    v = _pedir_numero(actual, "«actual»")
    if isinstance(indice, bool) or not isinstance(indice, int):
        raise ValueError("Ese objetivo no existe.")

    def cambiar(d):
        a = next((x for x in d["areas"] if x["id"] == ar), None)
        if a is None or not 0 <= indice < len(a["objetivos"]):
            raise ValueError("Ese objetivo no existe.")
        o = a["objetivos"][indice]
        o["actual"] = min(v, o["meta"] * 10)
        return dict(o)
    return actualizar(ctx, cambiar)


# ---------------------------------------------------------------- apuntes

def nota_nueva(ctx, texto, area=None):
    t = _pedir_texto(texto, MAX_NOTA, "la nota")
    ar = _pedir_area(area, "personal")

    def cambiar(d):
        if len(d["notas"]) >= MAX_ELEMENTOS:
            raise ValueError("Hay demasiados apuntes: borra alguno.")
        ahora = ctx.ahora()
        n = {"id": _id_nuevo("n", {x["id"] for x in d["notas"]}, ahora), "t": t, "ar": ar, "c": ahora.strftime(FMT_NOTA)}
        d["notas"].append(n)
        return dict(n)
    return actualizar(ctx, cambiar)


def nota_borrar(ctx, nid):
    if not isinstance(nid, str) or not nid:
        raise ValueError("Falta el identificador del apunte.")

    def cambiar(d):
        antes = len(d["notas"])
        d["notas"] = [n for n in d["notas"] if n["id"] != nid]
        return len(d["notas"]) < antes
    return actualizar(ctx, cambiar)


# ---------------------------------------------------------------- foco de la semana (método NorthPlanner)

MAX_FOCO_SEMANA, MAX_FOCO_FRASE = 3, 140


def semana_de(dia):
    a, n, _ = dia.isocalendar()
    return "%d-W%02d" % (a, n)


def foco_semana(d, hoy):
    """{semana, items, anterior}: lo de esta semana y, si aún no hay, lo de la anterior como referencia."""
    f = d.get("foco_semana") if isinstance(d.get("foco_semana"), dict) else {}
    items = [x for x in f.get("items", []) if isinstance(x, str) and x.strip()][:MAX_FOCO_SEMANA] if isinstance(f.get("items"), list) else []
    actual, pasada = semana_de(hoy), semana_de(hoy - timedelta(days=7))
    return {"semana": actual, "items": items if f.get("semana") == actual else [],
            "anterior": items if f.get("semana") == pasada else []}


def foco_semana_guardar(ctx, items):
    """De 0 a 3 frases para la semana en curso (una lista vacía lo borra)."""
    if not isinstance(items, list) or len(items) > MAX_FOCO_SEMANA or not all(isinstance(x, str) for x in items):
        raise ValueError("El foco de la semana son hasta 3 frases.")
    limpias = [" ".join(x.split()) for x in items if x.strip()]
    if any(len(x) > MAX_FOCO_FRASE for x in limpias):
        raise ValueError("Cada frase del foco, como mucho %d caracteres." % MAX_FOCO_FRASE)
    semana = semana_de(ctx.hoy())

    def cambiar(d):
        d["foco_semana"] = {"semana": semana, "items": limpias}
        return foco_semana(d, ctx.hoy())
    return actualizar(ctx, cambiar)


# ---------------------------------------------------------------- rueda de equilibrio (autoevaluación semanal 1-10)

AREAS_RUEDA = tuple(a for a in AREAS if a != "finanzas")       # Finanzas sale en la rueda, pero solo de lectura (aparcada)
MAX_SEMANAS_RUEDA, HIST_RUEDA = 104, 12


def _rueda(v):
    """{semana: {área: 1..10}} limpio, con las últimas 104 semanas."""
    out = {}
    for sem, puntos in (v.items() if isinstance(v, dict) else []):
        if not (isinstance(sem, str) and re.match(r"^\d{4}-W\d{2}$", sem) and isinstance(puntos, dict)):
            continue
        p = {a: _entero(puntos.get(a), 1, 10, 0) for a in AREAS_RUEDA}
        p = {a: n for a, n in p.items() if n}
        if p:
            out[sem] = p
    return dict(sorted(out.items())[-MAX_SEMANAS_RUEDA:])


def equilibrio(d, hoy):
    """{semana, actual, anterior, historico: [{semana, media}]} para la revisión semanal."""
    r = _rueda(d.get("equilibrio"))
    actual, pasada = semana_de(hoy), semana_de(hoy - timedelta(days=7))
    hist = [{"semana": k, "media": round(sum(v.values()) / float(len(v)), 1)} for k, v in r.items()][-HIST_RUEDA:]
    return {"semana": actual, "actual": r.get(actual, {}), "anterior": r.get(pasada, {}), "historico": hist,
            "areas": list(AREAS_RUEDA)}


def equilibrio_guardar(ctx, puntos):
    """Autoevaluación de 1 a 10 de las áreas (sin Finanzas) para la semana en curso. Un {} la borra."""
    if not isinstance(puntos, dict) or any(k not in AREAS_RUEDA for k in puntos):
        raise ValueError("Puntúa solo las áreas: %s." % ", ".join(AREAS_RUEDA))
    for v in puntos.values():
        if isinstance(v, bool) or not isinstance(v, int) or not 1 <= v <= 10:
            raise ValueError("Cada área se puntúa con un entero del 1 al 10.")
    semana = semana_de(ctx.hoy())

    def cambiar(d):
        r = _rueda(d.get("equilibrio"))
        if puntos:
            r[semana] = dict(puntos)
        else:
            r.pop(semana, None)
        d["equilibrio"] = _rueda(r)
        return equilibrio(d, ctx.hoy())
    return actualizar(ctx, cambiar)


# ---------------------------------------------------------------- bloques de tiempo (vista Día; solo en estado.json, nunca en un calendario)

MAX_BLOQUES, DIAS_BLOQUES = 500, 60


def _min_de(hhmm):
    return int(hhmm[:2]) * 60 + int(hhmm[3:])


def _hhmm(m):
    return "%02d:%02d" % divmod(m, 60)


def _bloques(v, hoy=None):
    out, vistos = [], set()
    for b in v if isinstance(v, list) else []:
        if not isinstance(b, dict):
            continue
        f, ini, fin = _fecha(b.get("fecha")), b.get("ini"), b.get("fin")
        texto = _texto(b.get("texto"), MAX_TEXTO)
        if not (f and texto and isinstance(ini, str) and isinstance(fin, str) and RE_HORA.match(ini) and RE_HORA.match(fin)
                and ini < fin and isinstance(b.get("id"), str) and b["id"] not in vistos):
            continue
        if hoy is not None and f < (hoy - timedelta(days=DIAS_BLOQUES)).isoformat():
            continue
        vistos.add(b["id"])
        x = {"id": b["id"], "fecha": f, "ini": ini, "fin": fin, "texto": texto, "ar": _en(b.get("ar"), AREAS, "personal")}
        if isinstance(b.get("tarea"), str) and b["tarea"]:
            x["tarea"] = b["tarea"][:120]
        out.append(x)
    out.sort(key=lambda x: (x["fecha"], x["ini"]))
    return out[-MAX_BLOQUES:]


def bloques(d, ahora):
    """{lista: bloques de ayer a 13 días vista, activo: el que está en curso ahora (con «restante» en segundos) o None}."""
    hoy = ahora.date()
    desde, hasta = (hoy - timedelta(days=1)).isoformat(), (hoy + timedelta(days=13)).isoformat()
    lista = [b for b in _bloques(d.get("bloques")) if desde <= b["fecha"] <= hasta]
    ya = ahora.hour * 60 + ahora.minute
    activo = next((dict(b) for b in lista if b["fecha"] == hoy.isoformat() and _min_de(b["ini"]) <= ya < _min_de(b["fin"])), None)
    if activo:
        activo["restante"] = (_min_de(activo["fin"]) - ya) * 60 - ahora.second
    return {"lista": lista, "activo": activo}


def bloque_nuevo(ctx, fecha, ini, minutos, texto, area=None, tarea=None):
    """Reserva una franja para una tarea. Solo se guarda aquí: no toca ningún calendario."""
    f = _pedir_fecha(fecha)
    if not f:
        raise ValueError("Falta la fecha.")
    if not isinstance(ini, str) or not RE_HORA.match(ini):
        raise ValueError("La hora tiene que ser hh:mm.")
    m = _pedir_minutos(minutos, 30, 240)
    if _min_de(ini) + m > 24 * 60:
        raise ValueError("El bloque no puede pasar de medianoche.")
    t = _pedir_texto(texto, MAX_TEXTO, "qué vas a hacer")
    ar = _pedir_area(area, "personal")
    fin = _hhmm(_min_de(ini) + m)

    def cambiar(d):
        lista = _bloques(d.get("bloques"), ctx.hoy())
        if any(b["fecha"] == f and b["ini"] < fin and ini < b["fin"] for b in lista):
            raise ValueError("Ya hay un bloque en esa franja.")
        b = {"id": _id_nuevo("b-", {x["id"] for x in lista}, ctx.ahora()), "fecha": f, "ini": ini, "fin": fin, "texto": t, "ar": ar}
        if isinstance(tarea, str) and tarea:
            b["tarea"] = tarea[:120]
        lista.append(b)
        d["bloques"] = _bloques(lista)
        return b
    return actualizar(ctx, cambiar)


def bloque_borrar(ctx, bid):
    def cambiar(d):
        lista = _bloques(d.get("bloques"))
        if not isinstance(bid, str) or not any(b["id"] == bid for b in lista):
            raise ValueError("Ese bloque no existe.")
        d["bloques"] = [b for b in lista if b["id"] != bid]
        return {"id": bid}
    return actualizar(ctx, cambiar)


# ---------------------------------------------------------------- empezar de cero (ocultar lo vencido antiguo, sin borrar nada)

def corte(d):
    """Fecha (aaaa-mm-dd) desde la que se empezó de cero: lo pendiente con fecha anterior no se enseña. "" si no hay."""
    c = d.get("empezar_de_cero")
    return (_fecha(c.get("fecha")) or "") if isinstance(c, dict) else ""


def empezar_de_cero(ctx, deshacer=False):
    """Oculta las tareas pendientes vencidas (de las bóvedas y propias) sin tocar ningún fichero ni borrar nada.
    Con deshacer=True vuelven a verse todas."""
    if not isinstance(deshacer, bool):
        raise ValueError("«deshacer» tiene que ser verdadero o falso.")

    def cambiar(d):
        if deshacer:
            d.pop("empezar_de_cero", None)
        else:
            d["empezar_de_cero"] = {"fecha": ctx.hoy().isoformat(), "hecho": ctx.ahora().strftime(FMT_MOMENTO)}
        return corte(d)
    return actualizar(ctx, cambiar)


# ---------------------------------------------------------------- tareas propias (las que no están en ninguna nota)

def tarea_nueva(ctx, texto, area=None, minutos=None, due=None, origen=None, voz=False, prioridad=None, energia=None):
    nombre = _pedir_texto(texto, MAX_TEXTO, "la tarea")
    en = _pedir_energia(energia)
    pri = _pedir_prioridad(prioridad)
    ar = _pedir_area(area, "personal")
    m = _pedir_minutos(minutos, 25, TAREA_MAX)
    f = _pedir_fecha(due)
    p = _texto(origen, 60, "BISHOP")
    if not isinstance(voz, bool):
        raise ValueError("«voz» tiene que ser verdadero o falso.")

    def cambiar(d):
        if len(d["tareas"]) >= MAX_ELEMENTOS:
            raise ValueError("Hay demasiadas tareas propias: borra alguna hecha.")
        ahora = ctx.ahora()
        t = {"id": _id_nuevo("u-", {x["id"] for x in d["tareas"]}, ahora), "x": nombre, "p": p, "ar": ar, "min": m, "due": f,
             "hecha": False, "hecha_en": "", "voz": voz, "creada": ahora.date().isoformat(), "prioridad": pri}
        if en:
            t["energia"] = en
        d["tareas"].append(t)
        return dict(t)
    return actualizar(ctx, cambiar)


def tarea_prioridad(ctx, tid, prioridad):
    pri = _pedir_prioridad(prioridad)

    def cambiar(d):
        t = next((x for x in d["tareas"] if x["id"] == tid), None) if isinstance(tid, str) else None
        if t is None:
            raise ValueError("Esa tarea no existe.")
        t["prioridad"] = pri
        return dict(t)
    return actualizar(ctx, cambiar)


def tarea_energia(ctx, tid, energia):
    """Energía que pide una tarea propia: baja, media, alta o "" (sin indicar)."""
    en = _pedir_energia(energia)

    def cambiar(d):
        t = next((x for x in d["tareas"] if x["id"] == tid), None) if isinstance(tid, str) else None
        if t is None:
            raise ValueError("Esa tarea no existe.")
        if en:
            t["energia"] = en
        else:
            t.pop("energia", None)
        return dict(t)
    return actualizar(ctx, cambiar)


def energia_hoy(d, hoy):
    """La energía que dijiste tener hoy, o "" si aún no la has dicho."""
    e = d.get("energia_hoy")
    return e["nivel"] if isinstance(e, dict) and e.get("fecha") == hoy.isoformat() and e.get("nivel") in ENERGIAS else ""


def energia_hoy_guardar(ctx, nivel):
    en = _pedir_energia(nivel)

    def cambiar(d):
        if en:
            d["energia_hoy"] = {"fecha": ctx.hoy().isoformat(), "nivel": en}
        else:
            d.pop("energia_hoy", None)
        return en
    return actualizar(ctx, cambiar)


def tarea_hecha(ctx, tid, hecha):
    if not isinstance(hecha, bool):
        raise ValueError("«hecha» tiene que ser verdadero o falso.")

    def cambiar(d):
        t = next((x for x in d["tareas"] if x["id"] == tid), None) if isinstance(tid, str) else None
        if t is None:
            raise ValueError("Esa tarea no existe.")
        if t["hecha"] != hecha:
            t["hecha"], t["hecha_en"] = hecha, (ctx.hoy().isoformat() if hecha else "")
        return dict(t)
    return actualizar(ctx, cambiar)


# ---------------------------------------------------------------- foco

def restante(a, ahora):
    """Segundos que le quedan a la sesión en marcha."""
    return max(0, int((datetime.strptime(a["fin"], FMT_MOMENTO) - ahora).total_seconds()))


def foco_iniciar(ctx, texto=None, area=None, minutos=None, origen="panel", chat=None):
    t = _limpio(texto)[:MAX_TEXTO] or "Sesión libre"
    ar = _pedir_area(area, AREAS[0])
    m = _pedir_minutos(minutos, 25, FOCO_MAX)
    o = _texto(origen, 20, "panel")
    if chat is not None and _chat(chat) is None:
        raise ValueError("«chat» tiene que ser un número entero.")

    def cambiar(d):
        if d["foco"]["activo"]:
            raise ValueError("Ya hay una sesión de foco en marcha. Para la actual antes de empezar otra.")
        ini = ctx.ahora().replace(microsecond=0)
        a = {"t": t, "ar": ar, "min": m, "ini": ini.strftime(FMT_MOMENTO),
             "fin": (ini + timedelta(minutes=m)).strftime(FMT_MOMENTO), "origen": o}
        if chat is not None:
            a["chat"] = chat
        d["foco"]["activo"] = a
        return dict(a)
    return actualizar(ctx, cambiar)


def foco_cerrar(ctx, completa=True):
    """Termina la sesión en marcha: completa la anota en el historial con los minutos que de verdad llevaba (sin pasar de
    los previstos; si no llegó a medio minuto no se anota nada); si no es completa, se descarta. Sin sesión no hace nada."""
    if not isinstance(completa, bool):
        raise ValueError("«completa» tiene que ser verdadero o falso.")

    def cambiar(d):
        a = d["foco"]["activo"]
        if not a:
            return None
        d["foco"]["activo"] = None
        if not completa:
            return None
        ahora = ctx.ahora()
        llevaba = int((ahora - datetime.strptime(a["ini"], FMT_MOMENTO)).total_seconds() / 60.0 + 0.5)
        minutos = min(a["min"], llevaba)
        return _cerrar_sesion(d, a, ahora, minutos) if minutos >= 1 else None
    return actualizar(ctx, cambiar)


def clave_sesion(s):
    return s["fecha"] + "T" + s["h"]


def foco_por_avisar(ctx):
    """Sesiones terminadas hace poco de las que aún no se ha avisado (el bot de Telegram las anuncia)."""
    d = cargar(ctx)
    corte = ctx.ahora() - timedelta(minutes=VENTANA_AVISO)
    out = []
    for s in d["foco"]["hist"]:
        fin = _momento(clave_sesion(s))
        if not s.get("avisado") and fin is not None and corte <= fin <= ctx.ahora():
            out.append(dict(s))
    return out


def foco_avisado(ctx, claves):
    claves = set(claves)

    def cambiar(d):
        for s in d["foco"]["hist"]:
            if clave_sesion(s) in claves:
                s["avisado"] = True
    return actualizar(ctx, cambiar)
