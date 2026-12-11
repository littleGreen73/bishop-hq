"""La pantalla principal de BISHOP: junta lo que se lee de las bóvedas (estado) con lo propio (datos).

modelo() devuelve el JSON que pinta index.html. Leer no escribe nada y no toca la caché de estado().
"""
import copy
import re
from datetime import date, timedelta

from . import capsula, datos, desglose, diario, enrutador, ligeros, registro, personas, recursos, trimestral, vencimientos
from .estado import estado_cache
from .md import fecha_de
from .tareas import RE_SELLO

LUN_DOM = ("lun", "mar", "mié", "jue", "vie", "sáb", "dom")
MESES = ("ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic")
MINUTOS = 25                    # lo que se supone que dura una tarea que no trae estimación
DIAS_FOCO_PREVIO = 13           # días anteriores a hoy que dibuja la gráfica de foco
DIAS_ESTANCADO = 7              # días sin cambios para dar un proyecto por estancado (la pantalla usa el mismo umbral)
RE_ETIQUETA = re.compile(r"(?:^|\s)#([\w\-/]+)")
RE_ID_FACTORIA = re.compile(r"^[A-Z]+-\d+$")
ALIAS_AREA = {"clientes": "cliente"}
TIPO_AREA = (("client", "cliente"), ("salud", "salud"), ("entren", "salud"), ("estudio", "estudio"), ("formaci", "estudio"),
             ("curso", "estudio"), ("finanz", "finanzas"), ("financ", "finanzas"), ("personal", "personal"))
ORDEN_COL = {"v": 0, "h": 1, "s": 2, "a": 3}
ESTADO_FACTORIA = {"b": "bloqueada", "e": "en espera", "p": "pendiente"}


def _corta(d):
    return "%d %s" % (d.day, MESES[d.month - 1])


def _plural(n, uno, varios):
    return "%d %s" % (n, uno if n == 1 else varios)


def _entero(v):
    return v if isinstance(v, int) and not isinstance(v, bool) else 0


def area_de_tipo(tipo):
    """Área que le toca a un proyecto según el «Tipo» de su STATUS: la primera palabra clave que empieza una palabra del texto."""
    t = str(tipo or "").lower()
    for raiz, area in TIPO_AREA:
        if re.search(r"\b" + raiz, t):
            return area
    return "trabajo"


def _alias(nombre):
    n = nombre.lower()
    return ALIAS_AREA.get(n, n)


def _origen(archivo, proyectos):
    """Nombre con el que se enseña de dónde sale una casilla: el proyecto, la carpeta o el nombre del archivo."""
    partes = archivo.split("/")
    p = proyectos.get(partes[0])
    if p:
        return p["n"]
    nombre = partes[1] if len(partes) > 2 else partes[-1].rsplit(".", 1)[0]
    return nombre.replace("-", " ").replace("_", " ").capitalize()


def _area_casilla(texto, archivo, proyectos):
    """Etiqueta con el nombre de un área, carpeta con ese nombre, área del proyecto de la bóveda; si no, personal."""
    for m in RE_ETIQUETA.finditer(texto or ""):
        if _alias(m.group(1)) in datos.AREAS:
            return _alias(m.group(1))
    partes = archivo.split("/")
    for carpeta in partes[1:-1]:
        if _alias(carpeta) in datos.AREAS:
            return _alias(carpeta)
    p = proyectos.get(partes[0])
    return area_de_tipo(p["a"]) if p else "personal"


# ---------------------------------------------------------------- tareas

def _columna(due, hoy, domingo):
    if due is None:
        return "a"
    if due < hoy:
        return "v"
    if due == hoy:
        return "h"
    return "s" if due <= domingo else "a"


def _etiqueta(col, due):
    if due is None:
        return "—"
    if col == "h":
        return "hoy"
    return LUN_DOM[due.weekday()] if col == "s" else _corta(due)


def _hecha_en(texto):
    m = RE_SELLO.search(texto or "")
    return fecha_de(m[0]) if m else None


def _visible(hecha, hecha_en, hoy):
    """Lo hecho antes de hoy ya no se enseña; lo de hoy se queda para poder deshacerlo."""
    return not hecha or (hecha_en is not None and hecha_en >= hoy)


def _tareas(e, d, hoy, proyectos):
    """(tareas para la pantalla, las tuyas para puntuar los días, ids de las hechas hoy).
    Tras «Empezar de cero», lo pendiente con fecha anterior al corte no sale (sigue en su nota o en estado.json)."""
    domingo = hoy + timedelta(days=6 - hoy.weekday())
    filas, mias, n = [], [], 0
    cor = datos.corte(d)
    oculta = lambda due, hecha: bool(cor) and not hecha and bool(due) and due < cor
    for t in e["tareas"]:
        if t.get("nota"):
            continue
        due, hecha_en = fecha_de(t["due"]), None
        if t["hecha"]:
            hecha_en = _hecha_en(t.get("texto"))
        pri = t.get("pri", 2)
        mias.append({"x": t["x"], "due": due, "hecha_en": hecha_en, "pri": pri,
                     "ar": _area_casilla(t.get("texto"), t["archivo"], proyectos)})
        if _visible(t["hecha"], hecha_en, hoy) and not oculta(t["due"], t["hecha"]):
            col = _columna(due, hoy, domingo)
            filas.append(((ORDEN_COL[col], pri, t["due"], 0, n), {
                "id": t["id"], "x": t["x"], "p": _origen(t["archivo"], proyectos), "d": _etiqueta(col, due), "col": col,
                "ar": _area_casilla(t.get("texto"), t["archivo"], proyectos), "min": t.get("dur") or MINUTOS, "voz": bool(t["voz"]),
                "due": t["due"], "hecha": bool(t["hecha"]), "archivo": t["archivo"], "linea": t["linea"], "texto": t["texto"],
                "pri": pri}))
            if t.get("en"):
                filas[-1][1]["en"] = t["en"]
        n += 1
    for t in d["tareas"]:
        due = fecha_de(t["due"]) if t["due"] else None
        hecha_en = fecha_de(t["hecha_en"]) if t["hecha"] and t["hecha_en"] else None
        mias.append({"x": t["x"], "due": due, "hecha_en": hecha_en, "ar": t["ar"], "pri": t["prioridad"]})
        if _visible(t["hecha"], hecha_en, hoy) and not oculta(t["due"], t["hecha"]):
            col = _columna(due, hoy, domingo)
            filas.append(((ORDEN_COL[col], t["prioridad"], t["due"] or "9999", 1, n), {
                "id": t["id"], "x": t["x"], "p": t["p"], "d": _etiqueta(col, due), "col": col, "ar": t["ar"], "min": t["min"],
                "voz": t["voz"], "due": t["due"], "hecha": t["hecha"], "propia": True, "pri": t["prioridad"]}))
            if t.get("energia"):
                filas[-1][1]["en"] = t["energia"]
        n += 1
    vistos = {}
    for t in e["tareas"]:
        if not t.get("nota") or t["col"] == "d":
            continue
        base = "%s#%s" % (t.get("archivo", ""), t.get("id", ""))
        vistos[base] = vistos.get(base, 0) + 1
        uid = base if vistos[base] == 1 else "%s~%d" % (base, vistos[base])
        item = {"id": uid, "x": t["x"], "p": t["p"], "col": "a", "ar": area_de_tipo(t.get("a")), "min": MINUTOS, "voz": False,
                "due": "", "hecha": False, "ro": True, "est": ESTADO_FACTORIA[t["col"]], "archivo": t.get("archivo", ""), "pri": 3}
        item["d"] = item["est"] if t["col"] != "p" else (t["id"] if RE_ID_FACTORIA.match(t["id"]) else "—")
        if t["col"] != "p" and t.get("motivo"):
            item["motivo"] = t["motivo"]
        filas.append(((ORDEN_COL["a"], 9, "9999", 2, n), item))      # las de la factoría, al final de «Algún día»
        n += 1
    filas.sort(key=lambda f: f[0])
    tareas = [f[1] for f in filas]
    hechas_hoy = [t["id"] for t in tareas if t["hecha"] and not t.get("ro")]
    return tareas, mias, hechas_hoy


def _empezar_de_cero(e, d):
    """{fecha del corte o "", cuántas pendientes quedan ocultas por él}."""
    cor = datos.corte(d)
    if not cor:
        return {"fecha": "", "ocultas": 0}
    n = sum(1 for t in e["tareas"] if not t.get("nota") and not t["hecha"] and t["due"] and t["due"] < cor)
    n += sum(1 for t in d["tareas"] if not t["hecha"] and t["due"] and t["due"] < cor)
    return {"fecha": cor, "ocultas": n}


def _motivo(t):
    critica = "Es de prioridad 1. " if t.get("pri") == 1 else ""
    if t.get("min", 25) <= MIN_DESPEJAR and t["col"] != "v":
        return critica + "Se hace en %d min: despéjala ya." % t["min"]
    if t["col"] == "v":
        return critica + "Está vencida desde el %s. Quitártela ahora libera el resto del día." % t["d"]
    return critica + ("Es para hoy y es lo siguiente de tu plan." if not critica else "Es para hoy.")


NIVEL_ENERGIA = {"baja": 1, "media": 2, "alta": 3}
MIN_DESPEJAR = 3        # lo que se hace en 3 minutos o menos va antes («despejar»)


def _orden_ahora(t, energia):
    """Clave de «¿Qué hago ahora?»: prioridad 1 → lo que no pide más energía de la que tienes hoy → vencidas → ≤ 3 min → resto."""
    pide = NIVEL_ENERGIA.get(t.get("en"), 0)
    return (t.get("pri", 2) != 1, bool(energia) and pide > NIVEL_ENERGIA.get(energia, 3), t["col"] != "v", t.get("min", 25) > MIN_DESPEJAR)


def _ahora(tareas, energia=""):
    """La siguiente acción: antes las de prioridad 1; luego lo que encaja con la energía de hoy; lo vencido (lo más antiguo
    primero), lo de 3 minutos o menos y luego lo de hoy."""
    pend = [t for t in tareas if not t["hecha"] and not t.get("ro") and t["col"] in ("v", "h")]
    cola = sorted([t for t in pend if t["col"] == "v"] + [t for t in pend if t["col"] == "h"], key=lambda t: _orden_ahora(t, energia))
    if not cola:
        return {"tarea": None, "pendientes": 0,
                "motivo": "Nada pendiente para hoy. Buen momento para avanzar en la factoría o revisar Decidir."}
    return {"tarea": dict(cola[0]), "pendientes": len(cola), "motivo": _motivo(cola[0])}


# ---------------------------------------------------------------- hábitos, foco y puntuación

def _habitos(d, hoy):
    out = []
    for h in d["habitos"]:
        item = {"id": h["id"], "n": h["n"], "ar": h["ar"]}
        item.update(datos.estadisticas(h, hoy))
        if h.get("entreno"):
            item["entreno"] = True
        if "meta_semana" in h:
            item["meta_semana"] = h["meta_semana"]
        if h.get("tipo") == "evitar":
            item["tipo"] = "evitar"
        out.append(item)
    return out


def _foco_por_dia(d):
    """{aaaa-mm-dd: [minutos, sesiones]} de las sesiones de foco terminadas."""
    por_dia = {}
    for s in d["foco"]["hist"]:
        m = por_dia.setdefault(s["fecha"], [0, 0])
        m[0] += s["min"]
        m[1] += 1
    return por_dia


EXTRA_CRITICA = 2      # una tarea de prioridad 1 cerrada suma un poco más (decidido: «extra pequeño»)


def _puntos(hechas, minutos, habitos, entreno, criticas=0):
    """Las cuatro partes de la puntuación del día: tareas (40), foco (30), hábitos (20) y entreno (10)."""
    return (min(40, 8 * hechas + EXTRA_CRITICA * criticas), min(30, int(minutos / 3.0 + 0.5)), min(20, 4 * habitos),
            10 if entreno else 0)


def _dia(dia, mias, por_dia, d):
    iso = dia.isoformat()
    hechos = [h for h in d["habitos"] if iso in h["dias"] and h.get("tipo") != "evitar"]
    cerradas = [r for r in mias if r["hecha_en"] == dia]
    return _puntos(len(cerradas), por_dia.get(iso, [0, 0])[0], len(hechos), any(h.get("entreno") for h in hechos),
                   sum(1 for r in cerradas if r.get("pri") == 1))


def _previstas(mias, dia):
    return sum(1 for r in mias if r["hecha_en"] == dia or (r["due"] == dia and not (r["hecha_en"] and r["hecha_en"] < dia)))


def _constancia_detalle(mias, d, hoy):
    inicio = hoy - timedelta(days=hoy.weekday() + 15 * 7)
    por_dia = {}

    def actividad(dia):
        if not inicio <= dia <= hoy:
            return None
        return por_dia.setdefault(dia.isoformat(), {"trabajo": 0, "personal": 0, "tareas": 0, "entrenos": 0, "foco": 0})

    for tarea in mias:
        dia = tarea["hecha_en"]
        item = actividad(dia) if dia else None
        if item is not None:
            item["tareas"] += 1
            item["trabajo" if tarea.get("ar") in ("trabajo", "cliente") else "personal"] += 1

    for habito in (h for h in d["habitos"] if h.get("tipo") != "evitar"):
        destino = "entrenos" if habito.get("entreno") else "trabajo" if habito.get("ar") in ("trabajo", "cliente") else "personal"
        for fecha in habito["dias"]:
            dia = fecha_de(fecha)
            item = actividad(dia) if dia else None
            if item is not None:
                item[destino] += 1

    for fecha, (minutos, _) in _foco_por_dia(d).items():
        dia = fecha_de(fecha)
        item = actividad(dia) if dia else None
        if item is not None:
            item["foco"] += minutos

    total = 16 * 7
    return [por_dia.get((inicio + timedelta(days=i)).isoformat(),
                        {"trabajo": 0, "personal": 0, "tareas": 0, "entrenos": 0, "foco": 0})
            for i in range(total)]


def _semana(e, d, hoy, mias):
    lunes = hoy - timedelta(days=hoy.weekday())
    cerrados = [lunes + timedelta(days=i) for i in range(hoy.weekday())]
    por_dia = _foco_por_dia(d)
    entreno = next((h for h in d["habitos"] if h.get("entreno")), None)
    meta = entreno.get("meta_semana", datos.META_ENTRENOS) if entreno else datos.META_ENTRENOS
    entrenos = sum(1 for x in cerrados if entreno and x.isoformat() in entreno["dias"])
    previa = [lunes - timedelta(days=7 - i) for i in range(7)]
    esta = [x for x in mias if x["hecha_en"] and lunes <= x["hecha_en"] <= hoy]
    factoria = [t["x"] for t in e["tareas"] if t.get("nota") and t["col"] == "d" and (fecha_de(t.get("fecha")) or hoy) >= lunes]
    atascado = list(e["semana"]["atascado"])
    atascadas = 0 if atascado == ["Nada atascado"] else len(atascado)
    bitacora = [x["t"] for p in e["proyectos"] for x in p["bitacora"] if (fecha_de(x["fecha"]) or date.min) >= lunes]
    propias = [x["x"] for x in sorted(esta, key=lambda x: x["hecha_en"], reverse=True)]
    cerradas = len(propias) + len(factoria)
    cerrado = (propias + factoria)[:8] + bitacora[:4]
    kpis = copy.deepcopy(e["semana"]["kpis"])
    kpis[0] = ["Tareas cerradas", str(cerradas), "esta semana"]
    return {
        "titulo": e["semana"]["titulo"], "kpis": kpis, "heat": list(e["semana"]["heat"]),
        "heat_detail": _constancia_detalle(mias, d, hoy),
        "scores": [sum(_dia(x, mias, por_dia, d)) for x in cerrados],
        "tareas_prev": [[_previstas(mias, x), sum(1 for r in mias if r["hecha_en"] == x)] for x in cerrados],
        "foco_prev": [por_dia.get((hoy - timedelta(days=DIAS_FOCO_PREVIO - i)).isoformat(), [0, 0])[0] for i in range(DIAS_FOCO_PREVIO)],
        "tareas_ant": sum(1 for r in mias if r["hecha_en"] in previa),
        "acum": {"foco_min": sum(por_dia.get(x.isoformat(), [0, 0])[0] for x in cerrados),
                 "sesiones": sum(por_dia.get(x.isoformat(), [0, 0])[1] for x in cerrados),
                 "entrenos": entrenos, "entrenos_meta": meta, "entrenos_faltan": max(0, meta - entrenos)},
        "resumen": {"titular": "%s · %s" % (_plural(cerradas, "tarea cerrada", "tareas cerradas"), _plural(atascadas, "atascada", "atascadas")),
                    "cerrado": cerrado or ["Nada cerrado todavía esta semana"],
                    "atascado": atascado, "aprendido": list(e["semana"]["aprendido"])}}


# ---------------------------------------------------------------- lo demás

def _proyectos(e, hoy):
    out = []
    for p in e["proyectos"]:
        fechas = [f for f in [fecha_de(p.get("hace", ""))] + [fecha_de(x.get("fecha", "")) for x in p.get("bitacora", [])] if f]
        dias = max(0, (hoy - max(fechas)).days) if fechas else 0
        hace = "sin fecha" if not fechas else "hoy" if dias == 0 else "ayer" if dias == 1 else "hace %d días" % dias
        out.append({"id": p["id"], "ar": area_de_tipo(p["a"]), "n": p["n"], "a": p["a"], "f": p["f"], "w": p["w"], "repo": p["repo"],
                    "b": p["b"], "c": p["c"], "hace": hace, "dias": dias, "sig": p["tareas"][0] if p["tareas"] else "",
                    "hitos": copy.deepcopy(p["hitos"]), "tareas": list(p["tareas"]), "adr": list(p["adr"])})
    return out


def estancado(p):
    """Un proyecto de los de modelo()['proyectos'] está estancado si no está en pausa y lleva días sin cambios."""
    return p["f"] not in ("Pausado", "Hecho") and p["dias"] >= DIAS_ESTANCADO


def _eventos(e, d, tareas):
    area_tarea = {}
    for t in tareas:
        if not t.get("ro") and not t["hecha"] and t["due"]:
            area_tarea.setdefault((t["due"], t["x"]), t["ar"])
    por_nombre = sorted(e["proyectos"], key=lambda p: -len(p["n"]))
    out = {}
    for dia, lista in e["eventos"].items():
        nuevos = []
        for titulo, hora, _ in lista:
            ar = "personal"
            if hora == "tarea":
                ar = area_tarea.get((dia, titulo), "personal")
            elif hora == "todo el día":
                ar = next((area_de_tipo(p["a"]) for p in por_nombre if titulo.startswith(p["n"] + " · fin de ")), "personal")
            nuevos.append([titulo, hora, ar])
        out[dia] = nuevos
    for t in tareas:
        if t.get("propia") and not t["hecha"] and t["due"]:
            out.setdefault(t["due"], []).append([t["x"], "tarea", t["ar"]])
    for dia, titulo, ar in vencimientos.eventos(d):
        out.setdefault(dia, []).append([titulo, "todo el día", ar])
    return out


def _hora_correo(m, hoy):
    fecha, hora = fecha_de(str(m.get("fecha", ""))), str(m.get("hora", ""))
    if fecha is None:
        return hora
    if fecha == hoy:
        return hora or "hoy"
    return "ayer" if fecha == hoy - timedelta(days=1) else _corta(fecha)


def _correo(e, hoy):
    c = e["correo"]
    items = [{"id": i + 1, "m": "v", "de": str(m.get("de", "")), "as": str(m.get("asunto", "")), "r": "", "h": _hora_correo(m, hoy),
              "hist": "", "b": ""} for i, m in enumerate(c["correos"])]
    return {"ok": c["ok"], "no_leidos": c["no_leidos"], "motivo": c["motivo"], "triado": False, "items": items}


def _stats(e, ctx, proyectos, hoy):
    emb, regs = e["conocimiento"]["embudo"], registro.leer(ctx)
    captado, pendientes, wiki = _entero(emb[0][1]), _entero(emb[1][1]), _entero(emb[2][1])
    descartado = len({r.get("archivo") for r in regs if r.get("accion") == "raw_descartado"})
    revisado = max(captado - pendientes, 0)
    util = max(revisado - descartado, 0)
    hoy_iso = hoy.isoformat()
    conocimiento = {"captado": captado, "revisado": revisado, "util": util, "wiki": wiki, "descartado": descartado,
                    "hoy": sum(1 for x in e["conocimiento"]["pendientes"] if str(x.get("fecha", ""))[:10] == hoy_iso),
                    "pendientes": pendientes, "prompts": len(e["biblia"]),
                    "repos": sum(1 for p in proyectos if p["repo"] not in ("", "—"))}
    return {"conocimiento": conocimiento,
            "bandeja": {"captados": captado, "utiles": util, "por_revisar": pendientes, "descartados": descartado}}


def _motores(ctx, e):
    """Los motores de estado() con lo del enrutador: el uso estimado de Claude y las filas de ChatGPT y Antigravity."""
    filas = copy.deepcopy(e["ia"]["motores"])
    try:
        u = {x["id"]: x for x in enrutador.uso(ctx)["proveedores"]}
    except Exception:                   # el registro de uso no se puede leer: se enseña lo de siempre
        return filas
    verde, apagado, aviso = "var(--ok)", "var(--mu)", "var(--warn)"

    def estado_de(x, listo_txt):
        if x["agotado_hasta"]:
            return "agotado hasta %s" % x["agotado_hasta"][11:16], aviso
        return (listo_txt, verde) if x["listo"] else ("sin conectar", apagado)
    out = []
    for f in filas:
        if f[0] == "Claude" and "claude" in u:
            c = u["claude"]
            if c["agotado_hasta"]:
                f = [f[0], "agotado hasta %s" % c["agotado_hasta"][11:16], f[2], aviso]
            f = [f[0], f[1], "%s · %d %% de 5 h" % (f[2], c["uso_pct"]), f[3]]
        out.append(f)
        if f[0] == "Claude":
            for pid, detalle in (("chatgpt", "codex exec"), ("antigravity", "agy -p")):
                x = u.get(pid)
                if x:
                    est, color = estado_de(x, "listo")
                    out.append([x["n"], est, "%s · %d hoy" % (detalle, x["hoy"]), color])
    return out


def modelo(ctx, forzar=False):
    """Todo lo que necesita la pantalla principal, ya con la forma que pinta."""
    e = estado_cache(ctx, forzar)
    d = datos.cargar(ctx)
    ahora, hoy = ctx.ahora(), ctx.hoy()
    proyectos = _proyectos(e, hoy) + ligeros.filas(d, hoy)
    por_vault = {p["id"]: p for p in proyectos}
    tareas, mias, hechas_hoy = _tareas(e, d, hoy, por_vault)
    habitos = _habitos(d, hoy)
    por_dia = _foco_por_dia(d)
    hoy_iso = hoy.isoformat()
    min_hoy, sesiones_hoy = por_dia.get(hoy_iso, [0, 0])
    criticas = sum(1 for t in tareas if t["hecha"] and not t.get("ro") and t.get("pri") == 1)
    partes = _puntos(len(hechas_hoy), min_hoy, sum(1 for h in habitos if h["hoy"] and h.get("tipo") != "evitar"), any(h["hoy"] for h in habitos if h.get("entreno")),
                     criticas)
    activo = d["foco"]["activo"]
    if activo:
        activo = dict({k: v for k, v in activo.items() if k != "chat"}, restante=datos.restante(activo, ahora))
    return {
        "fuente": "demo" if ctx.demo else "real", "hoy": hoy_iso, "generado": ahora.strftime(datos.FMT_MOMENTO),
        "areas": copy.deepcopy(d["areas"]), "habitos": habitos,
        "tareas": tareas, "hechas_hoy": hechas_hoy, "ahora": _ahora(tareas, datos.energia_hoy(d, hoy)), "energia_hoy": datos.energia_hoy(d, hoy), "empezar_de_cero": _empezar_de_cero(e, d),
        "decidir": copy.deepcopy(e["decidir"]), "bandeja": copy.deepcopy(e["bandeja"]), "correo": _correo(e, hoy),
        "conocimiento": copy.deepcopy(e["conocimiento"]), "biblia": copy.deepcopy(e["biblia"]),
        "notas": [dict(n) for n in sorted(d["notas"], key=lambda n: n["c"], reverse=True)],
        "eventos": _eventos(e, d, tareas), "proyectos": proyectos,
        "foco": {"hist_hoy": [{"t": s["t"], "ar": s["ar"], "min": s["min"], "h": s["h"]} for s in d["foco"]["hist"] if s["fecha"] == hoy_iso],
                 "activo": activo,
                 "min_hoy": min_hoy, "sesiones_hoy": sesiones_hoy},
        "puntuacion": {"total": sum(partes), "tareas": partes[0], "foco": partes[1], "hab": partes[2], "ent": partes[3]},
        "semana": _semana(e, d, hoy, mias), "capsula": capsula.ver(ctx, d), "foco_semana": datos.foco_semana(d, hoy), "equilibrio": datos.equilibrio(d, hoy), "bloques": datos.bloques(d, ahora), "trimestral": trimestral.ver(d, hoy), "vencimientos": vencimientos.ver(d, hoy), "personas": personas.ver(d, hoy), "desgloses": desglose.ver(d), "recursos": recursos.ver(e.get("recursos", []), hoy), "diario": diario.ver(ctx, d), "stats": _stats(e, ctx, proyectos, hoy),
        "fuentes": dict(e["fuentes"], bovedas=list(e["fuentes"]["bovedas"])), "motores": _motores(ctx, e)}
