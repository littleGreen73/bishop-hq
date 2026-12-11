"""Mappy: bandeja de notas capturadas fuera de BISHOP, cada una con una propuesta para ordenarla.

Dos fuentes (decidido el 11 dic 2026):
- **Notas de Apple** (solo en macOS): la carpeta `mappy.bandeja_apple` («Bandeja»), leída con AppleScript (`osascript`).
  Una nota resuelta se mueve a `mappy.procesadas_apple` («Procesadas»).
- **Carpeta de ficheros** (macOS y Windows): `mappy.carpeta`, con `.md` y `.txt` (y fotos `.jpg`, `.png`, `.heic`, que se
  listan para leerlas con un proveedor con visión más adelante). Un fichero resuelto se mueve a su subcarpeta `Procesadas`.

La propuesta (acción, área, título, fecha y confianza) la hace Ollama en local: lo de la bandeja es privado y no sale del
equipo. Sin Ollama se usan unas reglas sencillas y la confianza baja. Nada se aplica sin que lo elijas: resolver crea la
tarea o el apunte, o copia la nota a `raw/inbox/` de la bóveda de conocimiento, o la archiva, y lo apunta en el registro.
"""
import hashlib
import html
import json
import re
import shutil
import subprocess
import sys
import threading
from datetime import date, datetime, timedelta
from html.parser import HTMLParser
from pathlib import Path

from . import datos, enrutador, ia, registro
from .md import leer

ARCHIVO_CACHE = "mappy.json"
EXT_TEXTO = (".md", ".txt")
EXT_FOTO = (".jpg", ".jpeg", ".png", ".heic")
ACCIONES = ("tarea", "apunte", "obsidian", "archivar")
MAX_TEXTO = 4000
MAX_PROPONER = 10               # notas que se proponen por llamada (Ollama tarda unos segundos en cada una)
SEP_NOTA, SEP_CAMPO = "\x1e", "\x1f"
RE_ID_APPLE = re.compile(r"^[A-Za-z0-9:/._\-]+$")
RE_NOMBRE_CARPETA = re.compile(r"^[^\"\\\n\r]{1,80}$")
VERBOS_TAREA = re.compile(r"\b(llamar|comprar|pagar|enviar|mandar|preparar|revisar|reservar|hacer|escribir|pedir|renovar|"
                          r"terminar|entregar|contestar|responder|apuntar|recoger|llevar)\b", re.I)
REGLAS_AREA = (("salud", r"entren|gimnas|fisio|m[eé]dic|dentista|dieta|macros|correr|pesas"),
               ("estudio", r"curso|estudi|leer|libro|aprender|clase|examen"),
               ("cliente", r"cliente|propuesta|factura para|presupuesto"),
               ("finanzas", r"factura|pago|pagar|banco|€|euros|seguro|hipoteca|impuesto"),
               ("trabajo", r"reuni[oó]n|proyecto|informe|equipo|sprint|deploy|repo"))
_candado = threading.Lock()


class _Texto(HTMLParser):
    """Texto plano del HTML de una nota de Apple: párrafos y saltos como líneas; marca si lleva imagen."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.partes, self.imagen = [], False

    def handle_starttag(self, tag, attrs):
        if tag in ("br", "div", "p", "li", "h1", "h2", "h3", "tr"):
            self.partes.append("\n")
        if tag in ("img", "object"):
            self.imagen = True

    def handle_data(self, d):
        self.partes.append(d)


def html_a_texto(cuerpo):
    p = _Texto()
    p.feed(cuerpo or "")
    p.close()
    texto = re.sub(r"\n{3,}", "\n\n", "".join(p.partes)).strip()
    return texto, p.imagen


def _conf(ctx):
    m = ctx.conf.get("mappy") if isinstance(ctx.conf.get("mappy"), dict) else {}
    return m


def _carpeta(ctx):
    c = _conf(ctx).get("carpeta")
    if not isinstance(c, str) or not c.strip():
        return None
    p = Path(c.strip()).expanduser()
    return p if p.is_absolute() else ctx.raiz / p


def apple_disponible(ctx):
    return sys.platform == "darwin" and _conf(ctx).get("notas_apple", True) is not False and shutil.which("osascript") is not None


def _nombre(ctx, clave, defecto):
    v = _conf(ctx).get(clave)
    v = v.strip() if isinstance(v, str) else ""
    return v if v and RE_NOMBRE_CARPETA.match(v) else defecto


# ------------------------------------------------------------------ Notas de Apple (macOS)

def _osascript(script, segundos=60):
    r = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, encoding="utf-8", errors="replace",
                       timeout=segundos, stdin=subprocess.DEVNULL)
    if r.returncode != 0:
        raise RuntimeError("Notas de Apple: %s" % ((r.stderr or "").strip()[:300] or "osascript terminó con código %s" % r.returncode))
    return r.stdout or ""


def _script_leer(carpeta):
    return ('tell application "Notes"\n'
            '  if not (exists folder "%s") then return ""\n'
            '  set salida to ""\n'
            '  repeat with n in notes of folder "%s"\n'
            '    set salida to salida & (id of n) & (ASCII character 31) & (name of n) & (ASCII character 31) & '
            '((modification date of n) as «class isot» as string) & (ASCII character 31) & (body of n) & (ASCII character 30)\n'
            '  end repeat\n'
            '  return salida\n'
            'end tell' % (carpeta, carpeta))


def leer_apple(ctx):
    salida = _osascript(_script_leer(_nombre(ctx, "bandeja_apple", "Bandeja")))
    out = []
    for bloque in salida.split(SEP_NOTA):
        campos = bloque.strip("\n").split(SEP_CAMPO)
        if len(campos) < 4 or not RE_ID_APPLE.match(campos[0].strip()):
            continue
        nid, nombre, fecha, cuerpo = campos[0].strip(), campos[1], campos[2], SEP_CAMPO.join(campos[3:])
        texto, imagen = html_a_texto(cuerpo)
        out.append({"id": "a:" + nid, "origen": "notas", "t": " ".join(nombre.split())[:200] or "Nota sin título",
                    "texto": texto[:MAX_TEXTO], "fecha": fecha.strip()[:19], "imagen": imagen})
    return out


def _mover_apple(ctx, nid):
    if not RE_ID_APPLE.match(nid):
        raise ValueError("Identificador de nota no válido.")
    destino = _nombre(ctx, "procesadas_apple", "Procesadas")
    _osascript('tell application "Notes"\n'
               '  if not (exists folder "%s") then make new folder with properties {name:"%s"}\n'
               '  move note id "%s" to folder "%s"\n'
               'end tell' % (destino, destino, nid, destino))


# ------------------------------------------------------------------ carpeta de ficheros (macOS y Windows)

def leer_carpeta(ctx):
    c = _carpeta(ctx)
    if c is None or not c.is_dir():
        return []
    out = []
    for p in sorted(c.iterdir(), key=lambda x: x.name.lower()):
        if not p.is_file() or p.name.startswith("."):
            continue
        ext = p.suffix.lower()
        if ext not in EXT_TEXTO + EXT_FOTO:
            continue
        fecha = datetime.fromtimestamp(p.stat().st_mtime).isoformat(timespec="seconds")
        if ext in EXT_FOTO:
            out.append({"id": "f:" + p.name, "origen": "carpeta", "t": p.stem[:200], "texto": "", "fecha": fecha, "imagen": True})
            continue
        texto = leer(p).strip()
        if texto.startswith("---"):
            texto = re.sub(r"^---\n.*?\n---\n?", "", texto, count=1, flags=re.S).strip()
        primera = next((l.strip().lstrip("#").strip() for l in texto.splitlines() if l.strip()), "")
        out.append({"id": "f:" + p.name, "origen": "carpeta", "t": (primera or p.stem)[:200], "texto": texto[:MAX_TEXTO],
                    "fecha": fecha, "imagen": False})
    return out


def _mover_fichero(ctx, nombre):
    c = _carpeta(ctx)
    p = (c / nombre) if c else None
    if c is None or "/" in nombre or "\\" in nombre or nombre in ("", ".", "..") or not p.is_file():
        raise ValueError("Esa nota ya no está en la carpeta de Mappy.")
    destino = c / "Procesadas"
    destino.mkdir(exist_ok=True)
    final, n = destino / nombre, 1
    while final.exists():
        n += 1
        final = destino / ("%s-%d%s" % (p.stem, n, p.suffix))
    shutil.move(str(p), str(final))


# ------------------------------------------------------------------ propuestas

def _huella(item):
    return hashlib.sha1((item["t"] + "\n" + item["texto"]).encode("utf-8")).hexdigest()[:16]


def _leer_cache(ctx):
    try:
        d = json.loads((ctx.datos / ARCHIVO_CACHE).read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _guardar_cache(ctx, d):
    ctx.datos.mkdir(parents=True, exist_ok=True)
    datos._escribir(ctx.datos / ARCHIVO_CACHE, json.dumps(d, ensure_ascii=False, indent=1).encode("utf-8"))


def _fecha_en(texto, hoy):
    t = texto.lower()
    m = re.search(r"\b(\d{4})-(\d{2})-(\d{2})\b", t)
    try:
        if m:
            return date(int(m.group(1)), int(m.group(2)), int(m.group(3))).isoformat()
        m = re.search(r"\b(\d{1,2})/(\d{1,2})(?:/(\d{2,4}))?\b", t)
        if m:
            a = int(m.group(3)) if m.group(3) else hoy.year
            a = a + 2000 if a < 100 else a
            d = date(a, int(m.group(2)), int(m.group(1)))
            return (d if m.group(3) or d >= hoy else date(a + 1, d.month, d.day)).isoformat()
    except ValueError:
        return ""
    if re.search(r"\bpasado mañana\b", t):
        return (hoy + timedelta(days=2)).isoformat()
    if re.search(r"\bmañana\b", t):
        return (hoy + timedelta(days=1)).isoformat()
    if re.search(r"\bhoy\b", t):
        return hoy.isoformat()
    return ""


def proponer_por_reglas(item, hoy):
    texto = item["t"] + "\n" + item["texto"]
    area = next((a for a, r in REGLAS_AREA if re.search(r, texto, re.I)), "personal")
    fecha = _fecha_en(texto, hoy)
    if item.get("imagen") and not item["texto"]:
        accion, motivo = "obsidian", "es una foto: se guarda tal cual hasta poder leerla"
    elif fecha or VERBOS_TAREA.search(texto):
        accion, motivo = "tarea", "tiene una fecha o algo por hacer"
    elif re.search(r"https?://", texto) or len(texto) > 280:
        accion, motivo = "obsidian", "es una referencia o un texto largo"
    else:
        accion, motivo = "apunte", "es una idea corta"
    return {"accion": accion, "area": area, "titulo": item["t"][:200], "fecha": fecha, "proyecto": "", "confianza": 40,
            "motivo": motivo, "origen": "reglas", "energia": "", "minutos": 0}


def _validar(p, item, hoy):
    """La propuesta de Ollama, limpia; None si no sirve."""
    if not isinstance(p, dict):
        return None
    accion = p.get("accion") if p.get("accion") in ACCIONES else None
    if accion is None:
        return None
    area = p.get("area") if p.get("area") in datos.AREAS else "personal"
    titulo = " ".join(str(p.get("titulo") or item["t"]).split())[:200] or item["t"][:200]
    fecha = p.get("fecha") if isinstance(p.get("fecha"), str) and re.match(r"^\d{4}-\d{2}-\d{2}$", p.get("fecha")) else ""
    try:
        if fecha:
            date.fromisoformat(fecha)
    except ValueError:
        fecha = ""
    c = p.get("confianza")
    c = int(c) if isinstance(c, (int, float)) and not isinstance(c, bool) and 0 <= c <= 100 else 50
    m = p.get("minutos")
    m = int(m) if isinstance(m, (int, float)) and not isinstance(m, bool) and 1 <= m <= datos.TAREA_MAX else 0
    return {"accion": accion, "area": area, "titulo": titulo, "fecha": fecha, "proyecto": " ".join(str(p.get("proyecto") or "").split())[:80],
            "confianza": c, "motivo": " ".join(str(p.get("motivo") or "").split())[:200], "origen": "ollama",
            "energia": p.get("energia") if p.get("energia") in datos.ENERGIAS and accion == "tarea" else "",
            "minutos": m if accion == "tarea" else 0}


def _prompt(item, hoy, proyectos):
    return ("Ordena esta nota capturada en el móvil. Responde SOLO con un objeto JSON con las claves: "
            "accion (tarea, apunte, obsidian o archivar), area (%s), titulo (corto, en español), fecha (aaaa-mm-dd o vacío; "
            "nunca adivines: si no está clara, vacío), proyecto (uno de: %s; o vacío), confianza (0 a 100), motivo (una frase) y, si es "
            "tarea, energia (baja, media o alta: lo que pide hacerla; vacío si no se sabe) y minutos (lo que se tarda, de 1 a 480; 0 si "
            "no se sabe).\n"
            "Hoy es %s. «tarea» si hay algo que hacer; «apunte» si es una idea corta; «obsidian» si es conocimiento para guardar "
            "(enlace, resumen, referencia); «archivar» si no sirve.\n\nTítulo: %s\nTexto:\n%s"
            % (", ".join(datos.AREAS), ", ".join(proyectos) or "ninguno", hoy.isoformat(), item["t"], item["texto"][:3000]))


def _prompt_foto(hoy, proyectos):
    return ("Esta foto es una nota capturada en el móvil (una página de agenda, una pizarra, una captura de pantalla…). "
            "Responde SOLO con un objeto JSON con las claves: texto (lo que pone, transcrito tal cual; vacío si no hay texto), "
            "accion (tarea, apunte, obsidian o archivar), area (%s), titulo (corto, en español), fecha (aaaa-mm-dd o vacío; nunca "
            "adivines), proyecto (uno de: %s; o vacío), confianza (0 a 100), motivo (una frase) y, si es tarea, energia (baja, media o "
            "alta; vacío si no se sabe) y minutos (de 1 a 480; 0 si no se sabe). Hoy es %s."
            % (", ".join(datos.AREAS), ", ".join(proyectos) or "ninguno", hoy.isoformat()))


def _proponer_foto(ctx, item, proyectos):
    """Una foto de la carpeta, leída por el modelo de visión local (lo de la bandeja no sale del equipo). None si no se puede."""
    c = _carpeta(ctx)
    if c is None or item["origen"] != "carpeta":
        return None
    try:
        r = enrutador.preguntar(ctx, _prompt_foto(ctx.hoy(), list(proyectos)), imagenes=[c / item["id"][2:]], solo_local=True)
        m = re.search(r"\{.*\}", r["text"], re.S)
        d = json.loads(m.group(0)) if m else None
    except (ia.MotorApagado, RuntimeError, ValueError, OSError, subprocess.TimeoutExpired):
        return None
    p = _validar(d, item, ctx.hoy())
    if p is None:
        return None
    p["texto"] = " ".join(str(d.get("texto") or "").split())[:MAX_TEXTO] if isinstance(d, dict) else ""
    p["origen"] = "ollama-vision"
    return p


def proponer_uno(ctx, item, proyectos=()):
    hoy = ctx.hoy()
    if item.get("imagen") and not item["texto"]:
        p = _proponer_foto(ctx, item, proyectos)
        if p:
            return p
    if item["texto"] or not item.get("imagen"):
        try:
            r = ia.preguntar_ollama(ctx, [{"role": "user", "content": _prompt(item, hoy, list(proyectos))}])
            m = re.search(r"\{.*\}", r, re.S)
            p = _validar(json.loads(m.group(0)), item, hoy) if m else None
            if p:
                return p
        except (ia.MotorApagado, RuntimeError, ValueError, OSError):
            pass
    return proponer_por_reglas(item, hoy)


# ------------------------------------------------------------------ API

def listar(ctx):
    """{fuentes, items}: las notas pendientes de las dos fuentes, la más reciente primero, con su propuesta si ya la hay."""
    fuentes, items = [], []
    if _conf(ctx).get("activo", True) is False:
        return {"activo": False, "fuentes": [], "items": [], "pendientes": 0, "sin_propuesta": 0}
    if apple_disponible(ctx):
        try:
            items += leer_apple(ctx)
            fuentes.append({"id": "notas", "n": "Notas de Apple · %s" % _nombre(ctx, "bandeja_apple", "Bandeja"), "ok": True, "motivo": ""})
        except (RuntimeError, OSError, subprocess.TimeoutExpired) as e:
            fuentes.append({"id": "notas", "n": "Notas de Apple", "ok": False, "motivo": str(e)[:300]})
    elif sys.platform == "darwin":
        fuentes.append({"id": "notas", "n": "Notas de Apple", "ok": False, "motivo": "desactivado (mappy.notas_apple)"})
    c = _carpeta(ctx)
    if c is not None:
        ok = c.is_dir()
        items += leer_carpeta(ctx) if ok else []
        fuentes.append({"id": "carpeta", "n": "Carpeta · %s" % c, "ok": ok, "motivo": "" if ok else "no existe la carpeta"})
    cache = _leer_cache(ctx)
    items = [it for it in items if not (isinstance(cache.get(it["id"]), dict) and cache[it["id"]].get("resuelta")
                                        and cache[it["id"]].get("huella") == _huella(it))]
    for it in items:
        e = cache.get(it["id"])
        it["propuesta"] = e["propuesta"] if isinstance(e, dict) and e.get("huella") == _huella(it) and isinstance(e.get("propuesta"), dict) else None
    items.sort(key=lambda x: x["fecha"], reverse=True)
    return {"activo": True, "fuentes": fuentes, "items": items, "pendientes": len(items),
            "sin_propuesta": sum(1 for x in items if x["propuesta"] is None)}


def proponer(ctx, nid=None, proyectos=()):
    """Calcula la propuesta de una nota (o de hasta MAX_PROPONER pendientes) y la guarda en datos/mappy.json."""
    if nid is not None and not isinstance(nid, str):
        raise ValueError("id debe ser un texto")
    lista = listar(ctx)["items"]
    if nid is not None:
        objetivo = [x for x in lista if x["id"] == nid]
        if not objetivo:
            raise ValueError("Esa nota ya no está en la bandeja.")
    else:
        objetivo = [x for x in lista if x["propuesta"] is None][:MAX_PROPONER]
    nuevas = {x["id"]: {"huella": _huella(x), "propuesta": proponer_uno(ctx, x, proyectos)} for x in objetivo}
    with _candado:
        cache = _leer_cache(ctx)
        vivos = {x["id"] for x in lista}
        cache = {k: v for k, v in cache.items() if k in vivos or (isinstance(v, dict) and v.get("resuelta"))}
        cache.update(nuevas)
        _guardar_cache(ctx, cache)
    return len(nuevas)


def _slug(t):
    s = re.sub(r"[^a-z0-9]+", "-", t.lower().translate(str.maketrans("áéíóúüñ", "aeiouun"))).strip("-")
    return s[:60] or "nota"


def _a_conocimiento(ctx, item, titulo):
    kb = ctx.raiz / ctx.conf["conocimiento"]
    if not kb.is_dir():
        raise ValueError("No encuentro la bóveda de conocimiento (%s)." % ctx.conf["conocimiento"])
    carpeta = kb / "raw" / "inbox"
    carpeta.mkdir(parents=True, exist_ok=True)
    base = "%s-%s" % (ctx.hoy().isoformat(), _slug(titulo))
    p, n = carpeta / (base + ".md"), 1
    while p.exists():
        n += 1
        p = carpeta / ("%s-%d.md" % (base, n))
    origen = "Notas de Apple" if item["origen"] == "notas" else "carpeta de Mappy"
    cuerpo = item["texto"] or "(Foto «%s»: está en la carpeta de Mappy, en Procesadas.)" % item["t"]
    datos._escribir(p, ("---\nfuente: mappy\norigen: %s\nfecha: %s\n---\n\n# %s\n\n%s\n"
                        % (origen, ctx.hoy().isoformat(), titulo, cuerpo)).encode("utf-8"))
    return "%s/raw/inbox/%s" % (ctx.conf["conocimiento"], p.name)


def resolver(ctx, nid, accion, titulo=None, area=None, fecha=None, energia=None, minutos=None):
    """Aplica lo que eliges para una nota y la saca de la bandeja. Devuelve el texto del resultado."""
    if not isinstance(nid, str) or not nid:
        raise ValueError("Falta el identificador de la nota.")
    if accion not in ACCIONES:
        raise ValueError("accion debe ser una de: %s" % ", ".join(ACCIONES))
    item = next((x for x in listar(ctx)["items"] if x["id"] == nid), None)
    if item is None:
        raise ValueError("Esa nota ya no está en la bandeja.")
    if titulo is not None and not isinstance(titulo, str):
        raise ValueError("titulo debe ser un texto")
    prop = item["propuesta"] or {}
    if not item["texto"] and isinstance(prop.get("texto"), str) and prop["texto"]:
        item = dict(item, texto=prop["texto"])          # una foto ya leída: se usa lo transcrito
    t = " ".join((titulo if titulo and titulo.strip() else prop.get("titulo") or item["t"]).split())
    area = area if area is not None else prop.get("area")
    fecha = (fecha if fecha is not None else prop.get("fecha")) or None      # "" = sin fecha, aunque la propuesta tuviera
    if accion == "tarea":
        en = (energia if energia is not None else prop.get("energia")) or None
        mi = minutos if minutos is not None else (prop.get("minutos") or None)
        hecho = datos.tarea_nueva(ctx, t[:datos.MAX_TEXTO], area, mi, fecha, origen="Mappy", energia=en)
        resultado = "tarea: %s" % hecho["x"]
    elif accion == "apunte":
        texto = t if not item["texto"] or item["texto"].startswith(t) else "%s · %s" % (t, item["texto"])
        hecho = datos.nota_nueva(ctx, texto[:datos.MAX_NOTA], area)
        resultado = "apunte: %s" % hecho["t"][:80]
    elif accion == "obsidian":
        resultado = "a conocimiento: %s" % _a_conocimiento(ctx, item, t)
    else:
        resultado = "archivada"
    aviso = ""
    try:
        if nid.startswith("a:"):
            _mover_apple(ctx, nid[2:])
        else:
            _mover_fichero(ctx, nid[2:])
    except (RuntimeError, OSError, ValueError, subprocess.TimeoutExpired) as e:
        aviso = str(e)[:200]
    registro.apuntar(ctx, accion="mappy", id=nid, eleccion=accion, resultado=resultado)
    with _candado:
        cache = _leer_cache(ctx)
        if aviso:       # no se pudo mover: se recuerda como resuelta para no aplicarla dos veces
            cache[nid] = {"huella": _huella(item), "resuelta": resultado}
        else:
            cache.pop(nid, None)
        _guardar_cache(ctx, cache)
    return resultado + (" (no pude sacarla de la bandeja: %s)" % aviso if aviso else "")
