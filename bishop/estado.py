"""Estado completo de BISHOP: junta proyectos, tareas, calendario, correo, conocimiento y decisiones."""
import re
import sys
import time
from datetime import date, datetime, timedelta
from pathlib import Path

from . import __version__, recursos, registro
from .compilar import trabajo_publico
from .conocimiento import boveda
from .decidir import cola
from .fuentes import calendario, gmail
from .ia import claude_cmd, cli_cmd, ollama_ok
from .md import fecha_de, frontmatter, leer, listar, mdate, titulo
from .proyectos import dashboard, proyecto
from .tareas import casillas

CACHE_SEGUNDOS = 20
SEMANAS_HEAT = 16


LIMITE_PENDIENTES = 500          # capturas por compilar que se listan en el grupo «Por compilar»; el resto se cuenta pero no se pinta


def _actividad(ctx, bovedas, hoy):
    """Mapa de constancia: 0-4 por día según los .md tocados en las bóvedas (16 semanas, la última es la actual)."""
    act = {}
    for b in bovedas:
        for p in listar(b, "*.md", True):
            d = mdate(p)
            if d and (hoy - d).days < SEMANAS_HEAT * 7:
                act[d.isoformat()] = act.get(d.isoformat(), 0) + 1
    inicio = hoy - timedelta(days=hoy.weekday() + (SEMANAS_HEAT - 1) * 7)
    heat = []
    for i in range(SEMANAS_HEAT * 7):
        d = inicio + timedelta(days=i)
        n = act.get(d.isoformat(), 0) if d <= hoy else 0
        heat.append(0 if n == 0 else 1 if n < 2 else 2 if n < 5 else 3 if n < 10 else 4)
    return heat


def _orden(r):
    a = r.get("accion")
    if a == "decision":
        x = ("Aprobado: " if r.get("aprobado") else "Rechazado: ") + Path(str(r.get("id", ""))).stem
    elif a == "raw_descartado":
        x = "Descartada del wiki: " + Path(r.get("archivo", "")).stem
    elif a == "nota_editada":
        x = "Nota editada: " + Path(r.get("archivo", "")).stem
    elif a == "compilacion":
        x = "Compilación (%s): %d fuentes" % (r.get("estado"), len(r.get("fuentes", [])))
    else:
        x = ("Hecha: " if r.get("hecha") else "Reabierta: ") + r.get("texto", "")
    return {"t": str(r.get("cuando", ""))[11:16], "x": x, "r": r.get("resultado", r.get("archivo", ""))}


def estado(ctx):
    c = ctx.conf
    hoy = ctx.hoy()
    hace7 = hoy - timedelta(days=7)
    bovedas = [ctx.raiz / n for n in c["bovedas"] if (ctx.raiz / n).is_dir()]
    regs = registro.leer(ctx)
    decididos = {r.get("id") for r in regs if r.get("accion") == "decision"}
    proys = [p for p in (proyecto(ctx, b) for b in bovedas) if p]
    carpeta_kb = ctx.raiz / c["conocimiento"]
    kb = boveda(ctx, carpeta_kb) if carpeta_kb.is_dir() else None
    cas = casillas(ctx, bovedas)
    g, cal = gmail(ctx), calendario(ctx)
    modelos = ollama_ok(ctx)
    claude_ok = bool(c["claude"].get("activo") and claude_cmd(c["claude"]))

    # tareas: notas de tareas de la factoría + casillas con fecha
    tareas = []
    for p in proys:
        for t in p.pop("_tareas"):
            if t["col"] == "d" and (fecha_de(t["fecha"]) or hoy) < hace7:
                continue
            tareas.append(dict(t, p=p["n"], d=t["id"] + (" · " + t["motivo"] if t["motivo"] else ""), a=p["a"]))
    for t in cas:
        due = fecha_de(t["due"])
        if due is None:
            continue
        col = "d" if t["hecha"] else ("v" if due <= hoy else "p")
        tareas.append(dict(t, col=col, d=due.strftime("%d/%m"), a="casilla"))

    # calendario: Google + fechas límite de fases
    ev = {}
    for e in cal["eventos"]:
        ev.setdefault(e["fecha"], []).append([e["t"], e["hora"], "personal"])
    for p in proys:
        for f in p["fases"]:
            d = fecha_de(f["deadline"])
            if d:
                ev.setdefault(d.isoformat(), []).append(["%s · fin de %s" % (p["n"], f["n"]), "todo el día", "trabajo"])
    for t in cas:
        if not t["hecha"] and fecha_de(t["due"]):
            ev.setdefault(t["due"], []).append([t["x"], "tarea", "estudio"])

    # bandeja
    bandeja = []
    for m in g["correos"][:8]:
        bandeja.append(["Gmail", "#E8735A", "%s: %s" % (m.get("de", ""), m.get("asunto", "")), m.get("fecha", "")])
    if kb:
        for x in kb["pendientes"][:8]:
            bandeja.append(["raw/" + x["origen"], "#9DB4FF", x["t"], x["fecha"]])
    for b in bovedas:
        for p in listar(b, "_para_conocimiento/*.md"):
            props, cu = frontmatter(leer(p))
            bandeja.append([b.name.replace("-vault", "") + " → conocimiento", "#B894E0", titulo(cu, p.stem), str(props.get("fecha", ""))])
    bandeja.sort(key=lambda x: x[3], reverse=True)

    semana_ini = hoy - timedelta(days=hoy.weekday())
    hechas7 = [t for t in tareas if t["col"] == "d"]
    wiki7 = [n for n in (kb["notas_wiki"] if kb else []) if (fecha_de(n["fecha"]) or date.min) >= hace7]
    raw7 = [x for x in (kb["pendientes"] if kb else []) if (fecha_de(x["fecha"]) or date.min) >= hace7]
    bit7 = [x for p in proys for x in p["bitacora"] if (fecha_de(x["fecha"]) or date.min) >= hace7]
    log7 = [x for x in (kb["log"] if kb else []) if (fecha_de(x["fecha"]) or date.min) >= hace7]
    bloq = [t for t in tareas if t["col"] in ("b", "e")]

    cola_d = cola(ctx, bovedas, decididos)
    grupos = []
    if kb:
        if kb["pendientes"]:
            grupos.append({"t": "Por compilar (raw)", "b": kb["nombre"],
                           "items": [[x["t"], x["origen"], x["fecha"][:10], 0, x["archivo"]] for x in kb["pendientes"][:LIMITE_PENDIENTES]]})
        for g_, its in sorted(kb["grupos"].items(), key=lambda kv: -len(kv[1])):
            grupos.append({"t": g_, "b": kb["nombre"] + "/wiki",
                           "items": [[i[0], i[1], i[2], 1, i[4]] for i in sorted(its, key=lambda z: z[2], reverse=True)]})

    biblia = (kb["biblia"] if kb else [])[:60]
    for b in bovedas:
        for p in listar(b, "prompts/*.md"):
            cu = leer(p)
            biblia.append([b.name.replace("-vault", "")[:6].upper(), titulo(cu, p.stem).replace("Prompt: ", "")[:60],
                           re.sub(r"^#.*\n", "", cu).strip()[:4000]])

    vencidas = sum(1 for t in tareas if t["col"] == "v")
    por_compilar = len(kb["pendientes"]) if kb else 0
    areas = [[p["n"], p["a"].upper(),
              [["—" if p["sin_fases"] else "%s %%" % p["w"], "fase activa"],
               [str(sum(1 for t in tareas if t.get("p") == p["n"] and t["col"] in ("p", "b", "e", "v"))), "tareas abiertas"],
               [p["falta"], "hasta la fecha límite"]]] for p in proys]
    if kb:
        areas.append(["Conocimiento", "BÓVEDA", [[str(kb["wiki"]), "notas en el wiki"], [str(por_compilar), "por compilar"],
                                                  [str(len(log7)), "compilaciones 7 días"]]])
    verde, apagado = "var(--ok)", "var(--mu)"
    return {
        "generado": datetime.now().isoformat(timespec="minutes"), "hoy": hoy.isoformat(),
        "fuentes": {"bovedas": [b.name for b in bovedas], "gmail": g["ok"] or g.get("motivo"),
                    "calendario": cal["ok"] or cal.get("motivo"), "ollama": bool(modelos), "claude": claude_ok},
        "correo": {"ok": bool(g["ok"]), "no_leidos": g.get("no_leidos", 0), "motivo": g.get("motivo", ""), "correos": g["correos"]},
        "columnas": [["v", "Vencidas o de hoy", "var(--bad)"], ["p", "Pendientes", "var(--ac)"], ["b", "Bloqueadas", "var(--warn)"],
                     ["e", "En espera", "var(--mu)"], ["d", "Hechas · 7 días", "var(--ok)"]],
        "tareas": tareas, "proyectos": proys, "eventos": ev, "bandeja": bandeja[:12], "decidir": cola_d,
        "conocimiento": {
            "grupos": grupos,
            "embudo": [["Captado", kb["raw"] if kb else 0, "ficheros en raw/"], ["Por compilar", por_compilar, "sin nota en el wiki"],
                       ["En el wiki", kb["wiki"] if kb else 0, "notas compiladas"],
                       ["Compilaciones", len(kb["log"]) if kb else 0, "entradas en log.md"]],
            "pendientes": kb["pendientes"] if kb else [], "ultima": kb["log"][0]["fecha"] if kb and kb["log"] else "",
            "boveda": kb["nombre"] if kb else "", "trabajo": trabajo_publico(ctx), "puede_compilar": bool(kb and claude_ok)},
        "biblia": biblia, "recursos": recursos.lista(ctx) if kb else [],
        "inicio": {"areas": areas,
                   "embudo": [["Correo sin leer", g.get("no_leidos", 0) if g["ok"] else "—", "Gmail" if g["ok"] else "Gmail sin conectar"],
                              ["Raw por compilar", por_compilar, "bóveda conocimiento"],
                              ["Te toca decidir", len(cola_d), "revisar/ y propuestas"], ["Bloqueadas", len(bloq), "tareas de la factoría"]],
                   "resumen": "%d vencidas · %d por decidir" % (vencidas, len(cola_d))},
        "semana": {"titulo": "Semana %d · desde el %s" % (hoy.isocalendar()[1], semana_ini.strftime("%d/%m")),
                   "kpis": [["Tareas cerradas", str(len(hechas7)), "últimos 7 días"], ["Wiki", "+%d" % len(wiki7), "notas nuevas"],
                            ["Raw", "+%d" % len(raw7), "capturas nuevas"], ["Bitácora", str(len(bit7)), "entradas de proyecto"]],
                   "heat": _actividad(ctx, bovedas, hoy),
                   "cerrado": [t["x"] for t in hechas7][:8] + [x["t"] for x in bit7][:4] or ["Nada cerrado todavía esta semana"],
                   "atascado": ["%s (%s)" % (t["x"], t["p"]) for t in bloq][:6] + [b_ for p in proys for b_ in p["bloqueos"]][:3] or ["Nada atascado"],
                   "aprendido": [n["t"] for n in wiki7][:6] + [x["t"] for x in log7][:2] or ["Sin notas nuevas en el wiki"]},
        "ia": {"motores": [["Ollama", (modelos[0] if modelos else "apagado"), "%d modelos" % len(modelos) if modelos else c["ollama"]["url"],
                            verde if modelos else "var(--bad)"],
                           ["Claude", "listo" if claude_ok else ("no encuentro claude" if c["claude"].get("activo") else "sin puente"),
                            "claude -p en local", verde if claude_ok else apagado],
                           ["Gmail", "conectado" if g["ok"] else "no", g.get("motivo", "%d sin leer" % g.get("no_leidos", 0)),
                            verde if g["ok"] else apagado],
                           ["Calendario", "conectado" if cal["ok"] else "no", cal.get("motivo", "%d eventos" % len(cal["eventos"])),
                            verde if cal["ok"] else apagado],
                           ["Bóvedas", str(len(bovedas)), ", ".join(b.name for b in bovedas), verde]],
               "pipe": [[n, str(sum(1 for t in tareas if t.get("nota") and t["col"] == k))]
                        for n, k in (("Pendiente", "p"), ("En espera", "e"), ("Bloqueada", "b"), ("Hecha · 7 días", "d"))]
                       + [["Por decidir", str(len(cola_d))]],
               "flujos": [[x["fecha"], x["t"][:70], "log", verde] for x in (kb["log"][:6] if kb else [])],
               "ordenes": [_orden(r) for r in regs[-8:]][::-1]},
    }


def estado_cache(ctx, forzar=False):
    with ctx.candado_cache:
        if forzar or not ctx.cache["e"] or time.time() - ctx.cache["t"] > CACHE_SEGUNDOS:
            ctx.cache["e"], ctx.cache["t"] = estado(ctx), time.time()
        return ctx.cache["e"]


def diagnostico(ctx):
    """Qué ve BISHOP en esta máquina: rutas, bóvedas, motores y fuentes. No lanza nada pesado."""
    c = ctx.conf
    return {"version": __version__, "python": sys.version.split()[0], "raiz": str(ctx.raiz), "datos": str(ctx.datos),
            "bovedas": [n for n in c["bovedas"] if (ctx.raiz / n).is_dir()],
            "bovedas_sin_encontrar": [n for n in c["bovedas"] if not (ctx.raiz / n).is_dir()],
            "claude": claude_cmd(c["claude"]), "claude_activo": bool(c["claude"].get("activo")), "ollama": ollama_ok(ctx),
            "codex": cli_cmd("codex", c.get("codex") or {}), "codex_activo": bool((c.get("codex") or {}).get("activo")),
            "antigravity": cli_cmd("antigravity", c.get("antigravity") or {}),
            "antigravity_activo": bool((c.get("antigravity") or {}).get("activo")),
            "gmail": gmail(ctx).get("motivo", "ok"), "calendario": calendario(ctx).get("motivo", "ok"),
            "dashboard_py": bool(dashboard(ctx)), "error_conf": ctx.error_conf}


def resumen(e):
    """Texto corto del estado, pensado para Telegram."""
    l = ["🤖 BISHOP · BISHOP · " + e["generado"][:16].replace("T", " ")]
    for p in e["proyectos"]:
        l.append("📁 %s: %s" % (p["n"], p["f"]) + ("" if p["sin_fases"] else " (%s %%)" % p["w"])
                 + (" · fin en %s" % p["falta"] if p["falta"] != "Sin fecha" else ""))
    t = e["tareas"]
    l.append("✅ Vencidas %d · pendientes %d · bloqueadas %d" % tuple(sum(x["col"] == k for x in t) for k in ("v", "p", "b")))
    l.append("✋ Por decidir: %d" % len(e["decidir"]))
    l.append("🧠 Por compilar en conocimiento: %s" % e["conocimiento"]["embudo"][1][1])
    return "\n".join(l)
