"""Motores de IA: Claude Code (claude -p), ChatGPT por el CLI de Codex (codex exec), Antigravity (agy -p) y Ollama.

Los tres CLI usan la sesión de la suscripción que cada uno guarda en el equipo (macOS o Windows): BISHOP nunca ve tokens.
Un aviso de límite de uso se convierte en Agotado, con la hora de reinicio si el CLI la dice, para que el enrutador
pase al siguiente proveedor.
"""
import http.client
import json
import os
import re
import shlex
import shutil
import subprocess
import urllib.error
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path


class MotorApagado(ValueError):
    """El motor está desactivado en la configuración o no se encuentra."""


class Agotado(RuntimeError):
    """El proveedor ha dicho que se acabó el uso. `hasta` es la hora de reinicio si la dijo (datetime local) o None."""

    def __init__(self, mensaje, hasta=None):
        super().__init__(mensaje)
        self.hasta = hasta


RE_LIMITE = re.compile(r"usage limit|rate[ _-]?limit|quota|resource[ _]exhausted|\b429\b|limit reached|out of credits|"
                       r"too many requests|has alcanzado el l[ií]mite", re.I)
RE_EPOCA = re.compile(r"\|(\d{10})\b")
RE_HORA_REINICIO = re.compile(r"(?:resets?|reinicia|try again|vuelve)\D{0,25}?(\d{1,2})(?::(\d{2}))?\s*([ap]\.?m\.?)?", re.I)
RE_AVISO_CLAUDE = re.compile(r"^(?:Claude AI usage limit reached|.{0,40}\blimit reached\b.{0,80}resets)", re.I)   # aunque salga con 0
MAX_AVISO_LIMITE = 2000         # solo se mira el final de lo que dijo el CLI (codex cuenta su progreso por stderr)          # una respuesta «buena» más larga que esto no se toma por un aviso de límite


def hora_de_reinicio(texto, ahora):
    """La hora de reinicio que trae un aviso de límite («resets 3pm», «try again at 15:40», «…|1767225600»), o None."""
    m = RE_EPOCA.search(texto)
    if m:
        try:
            return datetime.fromtimestamp(int(m.group(1)))
        except (OverflowError, OSError, ValueError):
            return None
    m = RE_HORA_REINICIO.search(texto)
    if not m:
        return None
    h, mi, ap = int(m.group(1)), int(m.group(2) or 0), (m.group(3) or "").lower().replace(".", "")
    if ap:
        if not 1 <= h <= 12:
            return None
        h = h % 12 + (12 if ap == "pm" else 0)
    if h > 23 or mi > 59:
        return None
    t = ahora.replace(hour=h, minute=mi, second=0, microsecond=0)
    return t if t > ahora else t + timedelta(days=1)


def es_limite(texto):
    return bool(texto) and bool(RE_LIMITE.search(texto))


def _comprobar_limite(nombre, texto, ahora):
    """Un fallo cuyo final (lo último que dijo el CLI) es un aviso de límite se convierte en Agotado."""
    texto = texto[-MAX_AVISO_LIMITE:]
    if es_limite(texto):
        raise Agotado("%s: límite de uso alcanzado (%s)" % (nombre, " ".join(texto.split())[:200]), hora_de_reinicio(texto, ahora))


def sin_ventana():
    """Argumentos de subprocess para no abrir una consola en Windows."""
    return {"creationflags": 0x08000000} if os.name == "nt" else {}


def claude_cmd(k):
    """Acepta "claude", "claude -p" o una ruta completa. Si no está en el PATH, prueba las rutas habituales."""
    comando = k.get("comando")
    try:
        partes = [x for x in shlex.split(comando if isinstance(comando, str) and comando.strip() else "claude",
                                         posix=(os.name != "nt")) if x != "-p"] or ["claude"]
    except ValueError:
        return None
    exe = shutil.which(partes[0].strip('"'))
    if not exe:
        casa = Path.home()
        for cand in (casa / ".local/bin/claude.exe", casa / ".local/bin/claude", casa / "AppData/Roaming/npm/claude.cmd",
                     Path("/opt/homebrew/bin/claude"), Path("/usr/local/bin/claude"), casa / ".claude/local/claude"):
            if cand.exists():
                exe = str(cand)
                break
    return [exe] + partes[1:] if exe else None


def claude_listo(ctx):
    k = ctx.conf["claude"]
    return bool(k.get("activo") and claude_cmd(k))


def _carpeta_trabajo(ctx, k, cwd):
    """La bóveda elegida (cwd) o la carpeta configurada del CLI; la raíz si esa no existe."""
    if cwd is not None and Path(cwd).is_dir():
        return Path(cwd)
    carpeta = ctx.raiz / k.get("carpeta", "")
    return carpeta if carpeta.is_dir() else ctx.raiz


def preguntar_claude(ctx, prompt, cwd=None):
    k = ctx.conf["claude"]
    if not k.get("activo"):
        raise MotorApagado("El puente de Claude está desactivado en bishop.json (claude.activo).")
    cmd = claude_cmd(k)
    if not cmd:
        raise MotorApagado("No encuentro el comando claude. Pon la ruta completa en bishop.json (claude.comando).")
    if not isinstance(prompt, str) or not prompt.strip():
        raise ValueError("falta el texto de la pregunta")
    r = subprocess.run(cmd + ["-p"], input=prompt, cwd=str(_carpeta_trabajo(ctx, k, cwd)), capture_output=True,
                       text=True, encoding="utf-8", errors="replace", timeout=int(k.get("segundos", 300)), **sin_ventana())
    salida = (r.stdout or "").strip()
    if r.returncode != 0 or RE_AVISO_CLAUDE.match(salida):
        _comprobar_limite("Claude", (salida + "\n" + (r.stderr or "")).strip(), ctx.ahora())
    if r.returncode != 0 and not salida:
        raise RuntimeError((r.stderr or "claude terminó con código %s" % r.returncode).strip()[:400])
    return salida


# ------------------------------------------------------------------ ChatGPT (Codex) y Antigravity

CLIS = {
    "codex": {"nombre": "ChatGPT", "exe": "codex",
              "rutas": (".local/bin/codex", "AppData/Roaming/npm/codex.cmd", "/opt/homebrew/bin/codex", "/usr/local/bin/codex")},
    "antigravity": {"nombre": "Antigravity", "exe": "agy",
                    "rutas": (".local/bin/agy", "AppData/Local/agy/bin/agy.exe", "/opt/homebrew/bin/agy", "/usr/local/bin/agy")},
}
MAX_ARGUMENTO = 24000           # Windows no admite líneas de orden de más de 32 767 caracteres: agy recibe el prompt así


def cli_cmd(clave, k):
    """La orden de codex o agy: la de la configuración (con sus argumentos), buscada en el PATH o en las rutas habituales."""
    info = CLIS[clave]
    comando = k.get("comando")
    try:
        partes = [x for x in shlex.split(comando if isinstance(comando, str) and comando.strip() else info["exe"],
                                         posix=(os.name != "nt"))] or [info["exe"]]
    except ValueError:
        return None
    exe = shutil.which(partes[0].strip('"'))
    if not exe:
        casa = Path.home()
        for rel in info["rutas"]:
            cand = Path(rel) if rel.startswith("/") else casa / rel
            if cand.exists():
                exe = str(cand)
                break
    return [exe] + partes[1:] if exe else None


def cli_listo(ctx, clave):
    k = ctx.conf.get(clave) or {}
    return bool(k.get("activo") and cli_cmd(clave, k))


def _lanzar(ctx, clave, args, entrada, cwd=None):
    info, k = CLIS[clave], ctx.conf.get(clave) or {}
    if not k.get("activo"):
        raise MotorApagado("%s está desactivado en bishop.json (%s.activo)." % (info["nombre"], clave))
    cmd = cli_cmd(clave, k)
    if not cmd:
        raise MotorApagado("No encuentro el comando %s. Pon la ruta completa en bishop.json (%s.comando)." % (info["exe"], clave))
    entrada_kw = {"input": entrada} if entrada is not None else {"stdin": subprocess.DEVNULL}   # sin entrada, que no espere al teclado
    r = subprocess.run(cmd + args, **entrada_kw, cwd=str(_carpeta_trabajo(ctx, k, cwd)), capture_output=True,
                       text=True, encoding="utf-8", errors="replace", timeout=int(k.get("segundos", 300)), **sin_ventana())
    salida, error = (r.stdout or "").strip(), (r.stderr or "").strip()
    if r.returncode != 0:
        _comprobar_limite(info["nombre"], (error + "\n" + salida).strip(), ctx.ahora())
    if r.returncode != 0 or not salida:
        raise RuntimeError(((error or salida) or "%s terminó con código %s" % (info["exe"], r.returncode))[:400])
    return salida


def _pedir_prompt(prompt):
    if not isinstance(prompt, str) or not prompt.strip():
        raise ValueError("falta el texto de la pregunta")
    return prompt


def preguntar_codex(ctx, prompt, cwd=None, imagenes=()):
    """ChatGPT con la cuenta de la suscripción: `codex exec` sin escribir nada (sandbox de solo lectura), prompt por stdin."""
    prompt = _pedir_prompt(prompt)
    modelo = (ctx.conf.get("codex") or {}).get("modelo") or ""
    args = ["exec", "--skip-git-repo-check", "--sandbox", "read-only"] + (["-m", modelo] if modelo else [])
    for i in imagenes:              # adjuntos: `--image ruta` (por verificar en el equipo con `codex exec --help`)
        args += ["--image", str(i)]
    args += ["-"]
    return _lanzar(ctx, "codex", args, prompt, cwd)


def preguntar_antigravity(ctx, prompt, cwd=None):
    """Antigravity con la cuenta de Google: `agy -p` (modo sin interfaz). El prompt va como argumento."""
    prompt = _pedir_prompt(prompt)
    if len(prompt) > MAX_ARGUMENTO:
        raise ValueError("La pregunta es demasiado larga para Antigravity (máximo %d caracteres)." % MAX_ARGUMENTO)
    modelo = (ctx.conf.get("antigravity") or {}).get("modelo") or ""
    return _lanzar(ctx, "antigravity", (["--model", modelo] if modelo else []) + ["-p", prompt], None, cwd)


def ollama_ok(ctx):
    """Nombres de los modelos de Ollama, o None si está desactivado, apagado o no responde."""
    o = ctx.conf["ollama"]
    if not o.get("activo", True):
        return None
    try:
        with urllib.request.urlopen(o["url"] + "/api/tags", timeout=2) as r:
            return [m["name"] for m in json.load(r).get("models", [])]
    except urllib.error.HTTPError as e:
        e.close()
        return None
    except Exception:
        return None


def preguntar_ollama(ctx, mensajes, modelo=None):
    o = ctx.conf["ollama"]
    if not o.get("activo", True):
        raise MotorApagado("Ollama está desactivado en bishop.json (ollama.activo).")
    if not isinstance(mensajes, list) or not mensajes or not all(isinstance(m, dict) for m in mensajes):
        raise ValueError("messages debe ser una lista de mensajes {role, content}")
    if modelo is not None and not isinstance(modelo, str):
        raise ValueError("model debe ser un texto")
    req = urllib.request.Request(o["url"] + "/api/chat", method="POST", headers={"Content-Type": "application/json"},
                                 data=json.dumps({"model": modelo or o["modelo"], "stream": False, "messages": mensajes}).encode("utf-8"))
    try:
        with urllib.request.urlopen(req, timeout=180) as r:
            texto = json.load(r)["message"]["content"]
    except urllib.error.HTTPError as e:
        e.close()
        raise RuntimeError("Ollama respondió %s %s" % (e.code, e.reason))
    except (OSError, http.client.HTTPException) as e:      # sin conexión, tiempo agotado o corte a mitad de la respuesta
        raise RuntimeError("No consigo hablar con Ollama (¿está abierto?): %s" % getattr(e, "reason", e))
    except (ValueError, KeyError, TypeError):
        raise RuntimeError("Ollama devolvió una respuesta que no entiendo.")
    if not isinstance(texto, str):
        raise RuntimeError("Ollama devolvió una respuesta que no entiendo.")
    return texto
