"""Recolector de chats: pasa las sesiones de Claude Code a notas destiladas en la bóveda de su proyecto.

Fuente (macOS y Windows): `~/.claude/projects/<carpeta-codificada>/<sesión>.jsonl` (o `chats.claude`). Cada línea es un
mensaje; se queda solo el texto de usuario y asistente (sin herramientas ni contenido inyectado).

1. **Proyecto** por la carpeta en la que arrancó el CLI (`cwd`): una bóveda de BISHOP o el repositorio de un proyecto. Si no
   encaja, la bóveda principal.
2. **Destilar** con Ollama, en local, porque los chats llevan código, rutas y lo que se pegó: resumen, decisiones, tareas,
   aprendizajes y preguntas abiertas. Sin Ollama se guarda una nota mínima y se marca como no destilada.
3. **Escribir** `<bóveda>/chats/AAAA-MM-DD-título.md`. Las tareas y decisiones van a `<bóveda>/revisar/` y los aprendizajes a
   `<bóveda>/_para_conocimiento/`, es decir, a Decidir: nada entra en la bóveda de conocimiento sin visto bueno.

El jsonl en bruto nunca se copia. Lo recogido se apunta en `datos/chats.json` (una sesión que crece se vuelve a recoger).
"""
import json
import re
import threading
import time
from datetime import datetime
from pathlib import Path

from . import datos, ia

ARCHIVO = "chats.json"
MAX_SESION = 20 * 1024 * 1024          # una sesión enorme no se lee entera
MAX_TEXTO = 24000                      # lo que se le pasa a Ollama (lo último pesa más: se recorta por el principio)
MAX_MENSAJE = 4000
_candado = threading.Lock()


def _conf(ctx):
    c = ctx.conf.get("chats")
    return c if isinstance(c, dict) else {}


def carpeta_claude(ctx):
    c = _conf(ctx).get("claude")
    if isinstance(c, str) and c.strip():
        return Path(c.strip()).expanduser()
    return Path.home() / ".claude" / "projects"


def _texto_de(contenido):
    """Texto de un mensaje: una cadena o la lista de bloques (solo los de tipo text)."""
    if isinstance(contenido, str):
        return contenido
    if isinstance(contenido, list):
        return "\n".join(b.get("text", "") for b in contenido if isinstance(b, dict) and b.get("type") == "text"
                         and isinstance(b.get("text"), str))
    return ""


def leer_sesion(p):
    """{sesion, cwd, inicio, fin, mensajes: [(rol, texto)]} de un .jsonl de Claude Code."""
    sesion, cwd, inicio, fin, mensajes = p.stem, "", "", "", []
    with p.open("rb") as f:
        crudo = f.read(MAX_SESION)
    for linea in crudo.decode("utf-8", "replace").splitlines():
        try:
            d = json.loads(linea)
        except ValueError:
            continue
        if not isinstance(d, dict) or d.get("type") not in ("user", "assistant") or d.get("isMeta") or d.get("isSidechain"):
            continue
        m = d.get("message") if isinstance(d.get("message"), dict) else {}
        t = _texto_de(m.get("content")).strip()
        if not t or t.startswith("<command-") or t.startswith("<local-command") or t.startswith("Caveat:"):
            continue
        cwd = cwd or (d.get("cwd") if isinstance(d.get("cwd"), str) else "")
        sesion = d.get("sessionId") if isinstance(d.get("sessionId"), str) and d.get("sessionId") else sesion
        ts = d.get("timestamp") if isinstance(d.get("timestamp"), str) else ""
        inicio, fin = inicio or ts, ts or fin
        mensajes.append(("Tú" if d["type"] == "user" else "Claude", t[:MAX_MENSAJE]))
    return {"sesion": sesion, "cwd": cwd, "inicio": inicio, "fin": fin, "mensajes": mensajes}


def _huella(p):
    st = p.stat()
    return "%d:%d" % (st.st_size, int(st.st_mtime))


def _leer_registro(ctx):
    try:
        d = json.loads((ctx.datos / ARCHIVO).read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _guardar_registro(ctx, d):
    ctx.datos.mkdir(parents=True, exist_ok=True)
    datos._escribir(ctx.datos / ARCHIVO, json.dumps(d, ensure_ascii=False, indent=1).encode("utf-8"))


def sesiones(ctx):
    """Ficheros de sesión que aún no se han recogido (o que han crecido), ya terminados (sin cambios en `chats.minutos`)."""
    base = carpeta_claude(ctx)
    if not base.is_dir():
        return []
    minutos = _conf(ctx).get("minutos", 15)
    minutos = minutos if isinstance(minutos, int) and not isinstance(minutos, bool) and minutos >= 0 else 15
    limite = time.time() - minutos * 60
    reg = _leer_registro(ctx)
    out = []
    for p in sorted(base.glob("*/*.jsonl"), key=lambda x: x.stat().st_mtime):
        try:
            if p.stat().st_mtime > limite:
                continue
            h = _huella(p)
        except OSError:
            continue
        e = reg.get(p.stem)
        if isinstance(e, dict) and e.get("huella") == h:
            continue
        out.append(p)
    return out


# ------------------------------------------------------------------ proyecto

def _norm(r):
    return str(r).replace("\\", "/").rstrip("/").lower()


def boveda_de(ctx, cwd, proyectos=()):
    """Bóveda del proyecto para una carpeta de trabajo; la principal si no encaja con ninguna."""
    principal = ctx.conf.get("conocimiento")
    if not cwd:
        return principal
    c = _norm(cwd)
    for b in ctx.conf.get("bovedas", []):
        r = _norm(ctx.raiz / b)
        if c == r or c.startswith(r + "/"):
            return b
    nombre = c.split("/")[-1]
    for p in proyectos:          # el repositorio de un proyecto: «usuario/repo» o una URL que acabe en el repo
        repo = _norm(p.get("repo") or "")
        if repo and repo not in ("—", "-") and repo.split("/")[-1].replace(".git", "") == nombre and p.get("b"):
            return p["b"]
    return principal


# ------------------------------------------------------------------ destilar

def _conversacion(s):
    texto = "\n\n".join("%s: %s" % (rol, t) for rol, t in s["mensajes"])
    return texto[-MAX_TEXTO:]


def _lista(v):
    if not isinstance(v, list):
        return []
    return [" ".join(str(x).split())[:300] for x in v if isinstance(x, (str, int, float)) and str(x).strip()][:12]


def destilar(ctx, s):
    """{titulo, resumen, decisiones, tareas, aprendizajes, preguntas, destilado}. Solo Ollama: no sale del equipo."""
    primera = next((t for rol, t in s["mensajes"] if rol == "Tú"), "") or "Sesión de Claude Code"
    minimo = {"titulo": " ".join(primera.split())[:80], "resumen": " ".join(primera.split())[:400],
              "decisiones": [], "tareas": [], "aprendizajes": [], "preguntas": [], "destilado": False}
    prompt = ("Resume esta sesión de trabajo con Claude Code. Responde SOLO con un objeto JSON con las claves: titulo (corto, en "
              "español), resumen (3 a 5 frases), decisiones, tareas (lo que queda por hacer), aprendizajes (lo que sirve en otros "
              "proyectos: herramientas, trucos, errores y su arreglo) y preguntas (abiertas). Las cuatro últimas son listas de frases "
              "cortas; vacías si no hay. No inventes nada que no esté en la sesión.\n\nCarpeta: %s\n\n%s" % (s["cwd"] or "?", _conversacion(s)))
    try:
        r = ia.preguntar_ollama(ctx, [{"role": "user", "content": prompt}])
        m = re.search(r"\{.*\}", r, re.S)
        d = json.loads(m.group(0)) if m else None
    except (ia.MotorApagado, RuntimeError, ValueError, OSError):
        d = None
    if not isinstance(d, dict) or not isinstance(d.get("resumen"), str) or not d["resumen"].strip():
        return minimo
    return {"titulo": " ".join(str(d.get("titulo") or minimo["titulo"]).split())[:80] or minimo["titulo"],
            "resumen": d["resumen"].strip()[:2000], "decisiones": _lista(d.get("decisiones")), "tareas": _lista(d.get("tareas")),
            "aprendizajes": _lista(d.get("aprendizajes")), "preguntas": _lista(d.get("preguntas")), "destilado": True}


# ------------------------------------------------------------------ escribir

def _slug(t):
    s = re.sub(r"[^a-z0-9]+", "-", t.lower().translate(str.maketrans("áéíóúüñ", "aeiouun"))).strip("-")
    return s[:60] or "chat"


def _libre(carpeta, base, propio=None):
    p, n = carpeta / (base + ".md"), 1
    while p.exists() and p != propio:
        n += 1
        p = carpeta / ("%s-%d.md" % (base, n))
    return p


def _vinetas(xs):
    return "\n".join("- " + x for x in xs) if xs else "- (nada)"


def _fecha(s):
    return (s["fin"] or s["inicio"] or datetime.now().isoformat())[:10]


def escribir(ctx, s, d, boveda, anterior=None):
    """Escribe la nota (y lo que va a Decidir). Devuelve las rutas relativas a la raíz."""
    b = ctx.raiz / boveda
    fecha, slug = _fecha(s), _slug(d["titulo"])
    previa = ctx.raiz / anterior if anterior else None
    carpeta = b / "chats"
    carpeta.mkdir(parents=True, exist_ok=True)
    nota = previa if previa is not None and previa.parent == carpeta else _libre(carpeta, "%s-%s" % (fecha, slug))
    cuerpo = ("---\nfuente: claude-code\nsesion: %s\ncarpeta: %s\nfecha: %s\ndestilado: %s\n---\n\n# %s\n\n%s\n\n"
              "## Decisiones\n%s\n\n## Tareas\n%s\n\n## Aprendizajes\n%s\n\n## Preguntas abiertas\n%s\n"
              % (s["sesion"], s["cwd"] or "?", fecha, "sí" if d["destilado"] else "no", d["titulo"],
                 d["resumen"] + ("" if d["destilado"] else "\n\n_Sin destilar: Ollama no estaba disponible._"),
                 _vinetas(d["decisiones"]), _vinetas(d["tareas"]), _vinetas(d["aprendizajes"]), _vinetas(d["preguntas"])))
    datos._escribir(nota, cuerpo.encode("utf-8"))
    hechas = {"nota": nota.relative_to(ctx.raiz).as_posix()}
    if boveda in ctx.conf.get("bovedas", []):        # Decidir solo mira las bóvedas de proyecto
        enlace = "[[chats/%s]]" % nota.stem
        if d["tareas"] or d["decisiones"]:
            p = _libre(b / "revisar", "%s-chat-%s" % (fecha, slug))
            p.parent.mkdir(parents=True, exist_ok=True)
            datos._escribir(p, ("# Chat: %s\n\nDe la sesión %s (%s).\n\n## Tareas propuestas\n%s\n\n## Decisiones tomadas\n%s\n"
                                % (d["titulo"], enlace, fecha, _vinetas(d["tareas"]), _vinetas(d["decisiones"]))).encode("utf-8"))
            hechas["revisar"] = p.relative_to(ctx.raiz).as_posix()
        if d["aprendizajes"]:
            p = _libre(b / "_para_conocimiento", "%s-chat-%s" % (fecha, slug))
            p.parent.mkdir(parents=True, exist_ok=True)
            datos._escribir(p, ("---\nfuente: claude-code\nfecha: %s\nproyecto: %s\n---\n\n# Aprendizajes · %s\n\n%s\n"
                                % (fecha, boveda, d["titulo"], _vinetas(d["aprendizajes"]))).encode("utf-8"))
            hechas["conocimiento"] = p.relative_to(ctx.raiz).as_posix()
    return hechas


# ------------------------------------------------------------------ API

def recoger(ctx, maximo=5, proyectos=()):
    """Recoge hasta `maximo` sesiones pendientes. Devuelve {recogidas: [...], quedan}."""
    if _conf(ctx).get("activo", True) is False:
        raise ValueError("El recolector de chats está apagado (chats.activo).")
    if not isinstance(maximo, int) or isinstance(maximo, bool) or not 1 <= maximo <= 50:
        raise ValueError("maximo debe ser un entero entre 1 y 50")
    with _candado:
        pendientes = sesiones(ctx)
        hechas = []
        reg = _leer_registro(ctx)
        for p in pendientes[:maximo]:
            try:
                h = _huella(p)
                s = leer_sesion(p)
            except OSError:
                continue
            if not s["mensajes"]:
                reg[p.stem] = {"huella": h, "vacia": True}
                continue
            boveda = boveda_de(ctx, s["cwd"], proyectos)
            if not boveda or not (ctx.raiz / boveda).is_dir():
                continue
            d = destilar(ctx, s)
            anterior = reg.get(p.stem, {}).get("nota") if isinstance(reg.get(p.stem), dict) else None
            rutas = escribir(ctx, s, d, boveda, anterior)
            reg[p.stem] = dict(rutas, huella=h, boveda=boveda, titulo=d["titulo"], fecha=_fecha(s), destilado=d["destilado"],
                               recogida=ctx.ahora().isoformat(timespec="seconds"))
            hechas.append(dict(reg[p.stem], sesion=p.stem))
            _guardar_registro(ctx, reg)            # tras cada una: si se corta a medias, no se repite lo ya hecho
        _guardar_registro(ctx, reg)
    return {"recogidas": hechas, "quedan": max(0, len(pendientes) - maximo)}


def ver(ctx):
    """Para el panel: fuente, pendientes y las últimas recogidas."""
    reg = _leer_registro(ctx)
    ultimas = sorted(((k, v) for k, v in reg.items() if isinstance(v, dict) and v.get("nota")),
                     key=lambda kv: kv[1].get("recogida", ""), reverse=True)[:20]
    base = carpeta_claude(ctx)
    return {"activo": _conf(ctx).get("activo", True) is not False, "fuente": str(base), "existe": base.is_dir(),
            "pendientes": len(sesiones(ctx)),
            "ultimas": [{"sesion": k, "titulo": v.get("titulo", ""), "fecha": v.get("fecha", ""), "boveda": v.get("boveda", ""),
                         "nota": v["nota"], "destilado": bool(v.get("destilado")), "revisar": v.get("revisar", ""),
                         "conocimiento": v.get("conocimiento", "")} for k, v in ultimas]}
