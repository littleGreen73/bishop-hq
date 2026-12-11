"""Widget «Agentes» (Fase 6a): qué han hecho Claude Code y Codex en este equipo. Solo lectura y sin dependencias.

- **Claude Code**: `~/.claude/projects/<carpeta>/<sesión>.jsonl` (o `chats.claude`) y los hooks de `~/.claude/settings.json`.
- **Codex**: `~/.codex/sessions/AAAA/MM/DD/rollout-*.jsonl` (o `agentes.codex`).

De cada sesión de los últimos `agentes.dias` días: carpeta (y bóveda o proyecto si encaja), inicio, último cambio, mensajes tuyos y
del agente, el primer mensaje como título y si sigue en marcha (cambios en los últimos 5 minutos). No se copia nada ni se manda
a ningún sitio: se lee al abrir la vista y se guarda en memoria mientras el fichero no cambie.
"""
import json
import os
import threading
import time
from datetime import datetime
from pathlib import Path

from . import chats

MAX_LEER = 8 * 1024 * 1024
MAX_SESIONES = 40
ACTIVA_SEG = 5 * 60
DIAS_DEF = 7
MAX_TITULO = 120
INYECTADO = ("<command-", "<local-command", "Caveat:", "<environment_context", "<user_instructions", "<permissions",
             "# AGENTS.md", "<system-reminder")
_cache, _candado = {}, threading.Lock()


def _conf(ctx):
    c = ctx.conf.get("agentes")
    return c if isinstance(c, dict) else {}


def carpeta_codex(ctx):
    c = _conf(ctx).get("codex")
    if isinstance(c, str) and c.strip():
        return Path(c.strip()).expanduser()
    return Path(os.environ.get("CODEX_HOME") or (Path.home() / ".codex")) / "sessions"


def _dias(ctx):
    d = _conf(ctx).get("dias", DIAS_DEF)
    return d if isinstance(d, int) and not isinstance(d, bool) and 1 <= d <= 90 else DIAS_DEF


def _texto(contenido):
    """Texto de un contenido de mensaje: cadena o lista de bloques (text, input_text u output_text)."""
    if isinstance(contenido, str):
        return contenido
    if isinstance(contenido, list):
        return "\n".join(b.get("text", "") for b in contenido if isinstance(b, dict)
                         and b.get("type") in ("text", "input_text", "output_text") and isinstance(b.get("text"), str))
    return ""


def _util(t):
    t = t.strip()
    return t if t and not t.startswith(INYECTADO) else ""


def _lineas(p):
    with p.open("rb") as f:
        crudo = f.read(MAX_LEER)
    for linea in crudo.decode("utf-8", "replace").splitlines():
        try:
            d = json.loads(linea)
        except ValueError:
            continue
        if isinstance(d, dict):
            yield d


def leer_claude(p):
    r = {"agente": "claude", "sesion": p.stem, "cwd": "", "inicio": "", "titulo": "", "tuyos": 0, "suyos": 0}
    for d in _lineas(p):
        if d.get("type") not in ("user", "assistant") or d.get("isMeta") or d.get("isSidechain"):
            continue
        m = d.get("message") if isinstance(d.get("message"), dict) else {}
        t = _util(_texto(m.get("content")))
        if not t:
            continue
        r["cwd"] = r["cwd"] or (d.get("cwd") if isinstance(d.get("cwd"), str) else "")
        r["inicio"] = r["inicio"] or (d.get("timestamp") if isinstance(d.get("timestamp"), str) else "")
        if d["type"] == "user":
            r["tuyos"] += 1
            r["titulo"] = r["titulo"] or " ".join(t.split())[:MAX_TITULO]
        else:
            r["suyos"] += 1
    return r


def leer_codex(p):
    r = {"agente": "codex", "sesion": p.stem, "cwd": "", "inicio": "", "titulo": "", "tuyos": 0, "suyos": 0}
    for d in _lineas(p):
        pl = d.get("payload") if isinstance(d.get("payload"), dict) else d       # formato nuevo {type, payload} o antiguo plano
        tipo = d.get("type")
        if tipo == "session_meta" or ("instructions" in d and "id" in d and not r["inicio"]):
            r["cwd"] = r["cwd"] or (pl.get("cwd") if isinstance(pl.get("cwd"), str) else "")
            r["inicio"] = r["inicio"] or (pl.get("timestamp") or d.get("timestamp") or "")
            r["sesion"] = pl.get("id") if isinstance(pl.get("id"), str) and pl.get("id") else r["sesion"]
            continue
        if tipo == "turn_context" and not r["cwd"] and isinstance(pl.get("cwd"), str):
            r["cwd"] = pl["cwd"]
        if pl.get("type") != "message" or pl.get("role") not in ("user", "assistant"):
            continue
        t = _util(_texto(pl.get("content")))
        if not t:
            continue
        if pl["role"] == "user":
            r["tuyos"] += 1
            r["titulo"] = r["titulo"] or " ".join(t.split())[:MAX_TITULO]
        else:
            r["suyos"] += 1
    if not isinstance(r["inicio"], str):
        r["inicio"] = ""
    return r


def _leer(p, lector):
    """Con caché por (tamaño, fecha): una sesión que no ha cambiado no se vuelve a leer."""
    st = p.stat()
    clave, huella = str(p), (st.st_size, st.st_mtime)
    with _candado:
        c = _cache.get(clave)
        if c and c[0] == huella:
            return dict(c[1]), st
    r = lector(p)
    with _candado:
        _cache[clave] = (huella, r)
    return dict(r), st


def _ficheros(ctx, desde):
    base_c, base_x = chats.carpeta_claude(ctx), carpeta_codex(ctx)
    out = []
    if base_c.is_dir():
        out += [(p, leer_claude) for p in base_c.glob("*/*.jsonl")]
    if base_x.is_dir():
        out += [(p, leer_codex) for p in base_x.rglob("*.jsonl")]
    vivos = []
    for p, lector in out:
        try:
            m = p.stat().st_mtime
        except OSError:
            continue
        if m >= desde:
            vivos.append((m, p, lector))
    vivos.sort(key=lambda x: -x[0])
    return vivos[:MAX_SESIONES]


def hooks_claude():
    """Eventos con hooks configurados en ~/.claude/settings.json: {evento: nº de órdenes}. Solo los nombres, no las órdenes."""
    try:
        d = json.loads((Path.home() / ".claude" / "settings.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    h = d.get("hooks") if isinstance(d, dict) else None
    out = {}
    for evento, grupos in (h.items() if isinstance(h, dict) else []):
        n = 0
        for g in grupos if isinstance(grupos, list) else []:
            n += len(g.get("hooks", [])) if isinstance(g, dict) and isinstance(g.get("hooks"), list) else 0
        if n:
            out[str(evento)[:40]] = n
    return out


def ver(ctx, proyectos=()):
    """{activo, fuentes, sesiones: [...], en_marcha, hooks}."""
    if _conf(ctx).get("activo", True) is False:
        return {"activo": False, "sesiones": [], "en_marcha": 0, "hooks": {}, "fuentes": {}}
    ahora = time.time()
    sesiones = []
    for m, p, lector in _ficheros(ctx, ahora - _dias(ctx) * 86400):
        try:
            r, st = _leer(p, lector)
        except OSError:
            continue
        if not (r["tuyos"] or r["suyos"]):
            continue
        b = chats.boveda_de(ctx, r["cwd"], proyectos) if r["cwd"] else ""
        r["boveda"] = b if b and b != ctx.conf.get("conocimiento") else ""      # si no encaja, boveda_de da la principal
        r["carpeta"] = Path(r["cwd"]).name if r["cwd"] else ""
        r["fin"] = datetime.fromtimestamp(m).isoformat(timespec="seconds")
        r["activa"] = ahora - m < ACTIVA_SEG
        r["kb"] = round(st.st_size / 1024)
        sesiones.append(r)
    return {"activo": True, "sesiones": sesiones, "en_marcha": sum(1 for s in sesiones if s["activa"]), "hooks": hooks_claude(),
            "fuentes": {"claude": str(chats.carpeta_claude(ctx)), "claude_existe": chats.carpeta_claude(ctx).is_dir(),
                        "codex": str(carpeta_codex(ctx)), "codex_existe": carpeta_codex(ctx).is_dir()}}
