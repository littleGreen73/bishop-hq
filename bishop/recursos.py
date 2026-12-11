"""Recursos (enlaces) con estado de consulta: que lo guardado «para luego» no se pudra.

- **Captura**: un mensaje de Telegram que es un enlace (con o sin texto) se guarda en
  `<conocimiento>/raw/enlaces/AAAA-MM-DD-dominio-ruta.md` con `estado: por-ver`. Un enlace repetido no se duplica.
- **Estado**: por-ver → visto → útil (o descartado), en la cabecera de la nota, que se ve igual en Obsidian. Lo útil sigue en
  raw/, así que entra en el embudo de siempre: captado → por compilar → wiki.
- **Aviso**: en Semana, los enlaces con más de 14 días sin abrir.
- **Propuesta**: Ollama, en local, propone categoría y un resumen de una línea a partir del enlace y la nota (no se descarga la
  página: el servidor no sale a internet por un enlace que llegó por un mensaje).
"""
import json
import re
from datetime import date
from urllib.parse import urlsplit

from . import datos, ia
from .md import fecha_de, frontmatter, leer, listar, mdate, rel

CARPETA = ("raw", "enlaces")
ESTADOS = ("por-ver", "visto", "util", "descartado")
DIAS_VIEJO, MAX_LISTA, MAX_NOTA, MAX_URL = 14, 200, 500, 2000
RE_URL = re.compile(r"https?://[^\s<>\"']+", re.I)


def _carpeta(ctx):
    return ctx.raiz / ctx.conf["conocimiento"] / CARPETA[0] / CARPETA[1]


def url_de(texto):
    """(url, resto del texto) si el mensaje empieza por un enlace o es casi solo un enlace; si no, None."""
    t = (texto or "").strip()
    m = RE_URL.search(t)
    if not m or len(m.group(0)) > MAX_URL:
        return None
    resto = (t[:m.start()] + " " + t[m.end():]).strip()
    if m.start() > 0 and len(resto) > 200:          # un texto largo que lleva un enlace dentro no es «guardar un enlace»
        return None
    url = m.group(0).rstrip(".,;:!?)»")
    p = urlsplit(url)
    if p.scheme.lower() not in ("http", "https") or not p.netloc:
        return None
    return url, " ".join(resto.split())[:MAX_NOTA]


def _slug(url):
    p = urlsplit(url)
    base = (p.netloc.lower().replace("www.", "") + p.path).translate(str.maketrans("áéíóúüñ", "aeiouun"))
    return re.sub(r"[^a-z0-9]+", "-", base.lower()).strip("-")[:60] or "enlace"


def _titulo(url):
    p = urlsplit(url)
    ruta = [x for x in p.path.split("/") if x]
    return (p.netloc.lower().replace("www.", "") + (" · " + ruta[-1].replace("-", " ")[:60] if ruta else ""))[:100]


def _cita(v):
    """Entre comillas dobles (así valen los dos puntos de una URL) y sin comillas dobles dentro ni saltos de línea."""
    return '"%s"' % " ".join(v.replace('"', "'").split())


def _s(v):
    return v if isinstance(v, str) else ""          # una clave vacía de la cabecera llega como lista vacía


def lista(ctx):
    """Los enlaces guardados: [{id, url, titulo, nota, estado, fecha, visto, categoria, resumen}] (los más nuevos primero)."""
    c = _carpeta(ctx)
    out = []
    for p in listar(c, "*.md") if c.is_dir() else []:
        props, cuerpo = frontmatter(leer(p))
        url = _s(props.get("url"))
        if not url:
            continue
        estado = props.get("estado") if props.get("estado") in ESTADOS else "por-ver"
        out.append({"id": rel(ctx.raiz, p), "url": url[:MAX_URL], "titulo": (_s(props.get("titulo")) or _titulo(url))[:120],
                    "nota": " ".join(re.sub(r"^#.*$", "", cuerpo, flags=re.M).split())[:MAX_NOTA],
                    "estado": estado, "fecha": str(_s(props.get("fecha")) or fecha_de(p.name) or mdate(p) or "")[:10],
                    "visto": _s(props.get("visto"))[:10], "categoria": _s(props.get("categoria"))[:40],
                    "resumen": _s(props.get("resumen"))[:200]})
    out.sort(key=lambda x: (x["fecha"], x["id"]), reverse=True)
    return out[:MAX_LISTA]


def ver(filas, hoy):
    """Para el panel: la lista con los días que lleva cada uno y cuántos hay por estado y sin abrir hace más de 14 días."""
    out = []
    for x in filas:
        try:
            dias = (hoy - date.fromisoformat(x["fecha"])).days
        except ValueError:
            dias = 0
        out.append(dict(x, dias=dias, viejo=x["estado"] == "por-ver" and dias > DIAS_VIEJO))
    cuenta = {e: sum(1 for x in out if x["estado"] == e) for e in ESTADOS}
    return {"lista": out, "cuenta": cuenta, "viejos": sum(1 for x in out if x["viejo"]),
            "sin_propuesta": sum(1 for x in out if not x["resumen"] and x["estado"] != "descartado")}


def capturar(ctx, url, nota="", origen="telegram"):
    """Guarda el enlace (o devuelve el que ya estaba). {id, nuevo, titulo}."""
    if not isinstance(url, str) or url_de(url) is None:
        raise ValueError("Eso no parece un enlace (http o https).")
    url = url_de(url)[0]
    if not isinstance(nota, str) or len(nota) > MAX_NOTA:
        raise ValueError("La nota, como mucho %d caracteres." % MAX_NOTA)
    previo = next((x for x in lista(ctx) if x["url"] == url), None)
    if previo:
        return {"id": previo["id"], "nuevo": False, "titulo": previo["titulo"]}
    c = _carpeta(ctx)
    c.mkdir(parents=True, exist_ok=True)
    hoy = ctx.hoy().isoformat()
    base = "%s-%s" % (hoy, _slug(url))
    p, n = c / (base + ".md"), 1
    while p.exists():
        n += 1
        p = c / ("%s-%d.md" % (base, n))
    titulo = _titulo(url)
    cuerpo = ("---\nfuente: enlace\norigen: %s\nurl: %s\ntitulo: %s\nfecha: %s\nestado: por-ver\nvisto: \ncategoria: \nresumen: \n---\n\n"
              "# %s\n\n%s\n" % (origen, _cita(url), _cita(titulo), hoy, titulo, " ".join(nota.split()) or url))
    datos._escribir(p, cuerpo.encode("utf-8"))
    return {"id": rel(ctx.raiz, p), "nuevo": True, "titulo": titulo}


def _ruta(ctx, rid):
    if not isinstance(rid, str) or not rid:
        raise ValueError("Ese enlace no existe.")
    p = ctx.ruta_segura(rid)
    if p.parent != _carpeta(ctx) or p.suffix.lower() != ".md" or not p.is_file():
        raise ValueError("Ese enlace no existe.")
    return p


def _poner(p, campos):
    """Cambia campos de la cabecera (los añade si faltan) sin tocar el resto de la nota."""
    crudo = p.read_bytes()
    texto = crudo.decode("utf-8-sig", "replace")
    m = re.match(r"^(---\r?\n)(.*?)(\r?\n---)", texto, re.S)
    if not m:
        raise ValueError("La nota del enlace no tiene cabecera.")
    cab = m.group(2)
    for k, v in campos.items():
        linea = "%s: %s" % (k, v)
        patron = re.compile(r"^%s:.*$" % k, re.M)
        cab = patron.sub(lambda _: linea, cab, count=1) if patron.search(cab) else cab + "\n" + linea
    nuevo = texto[:m.start(2)] + cab + texto[m.end(2):]
    datos._escribir(p, (b"\xef\xbb\xbf" if crudo.startswith(b"\xef\xbb\xbf") else b"") + nuevo.encode("utf-8"))


def marcar(ctx, rid, estado):
    if estado not in ESTADOS:
        raise ValueError("El estado tiene que ser uno de: %s." % ", ".join(ESTADOS))
    p = _ruta(ctx, rid)
    campos = {"estado": estado}
    if estado != "por-ver" and not _s(frontmatter(leer(p))[0].get("visto")):
        campos["visto"] = ctx.hoy().isoformat()
    _poner(p, campos)
    return estado


def proponer(ctx, maximo=5):
    """Ollama propone categoría y resumen de una línea para los que no lo tienen. Devuelve cuántos ha completado."""
    hechos = 0
    for x in [y for y in lista(ctx) if not y["resumen"] and y["estado"] != "descartado"][:maximo]:
        prompt = ("Te paso un enlace guardado para leer más tarde. Responde SOLO con un objeto JSON con dos claves: categoria (una o "
                  "dos palabras en español, p. ej. «IA», «Programación», «Salud», «Motos») y resumen (una línea en español de qué "
                  "parece ser, sin inventar: si no se sabe, dilo).\n\nEnlace: %s\nNota: %s" % (x["url"], x["nota"] or "(ninguna)"))
        try:
            r = ia.preguntar_ollama(ctx, [{"role": "user", "content": prompt}])
            m = re.search(r"\{.*\}", r, re.S)
            j = json.loads(m.group(0)) if m else None
        except (ia.MotorApagado, RuntimeError, ValueError, OSError):
            if hechos == 0:
                raise
            break
        if not isinstance(j, dict) or not isinstance(j.get("resumen"), str) or not j["resumen"].strip():
            continue
        cat = " ".join(str(j.get("categoria") or "").split())[:40]
        _poner(_ruta(ctx, x["id"]), {"categoria": _cita(cat), "resumen": _cita(" ".join(j["resumen"].split())[:200])})
        hechos += 1
    return hechos
