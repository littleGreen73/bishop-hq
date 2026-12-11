"""Configuración por capas y contexto compartido. Solo biblioteca estándar, compatible con Python 3.9."""
import copy
import hashlib
import json
import os
import re
import tempfile
import threading
from datetime import date, datetime
from pathlib import Path

AQUI = Path(__file__).resolve().parent.parent
HOST, PUERTO = "127.0.0.1", 8770                     # 8765 ya lo usa dashboard.py
FICHERO = "bishop.json"
FICHERO_LOCAL = "bishop.local.json"               # privado de cada máquina; no se versiona
REGISTRO = "decisiones.jsonl"
ENV_RAIZ, ENV_DATOS, ENV_GMAIL = "BISHOP_RAIZ", "BISHOP_DATOS", "BISHOP_GMAIL_CLAVE"
ENV_TELEGRAM = "BISHOP_TELEGRAM_TOKEN"

CONF_DEF = {
    "raiz": "",
    "puerto": PUERTO,
    "bovedas": ["Knowledge-vault", "Hodie-vault"],
    "conocimiento": "Knowledge-vault",
    "ollama": {"activo": True, "url": "http://localhost:11434", "modelo": "qwen2.5:7b", "modelo_vision": ""},
    "claude": {"activo": False, "comando": "claude", "carpeta": "Knowledge-vault", "segundos": 180},
    "codex": {"activo": False, "comando": "codex", "modelo": "", "carpeta": "Knowledge-vault", "segundos": 300},
    "antigravity": {"activo": False, "comando": "agy", "modelo": "", "carpeta": "Knowledge-vault", "segundos": 300},
    "ia": {"cadena": ["claude", "chatgpt", "antigravity", "ollama"], "reserva_claude": 80, "claude_llamadas": 40},
    "gmail": {"activo": False, "usuario": "", "carpeta": "INBOX", "max": 15, "archivo": ""},
    "calendario": {"activo": False, "ics": "", "dias": 45},
    "compilar": {"segundos": 1800},
    "telegram": {"activo": False, "chat_ids": []},
    "mappy": {"activo": True, "carpeta": "", "notas_apple": True, "bandeja_apple": "Bandeja", "procesadas_apple": "Procesadas"},
    "chats": {"activo": True, "claude": "", "minutos": 15},
    "agentes": {"activo": True, "codex": "", "dias": 7},
    "finanzas": {"fuente": "", "minutos": 30},
    "diario": {"activo": True, "hora": "21:30", "preguntas": ""},
}


def fusionar(base, extra):
    """Copia de base con extra encima; los diccionarios se mezclan un nivel, el resto se sustituye."""
    out = copy.deepcopy(base)
    for k, v in (extra or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k].update(copy.deepcopy(v))
        else:
            out[k] = copy.deepcopy(v)
    return out


def leer_json(ruta):
    try:
        datos = json.loads(Path(ruta).read_text(encoding="utf-8-sig"))
    except ValueError as e:
        raise ValueError("%s no es un JSON válido: %s" % (Path(ruta).name, e))
    if not isinstance(datos, dict):
        raise ValueError("%s debe contener un objeto JSON" % Path(ruta).name)
    return datos


def cargar(carpeta=None):
    """Valores por defecto < bishop.json < bishop.local.json. Lanza ValueError si un JSON está roto."""
    carpeta = Path(carpeta) if carpeta else AQUI
    conf = copy.deepcopy(CONF_DEF)
    for nombre in (FICHERO, FICHERO_LOCAL):
        f = carpeta / nombre
        if f.exists():
            conf = fusionar(conf, leer_json(f))
    return conf


_CAMPOS_EDITOR = {
    "raiz": str,
    "puerto": int,
    "bovedas": list,
    "conocimiento": str,
    "ollama": {"activo": bool, "url": str, "modelo": str, "modelo_vision": str},
    "claude": {"activo": bool, "comando": str, "carpeta": str, "segundos": int},
    "codex": {"activo": bool, "comando": str, "modelo": str, "carpeta": str, "segundos": int},
    "antigravity": {"activo": bool, "comando": str, "modelo": str, "carpeta": str, "segundos": int},
    "ia": {"cadena": list, "reserva_claude": int, "claude_llamadas": int},
    "gmail": {"activo": bool, "usuario": str, "carpeta": str, "max": int, "archivo": str},
    "calendario": {"activo": bool, "ics": str, "dias": int},
    "compilar": {"segundos": int},
    "telegram": {"activo": bool, "chat_ids": list},
    "mappy": {"activo": bool, "carpeta": str, "notas_apple": bool, "bandeja_apple": str, "procesadas_apple": str},
    "chats": {"activo": bool, "claude": str, "minutos": int},
    "agentes": {"activo": bool, "codex": str, "dias": int},
    "finanzas": {"fuente": str, "minutos": int},
    "diario": {"activo": bool, "hora": str, "preguntas": str},
}
_LIMITES_EDITOR = {
    "puerto": (1, 65535),
    "claude.segundos": (1, 1800),
    "codex.segundos": (1, 1800),
    "antigravity.segundos": (1, 1800),
    "ia.reserva_claude": (50, 100),
    "ia.claude_llamadas": (1, 10000),
    "gmail.max": (1, 100),
    "calendario.dias": (1, 366),
    "compilar.segundos": (1, 86400),
    "chats.minutos": (0, 1440),
    "agentes.dias": (1, 90),
    "finanzas.minutos": (1, 1440),
}


class ConflictoConfiguracion(Exception):
    """El archivo cambió después de que se abriera el editor."""


def _ruta_configuracion(ctx, capa):
    if ctx.carpeta_conf is None:
        raise ValueError("No se conoce la carpeta de configuración de esta ejecución")
    if capa not in ("comun", "equipo"):
        raise ValueError("La capa debe ser «comun» o «equipo»")
    nombre = FICHERO if capa == "comun" else FICHERO_LOCAL
    return Path(ctx.carpeta_conf) / nombre


def _leer_capa_editor(ctx, capa):
    ruta = _ruta_configuracion(ctx, capa)
    if not ruta.exists():
        return {}
    return leer_json(ruta)


def _revision_configuracion(ruta):
    if not ruta.exists():
        return "ausente"
    return hashlib.sha256(ruta.read_bytes()).hexdigest()


def _valores_editor(conf):
    """Proyección tipada del editor: solo devuelve opciones conocidas, nunca claves adicionales."""
    out = {}
    for clave, tipo in _CAMPOS_EDITOR.items():
        valor = conf.get(clave, copy.deepcopy(CONF_DEF.get(clave)))
        if isinstance(tipo, dict):
            sub = valor if isinstance(valor, dict) else {}
            out[clave] = {k: copy.deepcopy(sub.get(k, CONF_DEF[clave][k])) for k in tipo}
        else:
            out[clave] = copy.deepcopy(valor)
    ics = out["calendario"].get("ics", "")
    out["calendario"]["ics"] = ""
    return out, bool(ics)


def leer_editor(ctx):
    """Estado seguro de las dos capas, con los valores secretos omitidos."""
    comun = _leer_capa_editor(ctx, "comun")
    equipo = _leer_capa_editor(ctx, "equipo")
    efectivo_comun = fusionar(CONF_DEF, comun)
    efectivo_equipo = fusionar(efectivo_comun, equipo)
    v_comun, ics_comun = _valores_editor(efectivo_comun)
    v_equipo, ics_equipo = _valores_editor(efectivo_equipo)
    rutas = {capa: _ruta_configuracion(ctx, capa) for capa in ("comun", "equipo")}
    return {
        "capas": {"comun": v_comun, "equipo": v_equipo},
        "revisiones": {capa: _revision_configuracion(ruta) for capa, ruta in rutas.items()},
        "ics": {"comun": ics_comun, "equipo": bool(equipo.get("calendario", {}).get("ics")), "efectivo": ics_equipo},
    }


def _validar_valor_editor(ruta, valor):
    esperado = _CAMPOS_EDITOR
    partes = ruta.split(".")
    if len(partes) == 1:
        tipo = esperado.get(partes[0])
    else:
        sub = esperado.get(partes[0])
        tipo = sub.get(partes[1]) if isinstance(sub, dict) and len(partes) == 2 else None
    if tipo is None:
        raise ValueError("Campo de configuración no permitido: %s" % ruta)
    if tipo is bool:
        if not isinstance(valor, bool):
            raise ValueError("%s debe ser verdadero o falso" % ruta)
        return valor
    if tipo is int:
        if isinstance(valor, bool) or not isinstance(valor, int):
            raise ValueError("%s debe ser un número entero" % ruta)
        minimo, maximo = _LIMITES_EDITOR.get(ruta, (0, 2147483647))
        if not minimo <= valor <= maximo:
            raise ValueError("%s debe estar entre %d y %d" % (ruta, minimo, maximo))
        return valor
    if tipo is str:
        if not isinstance(valor, str) or "\0" in valor:
            raise ValueError("%s debe ser texto válido" % ruta)
        maximo = 2048 if ruta in ("raiz", "calendario.ics", "ollama.url") else 500
        if len(valor) > maximo:
            raise ValueError("%s no puede superar %d caracteres" % (ruta, maximo))
        return valor.strip()
    if tipo is list:
        if not isinstance(valor, list):
            raise ValueError("%s debe ser una lista" % ruta)
        if ruta == "bovedas":
            salida = [x.strip() for x in valor if isinstance(x, str) and x.strip()]
            if not salida or len(salida) > 50 or any("\0" in x or len(x) > 200 for x in salida):
                raise ValueError("Indica entre 1 y 50 nombres de bóveda válidos")
            return salida
        if ruta == "ia.cadena":
            salida = []
            for x in valor:
                p = x.strip().lower() if isinstance(x, str) else None
                if p not in ("claude", "chatgpt", "antigravity", "ollama"):
                    raise ValueError("La cadena de IA solo admite claude, chatgpt, antigravity y ollama")
                if p not in salida:
                    salida.append(p)
            if not salida:
                raise ValueError("La cadena de IA necesita al menos un proveedor")
            return salida
        if ruta == "telegram.chat_ids":
            if len(valor) > 100:
                raise ValueError("No se pueden guardar más de 100 chats de Telegram")
            salida = []
            for x in valor:
                if isinstance(x, bool) or not re.fullmatch(r"-?\d{1,20}", str(x).strip()):
                    raise ValueError("Cada chat de Telegram debe ser un número entero")
                salida.append(int(x))
            return salida
    raise ValueError("Tipo de campo no admitido: %s" % ruta)


def _poner_capa(obj, clave, partes, valor, base):
    if len(partes) == 1:
        if valor == base.get(clave):
            obj.pop(clave, None)
        else:
            obj[clave] = copy.deepcopy(valor)
        return
    grupo, campo = partes
    previo = obj.get(grupo)
    if not isinstance(previo, dict):
        previo = {}
    else:
        previo = copy.deepcopy(previo)
    valores_base = base.get(grupo, {})
    if valor == valores_base.get(campo):
        previo.pop(campo, None)
    else:
        previo[campo] = copy.deepcopy(valor)
    if previo:
        obj[grupo] = previo
    else:
        obj.pop(grupo, None)


def guardar_editor(ctx, capa, valores, revision, borrar_ics=False):
    """Guarda cambios permitidos atómicamente, con control de edición concurrente."""
    ruta = _ruta_configuracion(ctx, capa)
    if not isinstance(valores, dict):
        raise ValueError("Los valores de configuración deben ser un objeto")
    actual_revision = _revision_configuracion(ruta)
    if not isinstance(revision, str) or revision != actual_revision:
        raise ConflictoConfiguracion("La configuración cambió desde que la abriste. Recarga antes de guardar.")
    existente = _leer_capa_editor(ctx, capa)
    comun = existente if capa == "comun" else _leer_capa_editor(ctx, "comun")
    base = fusionar(CONF_DEF, comun)
    if capa == "equipo":
        existente = _leer_capa_editor(ctx, "equipo")
    validar_base = fusionar(base, existente) if capa == "equipo" else base
    for grupo, datos_grupo in valores.items():
        if grupo not in _CAMPOS_EDITOR:
            raise ValueError("Campo de configuración no permitido: %s" % grupo)
        if isinstance(_CAMPOS_EDITOR[grupo], dict):
            if not isinstance(datos_grupo, dict):
                raise ValueError("%s debe ser un objeto" % grupo)
            for campo, valor in datos_grupo.items():
                ruta_campo = grupo + "." + campo
                normalizado = _validar_valor_editor(ruta_campo, valor)
                if ruta_campo == "calendario.ics":
                    if borrar_ics:
                        existente.get(grupo, {}).pop(campo, None)
                    elif normalizado:
                        _poner_capa(existente, grupo, [grupo, campo], normalizado, base)
                    continue
                _poner_capa(existente, grupo, [grupo, campo], normalizado, base)
        else:
            normalizado = _validar_valor_editor(grupo, datos_grupo)
            _poner_capa(existente, grupo, [grupo], normalizado, base)
    if borrar_ics:
        calendario = existente.get("calendario")
        if isinstance(calendario, dict):
            calendario.pop("ics", None)
            if not calendario:
                existente.pop("calendario", None)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    tmp = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", newline="\n", dir=str(ruta.parent),
                                         prefix="." + ruta.name + ".", suffix=".tmp", delete=False) as f:
            tmp = Path(f.name)
            f.write(json.dumps(existente, ensure_ascii=False, indent=2) + "\n")
        os.replace(str(tmp), str(ruta))
    finally:
        if tmp is not None and tmp.exists():
            tmp.unlink()
    anterior = ctx.conf
    ctx.recargar()
    if ctx.error_conf:
        raise RuntimeError("El archivo se guardó, pero no se pudo recargar la configuración: %s" % ctx.error_conf)
    reiniciar = any(anterior.get(k) != ctx.conf.get(k) for k in ("raiz", "puerto")) or \
        anterior.get("telegram", {}).get("activo") != ctx.conf.get("telegram", {}).get("activo")
    return {"ok": True, "reiniciar": reiniciar, "editor": leer_editor(ctx)}


def resolver_raiz(conf, raiz=None, entorno=None, aqui=None):
    """Carpeta que contiene las bóvedas: --raiz, BISHOP_RAIZ, «raiz» de la configuración o la carpeta superior."""
    entorno = os.environ if entorno is None else entorno
    aqui = Path(aqui) if aqui else AQUI
    for valor in (raiz, entorno.get(ENV_RAIZ), (conf or {}).get("raiz")):
        if valor:
            p = Path(valor).expanduser()
            return (p if p.is_absolute() else aqui / p).resolve()
    return aqui.parent.resolve()


def resolver_datos(datos=None, entorno=None, aqui=None):
    """Carpeta de datos propios (registro de decisiones, estado): --datos, BISHOP_DATOS o «datos» junto al código."""
    entorno = os.environ if entorno is None else entorno
    aqui = Path(aqui) if aqui else AQUI
    for valor in (datos, entorno.get(ENV_DATOS)):
        if valor:
            p = Path(valor).expanduser()
            return (p if p.is_absolute() else aqui / p).resolve()
    return (aqui / "datos").resolve()


class Contexto:
    """Todo lo que antes eran variables globales: rutas, configuración, reloj, bloqueos y cachés."""

    def __init__(self, raiz, datos, conf=None, aqui=None, hoy=None, carpeta_conf=None, demo=False):
        self.raiz = Path(raiz).resolve()
        self.datos = Path(datos).resolve()
        self.aqui = Path(aqui) if aqui else AQUI
        self.carpeta_conf = Path(carpeta_conf) if carpeta_conf else None
        self.demo = bool(demo)          # datos de ejemplo: sin música ni servicios reales
        self.conf = copy.deepcopy(CONF_DEF) if conf is None else fusionar(CONF_DEF, conf)
        self.error_conf = None
        self._hoy = hoy
        self.trabajo = {"estado": "libre"}
        self.candado_trabajo = threading.Lock()
        self.cache = {"t": 0, "e": None}
        self.candado_cache = threading.Lock()
        self.candado_registro = threading.RLock()
        self.candado_datos = threading.RLock()
        self.reloj = None               # () -> datetime; las pruebas lo fijan, en uso normal es el reloj del sistema
        self.dash = None
        self.dash_cargado = False

    def ahora(self):
        return self.reloj() if callable(self.reloj) else datetime.now()

    def hoy(self):
        h = self._hoy
        if callable(h):
            return h()
        if h is not None:
            return h
        return self.reloj().date() if callable(self.reloj) else date.today()

    def invalidar(self):
        self.cache["t"] = 0

    def recargar(self):
        """Relee los JSON de configuración para que los cambios se vean sin reiniciar; si fallan, conserva los anteriores."""
        if self.carpeta_conf is None:
            return self.conf
        try:
            self.conf = cargar(self.carpeta_conf)
            self.error_conf = None
        except ValueError as e:
            self.error_conf = str(e)
        return self.conf

    @property
    def ruta_registro(self):
        return self.datos / REGISTRO

    def ruta_segura(self, archivo):
        """Ruta absoluta de un archivo relativo a la raíz; rechaza «..», rutas absolutas y enlaces que salgan de ella."""
        if not isinstance(archivo, str) or not archivo or "\0" in archivo:
            raise ValueError("ruta no permitida")
        p = (self.raiz / archivo).resolve()
        try:
            p.relative_to(self.raiz.resolve())
        except ValueError:
            raise ValueError("ruta no permitida")
        return p

    def relativa(self, p):
        return str(Path(p).relative_to(self.raiz)).replace("\\", "/")


def contexto_desde_entorno(raiz=None, datos=None, entorno=None, aqui=None, hoy=None):
    """Contexto de uso normal: capas de configuración y rutas resueltas con la precedencia documentada."""
    aqui = Path(aqui) if aqui else AQUI
    conf = cargar(aqui)
    return Contexto(resolver_raiz(conf, raiz, entorno, aqui), resolver_datos(datos, entorno, aqui),
                    conf=conf, aqui=aqui, hoy=hoy, carpeta_conf=aqui)


def migrar_registro(ctx):
    """Copia el registro antiguo (junto al código) a la carpeta de datos si el nuevo aún no existe."""
    viejo, nuevo = ctx.aqui / REGISTRO, ctx.ruta_registro
    if nuevo.exists() or not viejo.exists():
        return False
    nuevo.parent.mkdir(parents=True, exist_ok=True)
    nuevo.write_bytes(viejo.read_bytes())
    return True
