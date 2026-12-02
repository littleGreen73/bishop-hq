"""Lectura de Markdown: cabeceras YAML mínimas, fechas, tablas y viñetas. Solo biblioteca estándar."""
import re
from datetime import date

RE_FM = re.compile(r"^\ufeff?---\s*\n(.*?)\n---\s*\n?", re.S)


def ordenados(rutas):
    """Las rutas en un orden que no depende del sistema de ficheros (glob no lo garantiza)."""
    return sorted(rutas, key=lambda p: p.as_posix())


def listar(carpeta, patron, recursivo=False):
    """Rutas ordenadas. Los recorridos recursivos saltan las carpetas ocultas (.obsidian, .git, .trash)."""
    if not recursivo:
        return ordenados(carpeta.glob(patron))
    return ordenados(p for p in carpeta.rglob(patron)
                     if not any(parte.startswith(".") for parte in p.relative_to(carpeta).parts[:-1]))


def leer(p):
    try:
        return p.read_text(encoding="utf-8-sig", errors="replace")
    except OSError:
        return ""


def frontmatter(txt):
    """YAML mínimo: clave: valor, listas [a, b] y listas con guiones."""
    m = RE_FM.match(txt)
    if not m:
        return {}, txt
    props, clave = {}, None
    for l in m.group(1).splitlines():
        if re.match(r"^\s+-\s+", l) and clave:
            props.setdefault(clave, [])
            if isinstance(props[clave], list):
                props[clave].append(l.split("-", 1)[1].strip().strip('"\''))
            continue
        km = re.match(r"^([\w.\-áéíóúñ]+):\s*(.*)$", l)
        if not km:
            continue
        clave, v = km.group(1), km.group(2).strip()
        if v.startswith("[") and v.endswith("]"):
            props[clave] = [x.strip().strip('"\'') for x in v[1:-1].split(",") if x.strip()]
        elif v == "":
            props[clave] = []
        else:
            props[clave] = v.strip('"\'')
    return props, txt[m.end():]


def titulo(txt, defecto):
    m = re.search(r"^#\s+(.+)$", txt, re.M)
    return re.sub(r"[*_`]", "", m.group(1)).strip() if m else defecto


def fecha_de(s):
    """Primera fecha aaaa-mm-dd o dd/mm/aaaa del texto; None si no hay o no existe (p. ej. 2026-13-45)."""
    if not s:
        return None
    s = str(s)
    try:
        m = re.search(r"(\d{4})-(\d{2})-(\d{2})", s)
        if m:
            return date(int(m[1]), int(m[2]), int(m[3]))
        m = re.search(r"(\d{2})/(\d{2})/(\d{4})", s)
        if m:
            return date(int(m[3]), int(m[2]), int(m[1]))
    except ValueError:
        return None
    return None


def mdate(p):
    try:
        return date.fromtimestamp(p.stat().st_mtime)
    except OSError:
        return None


def rel(raiz, p):
    """Ruta de p relativa a la raíz de las bóvedas, con barras normales."""
    return str(p.relative_to(raiz)).replace("\\", "/")


def celdas(l):
    l = l.strip().replace("\\|", "\0")
    return [c.strip().replace("\0", "|") for c in l.strip("|").split("|")]


def meta(md, clave):
    m = re.search(r"\*\*[^*\n]*" + clave + r"[^*\n]*:\*\*\s*(.+)", md, re.I)
    return m.group(1).strip() if m else ""


def limpia(s):
    s = re.sub(r"\[\[([^\]|]+)\|([^\]]+)\]\]", r"\2", s or "")
    s = re.sub(r"\[\[([^\]]+)\]\]", r"\1", s)
    s = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", s)
    return re.sub(r"[*`]", "", s).strip()


def bullets(lineas, patron):
    """Viñetas de la sección cuyo título casa con patron; ignora casillas, tachadas y «ninguno»."""
    i = next((k for k, l in enumerate(lineas) if re.match(r"^#{1,6}\s.*" + patron, l, re.I)), -1)
    out = []
    if i >= 0:
        for l in lineas[i + 1:]:
            if l.startswith("#") or l.strip() == "---":
                break
            m = re.match(r"^[*-]\s+(?!\[[ xX]\])(.*)", l)
            if m and not m[1].startswith("~~") and not re.match(r"(\*\*)?(ningun|sin bloqueo)", m[1], re.I):
                out.append(limpia(m[1])[:200])
    return out
