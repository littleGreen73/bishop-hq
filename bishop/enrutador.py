"""Enrutador único de IA: elige proveedor, salta los agotados y pasa al siguiente si uno falla.

Cadena por defecto Claude → ChatGPT (Codex) → Antigravity → Ollama; Ollama es siempre el último recurso. Cada llamada
queda en un registro de uso SQLite (`datos/uso.sqlite`, solo biblioteca estándar: igual en macOS y Windows) con el que se
estima el uso de Claude en las últimas 5 horas. A partir de `ia.reserva_claude` (80 % por defecto) Claude solo atiende
código y documentos. Un proveedor que avisa de límite queda agotado hasta la hora que diga (si no la dice, 1 hora;
Antigravity, hasta el día siguiente) y el bot de Telegram avisa una vez.
"""
import sqlite3
import subprocess
import threading
import time
from datetime import datetime, timedelta

from . import bovedas, ia, vision

ARCHIVO = "uso.sqlite"
PROVEEDORES = ("claude", "chatgpt", "antigravity", "ollama")
NOMBRES = {"claude": "Claude", "chatgpt": "ChatGPT", "antigravity": "Antigravity", "ollama": "Ollama"}
TIPOS = ("general", "codigo", "documento", "rapido")
CADENA_DEF = ["claude", "chatgpt", "antigravity", "ollama"]
VENTANA_CLAUDE = timedelta(hours=5)
ESPERA_AGOTADO = timedelta(hours=1)
MAX_LLAMADAS = 20000            # filas que se conservan en el registro
FMT = "%Y-%m-%dT%H:%M:%S"
SISTEMA = "Eres BISHOP, el asistente personal del usuario de BISHOP. Responde en español, breve y directo."

_candado = threading.Lock()


# ------------------------------------------------------------------ registro de uso (SQLite)

def _conectar(ctx):
    ctx.datos.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(ctx.datos / ARCHIVO), timeout=10)
    con.execute("CREATE TABLE IF NOT EXISTS llamadas (id INTEGER PRIMARY KEY, cuando TEXT NOT NULL, proveedor TEXT NOT NULL,"
                " tipo TEXT NOT NULL, ok INTEGER NOT NULL, segundos REAL NOT NULL, motivo TEXT NOT NULL DEFAULT '')")
    con.execute("CREATE INDEX IF NOT EXISTS llamadas_cuando ON llamadas (proveedor, cuando)")
    con.execute("CREATE TABLE IF NOT EXISTS proveedores (proveedor TEXT PRIMARY KEY, agotado_hasta TEXT NOT NULL DEFAULT '',"
                " ultimo_error TEXT NOT NULL DEFAULT '', avisado INTEGER NOT NULL DEFAULT 1)")
    return con


def _con(ctx, fn, leer=False):
    """Ejecuta fn(conexión) en una transacción. Para leer, si el registro aún no existe no se crea (leer no escribe)."""
    if leer and not (ctx.datos / ARCHIVO).exists():
        return fn(None)
    with _candado:
        con = _conectar(ctx)
        try:
            with con:
                return fn(con)
        finally:
            con.close()


def anotar(ctx, proveedor, tipo, ok, segundos, motivo=""):
    def f(con):
        con.execute("INSERT INTO llamadas (cuando, proveedor, tipo, ok, segundos, motivo) VALUES (?, ?, ?, ?, ?, ?)",
                    (ctx.ahora().strftime(FMT), proveedor, tipo, 1 if ok else 0, round(float(segundos), 2), str(motivo)[:300]))
        con.execute("DELETE FROM llamadas WHERE id <= (SELECT MAX(id) FROM llamadas) - ?", (MAX_LLAMADAS,))
    _con(ctx, f)


def _marcar_agotado(ctx, proveedor, hasta, error):
    def f(con):
        con.execute("INSERT INTO proveedores (proveedor, agotado_hasta, ultimo_error, avisado) VALUES (?, ?, ?, 0) "
                    "ON CONFLICT(proveedor) DO UPDATE SET agotado_hasta = excluded.agotado_hasta, "
                    "ultimo_error = excluded.ultimo_error, avisado = 0", (proveedor, hasta.strftime(FMT), str(error)[:300]))
    _con(ctx, f)


def _anotar_error(ctx, proveedor, error):
    def f(con):
        con.execute("INSERT INTO proveedores (proveedor, ultimo_error) VALUES (?, ?) "
                    "ON CONFLICT(proveedor) DO UPDATE SET ultimo_error = excluded.ultimo_error", (proveedor, str(error)[:300]))
    _con(ctx, f)


def _fila_proveedores(ctx):
    return _con(ctx, lambda con: {} if con is None else {
        p: {"agotado_hasta": h, "ultimo_error": e, "avisado": bool(a)}
        for p, h, e, a in con.execute("SELECT proveedor, agotado_hasta, ultimo_error, avisado FROM proveedores")}, leer=True)


def _contar(ctx, desde):
    return _con(ctx, lambda con: {} if con is None else dict(con.execute(
        "SELECT proveedor, COUNT(*) FROM llamadas WHERE cuando >= ? GROUP BY proveedor", (desde.strftime(FMT),)).fetchall()), leer=True)


def _hasta(texto):
    try:
        return datetime.strptime(texto, FMT) if texto else None
    except ValueError:
        return None


# ------------------------------------------------------------------ configuración

def _conf(ctx):
    c = ctx.conf.get("ia") if isinstance(ctx.conf.get("ia"), dict) else {}
    cadena = [p for p in c.get("cadena", CADENA_DEF) if p in PROVEEDORES] if isinstance(c.get("cadena"), list) else list(CADENA_DEF)
    cadena = list(dict.fromkeys(cadena))
    cadena = [p for p in cadena if p != "ollama"] + ["ollama"]        # Ollama, siempre el último recurso
    reserva = c.get("reserva_claude", 80)
    reserva = reserva if isinstance(reserva, int) and not isinstance(reserva, bool) and 1 <= reserva <= 100 else 80
    tope = c.get("claude_llamadas", 40)
    tope = tope if isinstance(tope, int) and not isinstance(tope, bool) and tope >= 1 else 40
    return cadena, reserva, tope


def listo(ctx, p):
    if p == "claude":
        return ia.claude_listo(ctx)
    if p == "chatgpt":
        return ia.cli_listo(ctx, "codex")
    if p == "antigravity":
        return ia.cli_listo(ctx, "antigravity")
    return bool(ctx.conf["ollama"].get("activo", True))


VISION = ("ollama", "chatgpt", "claude")       # los que ven imágenes, en este orden: primero el local


def listo_vision(ctx, p):
    if p == "ollama":
        return listo(ctx, p) and bool(_modelo_vision(ctx))
    return p in VISION and listo(ctx, p)


def _modelo_vision(ctx):
    m = ctx.conf["ollama"].get("modelo_vision")
    return m.strip() if isinstance(m, str) else ""


def _llamar_imagen(ctx, p, prompt, imagenes):
    if p == "ollama":
        if not _modelo_vision(ctx):
            raise ia.MotorApagado("Falta un modelo de Ollama con visión (ollama.modelo_vision).")
        return ia.preguntar_ollama(ctx, [{"role": "user", "content": prompt, "images": [vision.base64(i) for i in imagenes]}],
                                   _modelo_vision(ctx))
    if p == "chatgpt":
        return ia.preguntar_codex(ctx, prompt, imagenes[0].parent, imagenes)
    if p == "claude":           # Claude Code lee la imagen con su herramienta de lectura: arranca en su carpeta
        rutas = "\n".join(str(i) for i in imagenes)
        return ia.preguntar_claude(ctx, prompt + "\n\nLee y mira esta imagen antes de responder:\n" + rutas, imagenes[0].parent)
    raise ia.MotorApagado("%s no ve imágenes." % NOMBRES[p])


def _llamar(ctx, p, prompt, boveda=None, imagenes=None):
    """boveda: los CLI arrancan en ella (y leen su CLAUDE.md, AGENTS.md o GEMINI.md); a Ollama se le pasa su CONTEXTO.md."""
    if imagenes:
        return _llamar_imagen(ctx, p, prompt, imagenes)
    cwd = bovedas.cwd(ctx, boveda)
    if p == "claude":
        return ia.preguntar_claude(ctx, prompt, cwd)
    if p == "chatgpt":
        return ia.preguntar_codex(ctx, prompt, cwd)
    if p == "antigravity":
        return ia.preguntar_antigravity(ctx, prompt, cwd)
    contexto = bovedas.texto_contexto(ctx, boveda) if boveda else ""
    sistema = SISTEMA + ("\n\nContexto del proyecto (%s):\n%s" % (boveda, contexto) if contexto else "")
    return ia.preguntar_ollama(ctx, [{"role": "system", "content": sistema}, {"role": "user", "content": prompt}])


def _reinicio_por_defecto(p, ahora):
    if p == "antigravity":          # su cuota gratis es diaria o semanal: se vuelve a probar al día siguiente
        return (ahora + timedelta(days=1)).replace(hour=0, minute=5, second=0, microsecond=0)
    return ahora + ESPERA_AGOTADO


# ------------------------------------------------------------------ estado y uso

def uso(ctx):
    """Cómo está cada proveedor: listo, agotado hasta, último error, llamadas de hoy y de las últimas 5 h, y el uso estimado de Claude."""
    ahora = ctx.ahora()
    cadena, reserva, tope = _conf(ctx)
    filas = _fila_proveedores(ctx)
    hoy = _contar(ctx, ahora.replace(hour=0, minute=0, second=0, microsecond=0))
    cinco = _contar(ctx, ahora - VENTANA_CLAUDE)
    out = []
    for p in PROVEEDORES:
        f = filas.get(p, {})
        hasta = _hasta(f.get("agotado_hasta", ""))
        x = {"id": p, "n": NOMBRES[p], "listo": listo(ctx, p), "orden": cadena.index(p) + 1 if p in cadena else 0,
             "agotado_hasta": hasta.strftime(FMT) if hasta and hasta > ahora else "", "ultimo_error": f.get("ultimo_error", ""),
             "hoy": hoy.get(p, 0), "ultimas_5h": cinco.get(p, 0)}
        if p == "claude":
            x.update(uso_pct=min(100, round(100 * cinco.get(p, 0) / tope)), reserva=reserva, tope=tope)
        out.append(x)
    return {"proveedores": out, "cadena": cadena}


def _uso_claude(ctx, tope):
    return 100 * _contar(ctx, ctx.ahora() - VENTANA_CLAUDE).get("claude", 0) / tope


def _hhmm(d, ahora):
    return d.strftime("%H:%M") if d.date() == ahora.date() else d.strftime("%d/%m %H:%M")


# ------------------------------------------------------------------ preguntar

def preguntar(ctx, prompt, tipo="general", proveedor="auto", boveda=None, imagenes=None, solo_local=False):
    """Con `imagenes` (rutas) solo responden los que ven imágenes, Ollama primero; `solo_local` deja solo Ollama."""
    if imagenes:
        imagenes = [vision.preparar(ctx, i) for i in imagenes]
        tipo = "imagen"
    """Respuesta del primer proveedor que pueda: {text, proveedor, nombre, motivo, saltados}. Lanza si nadie responde."""
    if not isinstance(prompt, str) or not prompt.strip():
        raise ValueError("falta el texto de la pregunta")
    if tipo is None:
        tipo = "general"
    if tipo not in TIPOS and not (tipo == "imagen" and imagenes):
        raise ValueError("tipo debe ser uno de: %s" % ", ".join(TIPOS))
    if proveedor is None:
        proveedor = "auto"
    if proveedor != "auto" and proveedor not in PROVEEDORES:
        raise ValueError("proveedor debe ser auto o uno de: %s" % ", ".join(PROVEEDORES))
    if boveda not in (None, ""):
        bovedas.ruta(ctx, boveda)               # una bóveda que no existe es un error de quien llama, no de un proveedor
    cadena, reserva, tope = _conf(ctx)
    if imagenes:
        orden = ["ollama"] if solo_local else ([proveedor] if proveedor != "auto" else list(VISION))
        if proveedor != "auto" and proveedor not in VISION:
            raise ValueError("%s no ve imágenes." % NOMBRES[proveedor])
    elif proveedor != "auto":
        orden = [proveedor]
    elif tipo == "rapido":                      # rápido y privado: primero el modelo local
        orden = ["ollama"] + [p for p in cadena if p != "ollama"]
    else:
        orden = cadena
    filas = _fila_proveedores(ctx)
    saltados = []
    ultimo = None
    for p in orden:
        ahora = ctx.ahora()
        if proveedor == "auto" and not (listo_vision(ctx, p) if imagenes else listo(ctx, p)):
            saltados.append({"proveedor": p, "motivo": "no está conectado"})
            continue
        hasta = _hasta(filas.get(p, {}).get("agotado_hasta", ""))
        if hasta and hasta > ahora and proveedor == "auto":
            saltados.append({"proveedor": p, "motivo": "agotado hasta las %s" % _hhmm(hasta, ahora)})
            continue
        if p == "claude" and proveedor == "auto" and tipo not in ("codigo", "documento"):
            pct = _uso_claude(ctx, tope)
            if pct >= reserva:
                saltados.append({"proveedor": p, "motivo": "reservado para código y documentos (%d %% usado)" % pct})
                continue
        t0 = time.monotonic()
        try:
            texto = _llamar(ctx, p, prompt, boveda, imagenes) if imagenes else _llamar(ctx, p, prompt, boveda)
        except ia.Agotado as e:
            hasta = e.hasta if e.hasta and e.hasta > ahora else _reinicio_por_defecto(p, ahora)
            _marcar_agotado(ctx, p, hasta, e)
            anotar(ctx, p, tipo, False, time.monotonic() - t0, "agotado")
            saltados.append({"proveedor": p, "motivo": "se acaba de agotar; vuelve a las %s" % _hhmm(hasta, ahora)})
            ultimo = e
            continue
        except ia.MotorApagado as e:
            saltados.append({"proveedor": p, "motivo": "no está conectado"})
            ultimo = e
            continue
        except subprocess.TimeoutExpired as e:
            anotar(ctx, p, tipo, False, time.monotonic() - t0, "tardó demasiado")
            _anotar_error(ctx, p, "tardó demasiado en responder")
            saltados.append({"proveedor": p, "motivo": "tardó demasiado"})
            ultimo = e
            continue
        except (RuntimeError, OSError, ValueError) as e:
            anotar(ctx, p, tipo, False, time.monotonic() - t0, str(e))
            _anotar_error(ctx, p, e)
            saltados.append({"proveedor": p, "motivo": "falló: %s" % " ".join(str(e).split())[:120]})
            ultimo = e
            continue
        anotar(ctx, p, tipo, True, time.monotonic() - t0)
        motivo = ""
        if saltados:
            s = saltados[-1]
            motivo = "↪ %s %s → responde %s" % (NOMBRES[s["proveedor"]], s["motivo"], NOMBRES[p])
        return {"text": texto, "proveedor": p, "nombre": NOMBRES[p], "motivo": motivo, "saltados": saltados}
    resumen = " · ".join("%s %s" % (NOMBRES[s["proveedor"]], s["motivo"]) for s in saltados)
    if proveedor != "auto":                     # un proveedor concreto: su propio error, tal cual
        if ultimo is not None:
            raise ultimo
        raise ia.MotorApagado("%s no está conectado." % NOMBRES[proveedor])
    raise RuntimeError("Ningún proveedor de IA ha respondido: %s" % resumen)


# ------------------------------------------------------------------ avisos (Telegram)

def agotados_por_avisar(ctx):
    """Proveedores que se han agotado y de los que aún no se ha avisado: [{proveedor, nombre, hasta}]."""
    ahora = ctx.ahora()
    out = []
    for p, f in sorted(_fila_proveedores(ctx).items()):
        hasta = _hasta(f["agotado_hasta"])
        if not f["avisado"] and hasta and hasta > ahora:
            out.append({"proveedor": p, "nombre": NOMBRES.get(p, p), "hasta": _hhmm(hasta, ahora)})
    return out


def agotado_avisado(ctx, proveedor):
    _con(ctx, lambda con: con.execute("UPDATE proveedores SET avisado = 1 WHERE proveedor = ?", (proveedor,)))


def texto_uso(ctx):
    """Resumen corto para Telegram (/uso)."""
    u = uso(ctx)
    lineas = ["Uso de la IA · cadena: %s" % " → ".join(NOMBRES[p] for p in u["cadena"])]
    for x in u["proveedores"]:
        estado = ("agotado hasta %s" % x["agotado_hasta"][11:16]) if x["agotado_hasta"] else ("listo" if x["listo"] else "sin conectar")
        extra = " · %d %% de las últimas 5 h (reserva al %d %%)" % (x["uso_pct"], x["reserva"]) if x["id"] == "claude" else ""
        lineas.append("%s: %s · hoy %d%s" % (x["n"], estado, x["hoy"], extra))
    return "\n".join(lineas)
