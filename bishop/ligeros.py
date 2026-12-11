"""Proyectos sin bóveda («ligeros»): viven en estado.json (`proyectos_ligeros`) y salen en Proyectos junto a los de las bóvedas.

Sirven para lo que no merece una bóveda propia. Se editan desde el panel (fase, avance, próxima acción, tareas, repo y una nota
de lo último hecho) y, si crecen, se pasan a bóveda: se crea `<Nombre>-vault` con su STATUS ya relleno y el ligero desaparece.
"""
from datetime import date

from . import bovedas, datos

FASES = ("Por empezar", "En marcha", "Bloqueado", "Pausado", "Hecho")
MAX_LIGEROS, MAX_TAREAS = 100, 20
PALABRA_AREA = {"trabajo": "trabajo", "cliente": "cliente", "salud": "salud", "estudio": "estudio", "personal": "personal",
                "finanzas": "finanzas"}


def _limpios(v):
    out, vistos = [], set()
    for p in v if isinstance(v, list) else []:
        if not isinstance(p, dict) or not isinstance(p.get("id"), str) or p["id"] in vistos:
            continue
        n = datos._texto(p.get("n"), 60)
        if not n:
            continue
        vistos.add(p["id"])
        tareas = [datos._texto(t, datos.MAX_TEXTO) for t in p.get("tareas", []) if isinstance(t, str)] if isinstance(p.get("tareas"), list) else []
        out.append({"id": p["id"], "n": n, "ar": datos._en(p.get("ar"), datos.AREAS, "personal"),
                    "f": datos._en(p.get("f"), FASES, FASES[0]), "w": datos._entero(p.get("w"), 0, 100, 0),
                    "sig": datos._texto(p.get("sig"), datos.MAX_TEXTO), "repo": datos._texto(p.get("repo"), 120),
                    "c": datos._texto(p.get("c"), datos.MAX_TEXTO), "tareas": [t for t in tareas if t][:MAX_TAREAS],
                    "creado": datos._fecha(p.get("creado")) or "", "actualizado": datos._fecha(p.get("actualizado")) or ""})
    return out[:MAX_LIGEROS]


def lista(d):
    return _limpios(d.get("proyectos_ligeros"))


def filas(d, hoy):
    """Los ligeros con la misma forma que los proyectos de las bóvedas en el modelo, más `ligero: true`."""
    out = []
    for p in lista(d):
        f = datos._fecha(p["actualizado"]) or datos._fecha(p["creado"])
        dias = max(0, (hoy - date.fromisoformat(f)).days) if f else 0
        hace = "sin fecha" if not f else "hoy" if dias == 0 else "ayer" if dias == 1 else "hace %d días" % dias
        out.append({"id": p["id"], "ar": p["ar"], "n": p["n"], "a": "sin bóveda", "f": p["f"], "w": p["w"],
                    "repo": p["repo"] or "—", "b": "", "c": p["c"] or "Creado", "hace": hace, "dias": dias,
                    "sig": p["sig"] or (p["tareas"][0] if p["tareas"] else ""), "hitos": [], "tareas": list(p["tareas"]),
                    "adr": [], "ligero": True})
    return out


def _buscar(d, pid):
    ps = lista(d)
    p = next((x for x in ps if x["id"] == pid), None) if isinstance(pid, str) else None
    if p is None:
        raise ValueError("Ese proyecto no existe.")
    return ps, p


def nuevo(ctx, nombre, area=None):
    n = datos._pedir_texto(nombre, 60, "el nombre del proyecto")
    ar = datos._pedir_area(area, "personal")

    def cambiar(d):
        ps = lista(d)
        if len(ps) >= MAX_LIGEROS:
            raise ValueError("Hay demasiados proyectos sin bóveda.")
        if any(x["n"].lower() == n.lower() for x in ps):
            raise ValueError("Ya hay un proyecto con ese nombre.")
        hoy = ctx.hoy().isoformat()
        p = {"id": datos._id_nuevo("p-", {x["id"] for x in ps}, ctx.ahora()), "n": n, "ar": ar, "f": FASES[0], "w": 0,
             "sig": "", "repo": "", "c": "", "tareas": [], "creado": hoy, "actualizado": hoy}
        d["proyectos_ligeros"] = _limpios(ps + [p])
        return p
    return datos.actualizar(ctx, cambiar)


def editar(ctx, pid, cambios):
    """Cambia los campos que vengan: fase, avance, sig, repo, nota (lo último hecho), tareas (lista), area, nombre."""
    if not isinstance(cambios, dict):
        raise ValueError("Faltan los cambios.")
    nuevos = {}
    if "fase" in cambios:
        if cambios["fase"] not in FASES:
            raise ValueError("La fase tiene que ser: %s." % ", ".join(FASES))
        nuevos["f"] = cambios["fase"]
    if "avance" in cambios:
        v = cambios["avance"]
        if isinstance(v, bool) or not isinstance(v, int) or not 0 <= v <= 100:
            raise ValueError("El avance es un entero de 0 a 100.")
        nuevos["w"] = v
    for clave, campo, tope in (("sig", "sig", datos.MAX_TEXTO), ("repo", "repo", 120), ("nota", "c", datos.MAX_TEXTO)):
        if clave in cambios:
            v = cambios[clave]
            if not isinstance(v, str) or len(datos._limpio(v)) > tope:
                raise ValueError("«%s» tiene que ser un texto de hasta %d caracteres." % (clave, tope))
            nuevos[campo] = datos._limpio(v)
    if "tareas" in cambios:
        t = cambios["tareas"]
        if not isinstance(t, list) or len(t) > MAX_TAREAS or not all(isinstance(x, str) and len(datos._limpio(x)) <= datos.MAX_TEXTO for x in t):
            raise ValueError("Las tareas son una lista de hasta %d textos." % MAX_TAREAS)
        nuevos["tareas"] = [datos._limpio(x) for x in t if datos._limpio(x)]
    if "area" in cambios:
        nuevos["ar"] = datos._pedir_area(cambios["area"], "personal")
    if "nombre" in cambios:
        nuevos["n"] = datos._pedir_texto(cambios["nombre"], 60, "el nombre del proyecto")

    def cambiar(d):
        ps, p = _buscar(d, pid)
        p.update(nuevos, actualizado=ctx.hoy().isoformat())
        d["proyectos_ligeros"] = _limpios(ps)
        return dict(p)
    return datos.actualizar(ctx, cambiar)


def borrar(ctx, pid):
    def cambiar(d):
        ps, p = _buscar(d, pid)
        d["proyectos_ligeros"] = [x for x in ps if x["id"] != pid]
        return {"id": pid}
    return datos.actualizar(ctx, cambiar)


def status_de(p, hoy):
    """El 00_STATUS_CLIENTE.md con lo que tenía el proyecto ligero."""
    lineas = ["# Proyecto: %s" % p["n"], "", "**Tipo:** proyecto · %s" % PALABRA_AREA[p["ar"]],
              "**Fase Activa:** 🔄 %s" % p["f"], "**Última actualización:** %s" % hoy]
    if p["repo"]:
        lineas.append("**Repo:** %s" % p["repo"])
    lineas += ["", "## %s" % p["f"]]
    pendientes = ([p["sig"]] if p["sig"] else []) + [t for t in p["tareas"] if t != p["sig"]]
    lineas += ["- " + t for t in pendientes] or ["- Escribir el contexto en CONTEXTO.md"]
    if p["c"]:
        lineas += ["", "## Bitácora", "- %s: %s" % (hoy, p["c"])]
    return "\n".join(lineas) + "\n"


def a_boveda(ctx, pid):
    """Crea `<Nombre>-vault` (con CONTEXTO.md y enlaces), le escribe el STATUS con lo que tenía y quita el ligero."""
    _, p = _buscar(datos.cargar(ctx), pid)
    r = bovedas.crear(ctx, p["n"])
    datos._escribir(ctx.raiz / r["id"] / "00_STATUS_CLIENTE.md", status_de(p, ctx.hoy().isoformat()).encode("utf-8"))
    borrar(ctx, pid)
    return r
