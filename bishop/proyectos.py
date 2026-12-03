"""Estado de un proyecto leído de su bóveda: fases, tareas, bloqueos, bitácora y specs."""
import importlib.util
import re

from .md import bullets, celdas, fecha_de, frontmatter, leer, limpia, listar, mdate, meta, rel

# ✅ hecho · 🔄 ahora · ⏳ ⚠️ ❌ luego
EST = {"\u2705": "hecho", "\U0001f504": "ahora", "\u23f3": "luego", "\u26a0\ufe0f": "luego", "\u274c": "luego"}
RE_BITACORA = re.compile(r"^#{2,4}\s+\[(\d{4}-\d{2}-\d{2})\]\s*-\s*(.+)$", re.M)
RE_BITACORA_TABLA = re.compile(r"^\|\s*(\d{4}-\d{2}-\d{2})\s*\|([^\n]+)$", re.M)
RE_AVANCE = re.compile(r"(?<![\d/])(\d+)\s*/\s*(\d+)(?![\d/])")


def dashboard(ctx):
    """Reutiliza el lector de 00_STATUS_CLIENTE.md de _dashboard/dashboard.py si existe; se carga una vez."""
    if not ctx.dash_cargado:
        ctx.dash_cargado = True
        f = ctx.raiz / "_dashboard" / "dashboard.py"
        if f.is_file():
            try:
                spec = importlib.util.spec_from_file_location("dashboard_cg", str(f))
                mod = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(mod)
                ctx.dash = mod
            except (Exception, SystemExit):
                ctx.dash = None
    return ctx.dash


def dias_hasta(ctx, d):
    if not d:
        return "Sin fecha"
    n = (d - ctx.hoy()).days
    return "Hoy" if n == 0 else "%d días" % n if n > 0 else "Hace %d días" % -n


def _txt(v):
    """Valor de frontmatter como texto (una clave vacía llega como lista vacía)."""
    if isinstance(v, str):
        return v
    if isinstance(v, list):
        return ", ".join(str(x) for x in v)
    return str(v)


def _estado_fase(texto):
    return next((v for k, v in EST.items() if k in texto), "luego")


def _datos_dashboard(ctx, st):
    dash = dashboard(ctx)
    if not dash:
        return None
    try:
        d = dash.load(st)
        return d if isinstance(d, dict) else None
    except (Exception, SystemExit):
        return None


def _fases_dashboard(d):
    """Fases según el lector del _dashboard; None si no hay o no tienen el formato esperado."""
    if not d or not d.get("phases"):
        return None
    try:
        return [{"n": limpia(f["name"]).split("«")[0].split("(")[0].strip(" ·"), "e": _estado_fase(f["status"]),
                 "pct": f["pct"], "deadline": f["deadline"], "horas": ("%s / %s" % (f["inv"], f["est"])).strip(" /")}
                for f in d["phases"]]
    except (KeyError, TypeError, AttributeError):
        return None


def _fases_tabla(lineas):
    fases = []
    for l in lineas:
        if re.match(r"^\|\s*\*\*F", l):
            c = celdas(l) + [""] * 6
            pct = re.search(r"\(([\d.,]+)\s*%\)", c[3])
            try:
                valor = float(pct[1].replace(",", ".")) if pct else 0
            except ValueError:
                valor = 0
            fases.append({"n": limpia(c[0]).split("«")[0].strip(" ·"), "e": _estado_fase(c[2]), "pct": valor,
                          "deadline": c[5].strip(), "horas": c[4].strip()})
    return fases


def _tareas_notas(ctx, b):
    carpetas = listar(b, "*/tasks")
    tareas = []
    if not carpetas:
        return tareas
    for sub, col in (("blocked", "b"), ("pending", "p"), ("done", "d")):
        for t in listar(carpetas[0] / sub, "*.md"):
            pr, _ = frontmatter(leer(t))
            en_espera = col == "p" and str(pr.get("en_espera", "")).lower() == "true"
            tareas.append({"id": _txt(pr.get("id", t.stem[:5])), "x": limpia(_txt(pr.get("titulo", t.stem))),
                           "col": "e" if en_espera else col, "motivo": _txt(pr.get("en_espera_motivo", "")),
                           "riesgo": _txt(pr.get("riesgo", "")), "archivo": rel(ctx.raiz, t),
                           "fecha": str(mdate(t) or ""), "nota": True})
    return tareas


def _tareas_status(ctx, st, lineas):
    tareas, seccion, archivo, fecha = [], "", rel(ctx.raiz, st), str(mdate(st) or "")
    for l in lineas:
        if l.startswith("#"):
            seccion = limpia(re.sub(r"^#+\s*", "", l))
            continue
        m = re.match(r"^\s*[*-]\s+\[([ xX])\]\s+(.*)", l)
        if m and "\u23f8" not in m[2] and not m[2].startswith("~~"):
            ids = re.findall(r"T-\d+", m[2])
            tareas.append({"id": ids[0] if ids else "STATUS", "x": limpia(re.split(r"\s\(|\s\u2192", m[2])[0])[:140],
                           "col": "d" if m[1].lower() == "x" else "p", "motivo": seccion, "riesgo": "",
                           "archivo": archivo, "fecha": fecha, "nota": True})
    for x in bullets(lineas, "Pendientes"):
        tareas.append({"id": "Tú", "x": x[:140], "col": "e", "motivo": "pendiente del usuario", "riesgo": "",
                       "archivo": archivo, "fecha": fecha, "nota": True})
    return tareas


def _decisiones(b):
    out = []
    for x in listar(b, "*/DEC-*.md") + listar(b, "*/TEC-*.md"):
        m = re.match(r"^((?:DEC|TEC)-\d+)-?(.*)$", x.stem)
        out.append(m[1] + " · " + m[2].replace("-", " ") if m else x.stem)
    return out


def _bitacora(b):
    archivos = listar(b, "*/BITACORA.md")
    bit = []
    if archivos:
        tb = leer(archivos[0])
        for m in RE_BITACORA.finditer(tb):
            bit.append({"fecha": m[1], "t": limpia(m[2])})
        for m in RE_BITACORA_TABLA.finditer(tb):
            c = celdas("|" + m[2])
            bit.append({"fecha": m[1], "t": limpia(" · ".join(x for x in c[:2] if x))})
        bit.sort(key=lambda x: x["fecha"], reverse=True)
    return bit


def _specs(d):
    specs = []
    for r in (d.get("specs") if d else None) or []:
        try:
            imp = next((m for m in (RE_AVANCE.search(c) for c in r[1:]) if m), None)
            fase = next((limpia(c) for c in r[1:] if re.match(r"^F\d", limpia(c))), "")
            specs.append({"n": limpia(r[0]), "fase": fase,
                          "aprobada": any("\u2705" in c and "prob" in c.lower() for c in r) or (len(r) > 2 and "\u2705" in r[2]),
                          "hecho": int(imp[1]) if imp else 0, "total": int(imp[2]) if imp else 0})
        except (TypeError, IndexError, AttributeError):
            continue
    return specs


def _bloqueos(b, lineas):
    pendientes = [x for f in listar(b, "revisar/*pendiente*.md")
                  for x in re.findall(r"^[-*]\s+(.+)$", frontmatter(leer(f))[1], re.M)]
    return bullets(lineas, "Bloqueos") + pendientes[:6]


def proyecto(ctx, b):
    """Resumen del proyecto de la bóveda b, o None si no tiene 00_STATUS_CLIENTE.md."""
    st = b / "00_STATUS_CLIENTE.md"
    if not st.exists():
        return None
    md = leer(st)
    lineas = md.splitlines()
    d = _datos_dashboard(ctx, st)
    fases = _fases_dashboard(d)
    if fases is None:
        fases = _fases_tabla(lineas)
    activa = next((f for f in fases if f["e"] == "ahora"), None)
    visto = False
    for f in fases:                       # el primero «luego» tras el activo pasa a «próximo»
        if f is activa:
            visto = True
        elif visto and f["e"] == "luego":
            f["e"] = "próximo"
            break
    nombre = re.search(r"^#\s+.*?:\s*(.+)$", md, re.M)
    actualizado = meta(md, "Última actualización") or (re.search(r"^Actualizado:\s*(.+)$", md, re.M) or [None, ""])[1]
    fase_txt = limpia(re.sub(r"^\U0001f504\s*", "", meta(md, "Fase Activa")))
    if not fase_txt:                       # STATUS sin plantilla: primer apartado ##
        h = re.search(r"^##\s+(.+)$", md, re.M)
        fase_txt = limpia(h[1]) if h else "—"
    estado_libre = bullets(lineas, re.escape(fase_txt)) if not fases else []

    tareas = _tareas_notas(ctx, b) + _tareas_status(ctx, st, lineas)
    bit = _bitacora(b)
    fin = fecha_de(meta(md, "DEADLINE"))
    fin_fase = fecha_de(activa["deadline"]) if activa else None
    avance = activa["pct"] if activa else (sum(f["pct"] for f in fases) / len(fases) if fases else 0)
    abiertas = [t for t in tareas if t["col"] in ("p", "b", "e")]
    return {
        "id": b.name, "n": limpia(nombre[1]) if nombre else b.name.replace("-vault", "").replace("-", " "),
        "a": (limpia(meta(md, "Tipo")).split("·")[0].strip() or "proyecto"), "f": fase_txt,
        "w": round(avance), "sin_fases": not fases, "repo": limpia(meta(md, "Repo")) or "—", "b": b.name,
        "c": bit[0]["t"] if bit else limpia(actualizado), "hace": limpia(actualizado).split("·")[0].strip(),
        "deadline": meta(md, "DEADLINE"), "falta": dias_hasta(ctx, fin), "falta_fase": dias_hasta(ctx, fin_fase),
        "hitos": [[f["n"], f["e"]] for f in fases], "fases": fases,
        "tareas": [t["x"] for t in abiertas][:15], "adr": _decisiones(b)[:12],
        "bloqueos": _bloqueos(b, lineas),
        "riesgos": bullets(lineas, "Riesgos"), "estado": estado_libre[:8], "specs": _specs(d),
        "bitacora": bit[:20], "_tareas": tareas,
    }
