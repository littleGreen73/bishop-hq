"""Contexto de IA por bóveda: un solo CONTEXTO.md y, a su lado, CLAUDE.md, AGENTS.md y GEMINI.md apuntando a él.

Cada proyecto es una bóveda de `bovedas` (la de conocimiento es la principal). Cuando un CLI de IA arranca con la bóveda
como carpeta de trabajo, lee su fichero (Claude Code CLAUDE.md, Codex AGENTS.md, Antigravity/Gemini GEMINI.md), así que
basta con mantener CONTEXTO.md.

Multiplataforma: en macOS (y en Windows con el modo de desarrollador) los tres son enlaces simbólicos a CONTEXTO.md. Si el
sistema no deja crear enlaces (Windows sin permiso), CLAUDE.md y GEMINI.md llevan `@CONTEXTO.md`, que ambos CLI entienden como
«importa este fichero», y AGENTS.md es una copia que BISHOP refresca antes de llamar a Codex. Nunca se pisa un fichero que no
haya creado BISHOP.
"""
import os
import re
from pathlib import Path

from . import config, datos

CONTEXTO = "CONTEXTO.md"
ENLACES = ("CLAUDE.md", "AGENTS.md", "GEMINI.md")
IMPORTA = ("CLAUDE.md", "GEMINI.md")           # los que entienden «@fichero» si no hay enlaces
MARCA_COPIA = "<!-- Copia de CONTEXTO.md hecha por BISHOP. No la edites: edita CONTEXTO.md. -->\n"
IMPORT = "@CONTEXTO.md\n"
MAX_CONTEXTO = 12000                           # lo que se le pasa a Ollama como mensaje de sistema
RE_NOMBRE = re.compile(r"^\w[\w áéíóúüñÁÉÍÓÚÜÑ.-]{1,59}$")

PLANTILLA_CONTEXTO = """# Contexto · {nombre}

Lo que una IA necesita saber para trabajar en este proyecto. Lo leen Claude Code (CLAUDE.md), Codex (AGENTS.md) y
Antigravity (GEMINI.md): los tres apuntan a este fichero.

## Qué es

## Objetivo y estado

## Decisiones tomadas

## Cómo trabajar aquí
- Idioma: español.
- Nada se aplica sin pasar por Decidir en BISHOP.

## Enlaces
"""

PLANTILLA_STATUS = """# Proyecto: {nombre}

**Tipo:** proyecto · personal
**Fase Activa:** 🔄 Arranque
**Última actualización:** {hoy}

## Arranque
- Escribir el contexto en CONTEXTO.md
"""


def _bovedas(ctx):
    """Nombres válidos: las bóvedas de proyecto y la principal (la de conocimiento)."""
    nombres = [b for b in ctx.conf.get("bovedas", []) if isinstance(b, str) and b]
    kb = ctx.conf.get("conocimiento")
    return ([kb] if isinstance(kb, str) and kb else []) + [b for b in nombres if b != kb]


def ruta(ctx, nombre):
    """Carpeta de una bóveda conocida; ValueError si no lo es o no existe."""
    if not isinstance(nombre, str) or nombre not in _bovedas(ctx):
        raise ValueError("Esa bóveda no está en la configuración.")
    p = ctx.raiz / nombre
    if not p.is_dir():
        raise ValueError("No encuentro la carpeta de la bóveda %s." % nombre)
    return p


def _tipo(p):
    """enlace · importa · copia · propio (lo escribió otro) · roto · falta."""
    if p.is_symlink():
        try:
            return "enlace" if os.readlink(str(p)).replace("\\", "/").split("/")[-1] == CONTEXTO and p.exists() else "roto"
        except OSError:
            return "roto"
    if not p.exists():
        return "falta"
    try:
        texto = p.read_text(encoding="utf-8-sig")
    except (OSError, ValueError):
        return "propio"
    if texto.strip() == IMPORT.strip():
        return "importa"
    if texto.startswith(MARCA_COPIA):
        return "copia"
    return "propio"


def estado(ctx, nombre):
    b = ruta(ctx, nombre)
    enlaces = {n: _tipo(b / n) for n in ENLACES}
    ok = (b / CONTEXTO).is_file() and all(v in ("enlace", "importa", "copia") for v in enlaces.values())
    return {"id": nombre, "principal": nombre == ctx.conf.get("conocimiento"), "contexto": (b / CONTEXTO).is_file(),
            "enlaces": enlaces, "listo": ok}


def listar(ctx):
    out = []
    for n in _bovedas(ctx):
        try:
            out.append(estado(ctx, n))
        except ValueError:
            continue
    return out


def _copia(b):
    texto = (b / CONTEXTO).read_text(encoding="utf-8-sig")
    datos._escribir(b / "AGENTS.md", (MARCA_COPIA + texto).encode("utf-8"))


def _enlazar(b, nombre):
    """Enlace simbólico relativo; si el sistema no deja, la alternativa sin enlaces. Devuelve el tipo que queda."""
    destino = b / nombre
    if destino.is_symlink():                   # roto o apuntando a otro sitio: es nuestro sitio, se rehace
        destino.unlink()
    try:
        os.symlink(CONTEXTO, str(destino))
        return "enlace"
    except (OSError, NotImplementedError, AttributeError):
        pass
    if nombre in IMPORTA:
        datos._escribir(destino, IMPORT.encode("utf-8"))
        return "importa"
    _copia(b)
    return "copia"


def preparar(ctx, nombre):
    """Crea CONTEXTO.md (si falta) y los tres ficheros que apuntan a él. Lo que escribió otro no se toca y se avisa."""
    b = ruta(ctx, nombre)
    creado = False
    if not (b / CONTEXTO).exists():
        titulo = nombre[:-6] if nombre.endswith("-vault") else nombre
        datos._escribir(b / CONTEXTO, PLANTILLA_CONTEXTO.format(nombre=titulo.replace("-", " ")).encode("utf-8"))
        creado = True
    respetados = []
    for n in ENLACES:
        t = _tipo(b / n)
        if t == "propio":
            respetados.append(n)
        elif t in ("falta", "roto"):
            _enlazar(b, n)
    sincronizar(ctx, nombre)
    r = estado(ctx, nombre)
    r["creado"], r["respetados"] = creado, respetados
    return r


def sincronizar(ctx, nombre):
    """Refresca la copia AGENTS.md (solo si es una copia de BISHOP y ya no coincide con CONTEXTO.md)."""
    b = ruta(ctx, nombre)
    c, a = b / CONTEXTO, b / "AGENTS.md"
    if c.is_file() and _tipo(a) == "copia" and a.read_text(encoding="utf-8-sig") != MARCA_COPIA + c.read_text(encoding="utf-8-sig"):
        _copia(b)


def texto_contexto(ctx, nombre):
    """CONTEXTO.md de la bóveda, recortado, para el mensaje de sistema de Ollama ("" si no hay)."""
    try:
        return (ruta(ctx, nombre) / CONTEXTO).read_text(encoding="utf-8-sig")[:MAX_CONTEXTO].strip()
    except (ValueError, OSError):
        return ""


def crear(ctx, nombre):
    """Bóveda nueva para un proyecto: <raiz>/<Nombre>-vault con su STATUS, CONTEXTO.md y los enlaces; se añade a `bovedas`."""
    if not isinstance(nombre, str) or not RE_NOMBRE.match(nombre.strip()):
        raise ValueError("El nombre debe tener de 2 a 60 letras, números, espacios, puntos o guiones.")
    base = "-".join(nombre.strip().split())
    carpeta = base if base.endswith("-vault") else base + "-vault"
    p = ctx.raiz / carpeta
    if p.exists():
        raise ValueError("Ya existe la carpeta %s." % carpeta)
    p.mkdir(parents=True)
    datos._escribir(p / "00_STATUS_CLIENTE.md",
                    PLANTILLA_STATUS.format(nombre=nombre.strip(), hoy=ctx.hoy().isoformat()).encode("utf-8"))
    aviso = ""
    try:
        _registrar(ctx, carpeta)
    except (ValueError, OSError, RuntimeError, config.ConflictoConfiguracion) as e:
        aviso = "La carpeta está creada, pero no pude añadirla a «bovedas»: %s" % e
        ctx.conf["bovedas"] = list(ctx.conf.get("bovedas", [])) + [carpeta]       # al menos hasta reiniciar
    r = preparar(ctx, carpeta)
    r["aviso"] = aviso
    return r


def _registrar(ctx, carpeta):
    """Añade la carpeta a `bovedas` en la capa donde ya esté la lista (la del equipo si la define)."""
    ed = config.leer_editor(ctx)
    capa = "equipo" if "bovedas" in config._leer_capa_editor(ctx, "equipo") else "comun"
    lista = list(ed["capas"][capa]["bovedas"])
    if carpeta not in lista:
        config.guardar_editor(ctx, capa, {"bovedas": lista + [carpeta]}, ed["revisiones"][capa])


def cwd(ctx, nombre):
    """Carpeta de trabajo para un CLI (None = la que tenga configurada). Refresca la copia de AGENTS.md si la hay."""
    if nombre in (None, ""):
        return None
    b = ruta(ctx, nombre)
    sincronizar(ctx, nombre)
    return Path(b)
