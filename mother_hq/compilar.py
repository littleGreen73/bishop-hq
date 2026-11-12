"""Compilar al wiki: lanza Claude Code en la bóveda de conocimiento con la operación Compilar de su AGENTS.md."""
import subprocess
import threading
import time
from datetime import datetime

from . import conocimiento, registro
from .ia import claude_cmd, sin_ventana

PROMPT = """Eres el agente de la bóveda {boveda}. Lee AGENTS.md y aplica la operación «Compilar» SOLO a estas fuentes de raw/ (rutas relativas a la bóveda):

{lista}

Reglas para esta ejecución (vienen del panel Madre CG):
- No muevas, renombres ni edites nada de raw/. Si AGENTS.md dice que clasifiques raw/inbox en subcarpetas, sáltate ese paso.
- Cada nota que crees o actualices debe citar en `fuentes:` la ruta exacta de arriba (por ejemplo raw/inbox/x.md). Así el panel la da por compilada.
- Antes de crear una nota, busca si ya existe y actualízala. No dupliques.
- Si una fuente no merece nota (personal, duplicada, vacía o de un cliente), no la compiles: apúntala con el motivo en revisar/compilacion-{hoy}.md.
- Actualiza index.md y añade UNA línea a log.md con el formato: {hoy} · fuentes procesadas · notas creadas · notas actualizadas.
- Si la carpeta es un repo git, haz un commit: «compilación {hoy}: <n> fuentes, <n> notas». No hagas push.
- Todo en español.

Al terminar, responde en 6 líneas como mucho: fuentes procesadas, notas creadas, notas actualizadas y lo que haya ido a revisar/."""

HERRAMIENTAS = ("Read,Write,Edit,MultiEdit,Glob,Grep,LS,Bash(git status:*),Bash(git add:*),"
                "Bash(git commit:*),Bash(git diff:*),Bash(git log:*)")


def trabajo_publico(ctx):
    with ctx.candado_trabajo:
        t = dict(ctx.trabajo)
    t.pop("proc", None)
    if t.get("estado") == "corriendo":
        t["segundos"] = int(time.time() - t["t0"])
    return t


def lanzar(ctx, archivos):
    c = ctx.conf
    k = c["claude"]
    kb = ctx.raiz / c["conocimiento"]
    if not kb.is_dir():
        raise ValueError("no encuentro la bóveda %s" % c["conocimiento"])
    if not k.get("activo"):
        raise ValueError("El puente de Claude está desactivado en mother_hq.json (claude.activo).")
    cmd = claude_cmd(k)
    if not cmd:
        raise ValueError("No encuentro el comando claude. Pon la ruta completa en mother_hq.json (claude.comando).")
    pend = {x["archivo"] for x in conocimiento.boveda(ctx, kb)["pendientes"]}
    archivos = [a for a in (archivos or sorted(pend)) if a in pend]
    if not archivos:
        raise ValueError("No hay nada por compilar.")
    for a in archivos:
        conocimiento.ruta_raw(ctx, a)
    with ctx.candado_trabajo:
        if ctx.trabajo.get("estado") == "corriendo":
            raise ValueError("Ya hay una compilación en marcha.")
        rels = [str(ctx.ruta_segura(a).relative_to(kb.resolve())).replace("\\", "/") for a in archivos]
        prompt = PROMPT.format(boveda=kb.name, hoy=ctx.hoy().isoformat(), lista="\n".join("- " + r for r in rels))
        proc = subprocess.Popen(cmd + ["-p", "--permission-mode", "acceptEdits", "--allowedTools", HERRAMIENTAS],
                                cwd=str(kb), stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                text=True, encoding="utf-8", errors="replace", **sin_ventana())
        ctx.trabajo.clear()
        ctx.trabajo.update(estado="corriendo", fuentes=archivos, t0=time.time(),
                           inicio=datetime.now().isoformat(timespec="seconds"), antes=len(pend), proc=proc)
    segundos = int(c.get("compilar", {}).get("segundos", 1800))
    threading.Thread(target=_esperar, args=(ctx, proc, prompt, segundos, kb), daemon=True).start()
    return trabajo_publico(ctx)


def _esperar(ctx, proc, prompt, segundos, kb):
    try:
        out, err = proc.communicate(prompt, timeout=segundos)
        cancelado = ctx.trabajo.get("cancelado")
        ok = proc.returncode == 0 and not cancelado
        estado_f = "cancelado" if cancelado else ("hecho" if ok else "error")
        salida = (out or "").strip() or (err or "").strip() or "claude terminó con código %s" % proc.returncode
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.communicate()
        estado_f = "error"
        salida = "Se pasó de %d min y lo he parado. Sube compilar.segundos en mother_hq.json." % (segundos // 60)
    except Exception as e:
        estado_f, salida = "error", str(e)
    with ctx.candado_trabajo:
        fuentes, antes = ctx.trabajo.get("fuentes", []), ctx.trabajo.get("antes", 0)
    try:
        despues = len(conocimiento.boveda(ctx, kb)["pendientes"])
    except Exception:
        despues = antes
    with ctx.candado_trabajo:
        ctx.trabajo.clear()
        ctx.trabajo.update(estado=estado_f, fuentes=fuentes, fin=datetime.now().isoformat(timespec="seconds"),
                           antes=antes, despues=despues, salida=salida[-4000:])
    registro.apuntar(ctx, accion="compilacion", estado=estado_f, fuentes=fuentes,
                     resultado="%d → %d por compilar" % (antes, despues))
    ctx.invalidar()


def cancelar(ctx):
    with ctx.candado_trabajo:
        p = ctx.trabajo.get("proc")
        if ctx.trabajo.get("estado") != "corriendo" or not p:
            raise ValueError("No hay ninguna compilación en marcha.")
        ctx.trabajo["cancelado"] = True
        p.kill()
