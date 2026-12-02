"""Motores de IA locales: Claude Code (claude -p) y Ollama."""
import http.client
import json
import os
import shlex
import shutil
import subprocess
import urllib.error
import urllib.request
from pathlib import Path


class MotorApagado(ValueError):
    """Claude u Ollama están desactivados en la configuración o no se encuentran."""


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


def preguntar_claude(ctx, prompt):
    k = ctx.conf["claude"]
    if not k.get("activo"):
        raise MotorApagado("El puente de Claude está desactivado en mother_hq.json (claude.activo).")
    cmd = claude_cmd(k)
    if not cmd:
        raise MotorApagado("No encuentro el comando claude. Pon la ruta completa en mother_hq.json (claude.comando).")
    if not isinstance(prompt, str) or not prompt.strip():
        raise ValueError("falta el texto de la pregunta")
    r = subprocess.run(cmd + ["-p"], input=prompt, cwd=str(ctx.raiz / k.get("carpeta", "")), capture_output=True,
                       text=True, encoding="utf-8", errors="replace", timeout=int(k.get("segundos", 300)), **sin_ventana())
    salida = (r.stdout or "").strip()
    if r.returncode != 0 and not salida:
        raise RuntimeError((r.stderr or "claude terminó con código %s" % r.returncode).strip()[:400])
    return salida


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
        raise MotorApagado("Ollama está desactivado en mother_hq.json (ollama.activo).")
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
