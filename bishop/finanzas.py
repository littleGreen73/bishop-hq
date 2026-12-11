"""Finanzas en solo lectura (Fase 5b): un resumen que vive en tu Google Sheets, sin escribir nunca en él.

`finanzas.fuente` es una de dos cosas:
- La dirección CSV de una hoja publicada (Archivo → Compartir → Publicar en la web → CSV). Ojo: quien tenga ese enlace puede
  leer la hoja, así que conviene publicar solo una pestaña de resumen, sin nombres de cuentas.
- Un fichero .csv del equipo (exportado o sincronizado). Es lo más privado.

Formato: dos columnas, etiqueta y valor (por ejemplo «Patrimonio, 48.250 €»). La primera fila se salta si es una cabecera. Los
valores se enseñan tal cual vienen. Se guarda en memoria `finanzas.minutos` para no pedirlo en cada vista. Estos datos no van a
ningún modelo ni al MCP.
"""
import csv
import io
import threading
import time
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit

MAX_BYTES, MAX_FILAS, MAX_TEXTO, ESPERA = 1024 * 1024, 30, 80, 10
_cache, _candado = {}, threading.Lock()


def _conf(ctx):
    c = ctx.conf.get("finanzas")
    return c if isinstance(c, dict) else {}


def _minutos(ctx):
    m = _conf(ctx).get("minutos", 30)
    return m if isinstance(m, int) and not isinstance(m, bool) and 1 <= m <= 1440 else 30


def _es_url(f):
    return f.lower().startswith(("http://", "https://"))


def _bajar(url):
    p = urlsplit(url)
    if p.scheme.lower() != "https" or not p.netloc:
        raise ValueError("La dirección tiene que ser https.")
    req = urllib.request.Request(url, headers={"User-Agent": "Bishop"})
    with urllib.request.urlopen(req, timeout=ESPERA) as r:
        crudo = r.read(MAX_BYTES + 1)
    if len(crudo) > MAX_BYTES:
        raise ValueError("La hoja publicada es demasiado grande para un resumen (más de 1 MB).")
    return crudo


def _leer_fichero(f):
    p = Path(f).expanduser()
    if not p.is_file():
        raise ValueError("No encuentro el fichero %s." % p)
    if p.stat().st_size > MAX_BYTES:
        raise ValueError("El fichero es demasiado grande para un resumen (más de 1 MB).")
    return p.read_bytes()


def _numero(v):
    t = v.replace("€", "").replace("%", "").replace(" ", "").replace(" ", "").replace(".", "").replace(",", ".")
    try:
        float(t)
        return True
    except ValueError:
        return False


def filas(crudo):
    """[[etiqueta, valor]] de un CSV de dos columnas (coma o punto y coma). La cabecera se salta."""
    texto = crudo.decode("utf-8-sig", "replace")
    muestra = "\n".join(texto.splitlines()[:10])
    sep = max((";", "\t", ","), key=lambda c: (muestra.count(c), c != ","))     # a igualdad, «;»: «48.250,00 €» lleva coma
    out = []
    for fila in csv.reader(io.StringIO(texto), delimiter=sep):
        celdas = [" ".join(c.split())[:MAX_TEXTO] for c in fila]
        if len(celdas) < 2 or not celdas[0] or not celdas[1]:
            continue
        out.append([celdas[0], celdas[1]])
    if out and not _numero(out[0][1]) and len(out) > 1 and _numero(out[1][1]):
        out = out[1:]                          # «Concepto, Valor»
    return out[:MAX_FILAS]


def ver(ctx, forzar=False):
    """{configurado, ok, motivo, origen (hoja o fichero), filas, leido}."""
    fuente = _conf(ctx).get("fuente")
    if not isinstance(fuente, str) or not fuente.strip():
        return {"configurado": False, "ok": False, "motivo": "", "origen": "", "filas": [], "leido": ""}
    fuente = fuente.strip()
    origen = "hoja" if _es_url(fuente) else "fichero"
    with _candado:
        c = _cache.get(fuente)
        if c and not forzar and time.time() - c[0] < _minutos(ctx) * 60:
            return dict(c[1])
    try:
        r = {"configurado": True, "ok": True, "motivo": "", "origen": origen,
             "filas": filas(_bajar(fuente) if origen == "hoja" else _leer_fichero(fuente))}
        if not r["filas"]:
            r.update(ok=False, motivo="La hoja no tiene filas de dos columnas (etiqueta y valor).")
    except (ValueError, OSError) as e:
        r = {"configurado": True, "ok": False, "motivo": str(e)[:200], "origen": origen, "filas": []}
    r["leido"] = time.strftime("%H:%M")
    with _candado:
        _cache[fuente] = (time.time(), r)
    return dict(r)
