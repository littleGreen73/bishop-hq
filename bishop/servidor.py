"""Servidor HTTP local de BISHOP: sirve el panel, su API y el servidor MCP. Solo escucha en 127.0.0.1."""
import json
import os
import socket
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from . import __version__, agentes, aldia, bovedas, capsula, chats, compilar, config, conocimiento, datos, decidir, desglose, enrutador, finanzas, ia, mappy, panel, mcp, musica, recursos, tareas, trimestral, diario, ligeros, personas, vencimientos
from .config import HOST, PUERTO
from .estado import diagnostico, estado_cache

MAX_CUERPO = 4 * 1024 * 1024
MINUTOS_INACTIVO = 60
PAGINAS = {"/": "index.html", "/index.html": "index.html", "/panel": "index.html", "/legado": "bishop-legado.html"}
CABECERAS = (("Cache-Control", "no-store"), ("X-Content-Type-Options", "nosniff"),
             ("X-Frame-Options", "DENY"), ("Referrer-Policy", "no-referrer"))
STUB_ESTADO = b"/* en modo servidor los datos llegan por /api/estado */\n"


class ErrorHTTP(Exception):
    def __init__(self, codigo, mensaje):
        Exception.__init__(self, mensaje)
        self.codigo, self.mensaje = codigo, mensaje


def _codigo(e):
    """Código HTTP y mensaje con el que la API cuenta un fallo."""
    if isinstance(e, decidir.ConflictoDecision):
        return 409, str(e)
    if isinstance(e, ErrorHTTP):
        return e.codigo, e.mensaje
    if isinstance(e, musica.NoDisponible):
        return 501, str(e)
    if isinstance(e, ia.MotorApagado):
        return 503, str(e)
    if isinstance(e, ValueError):
        return 400, str(e)
    if isinstance(e, subprocess.TimeoutExpired):
        return 504, "el motor tardó demasiado en responder"
    if isinstance(e, (OSError, RuntimeError)):
        return 502, str(e)
    return 500, "error interno: %s" % e


def _campo(d, nombre):
    if nombre not in d:
        raise ErrorHTTP(400, "falta el campo %s" % nombre)
    return d[nombre]


def _texto(d, nombre):
    v = _campo(d, nombre)
    if not isinstance(v, str):
        raise ErrorHTTP(400, "%s debe ser un texto" % nombre)
    return v


def _entero(d, nombre):
    v = _campo(d, nombre)
    try:
        if isinstance(v, bool):
            raise ValueError
        return int(v)
    except (TypeError, ValueError):
        raise ErrorHTTP(400, "%s debe ser un número entero" % nombre)


def _logico(d, nombre, defecto=None):
    """Un true/false de verdad: "false", 0 o la ausencia no deben contar como una decisión."""
    v = _campo(d, nombre) if defecto is None else d.get(nombre, defecto)
    if not isinstance(v, bool):
        raise ErrorHTTP(400, "%s debe ser verdadero o falso" % nombre)
    return v


# --- rutas de la API: cada una recibe el contexto y devuelve el JSON de la respuesta
def _g_diagnostico(ctx, q):
    return diagnostico(ctx)


def _g_trabajo(ctx, q):
    return compilar.trabajo_publico(ctx)


def _g_nota(ctx, q):
    return conocimiento.ver_nota(ctx, q.get("archivo", [""])[0])


def _g_raw(ctx, q):
    return conocimiento.ver_raw(ctx, q.get("archivo", [""])[0])


def _g_decidir_resueltas(ctx, q):
    return {"resueltas": decidir.resueltas(ctx)}


def _g_estado(ctx, q):
    return estado_cache(ctx, "forzar" in q)


def _g_panel(ctx, q):
    return panel.modelo(ctx, "forzar" in q)


def _g_uso(ctx, q):
    return enrutador.uso(ctx)


def _g_configuracion(ctx, q):
    return config.leer_editor(ctx)


def _g_decidir_item(ctx, q):
    return decidir.abrir(ctx, q.get("id", [""])[0])


def _p_configuracion(ctx, d):
    capa = _texto(d, "capa")
    revision = _texto(d, "revision")
    valores = _campo(d, "valores")
    borrar_ics = _logico(d, "borrar_ics", False)
    try:
        return config.guardar_editor(ctx, capa, valores, revision, borrar_ics)
    except config.ConflictoConfiguracion as e:
        raise ErrorHTTP(409, str(e))


def _propio(ctx, **extra):
    """Respuesta de las rutas que cambian datos propios: las bóvedas siguen igual, así que basta la caché de estado()."""
    return dict(extra, ok=True, panel=panel.modelo(ctx))


def _de_las_bovedas(ctx, **extra):
    """Respuesta de las rutas que cambian ficheros de las bóvedas: se vuelven a leer y salen las dos vistas (panel antiguo y nuevo)."""
    return dict(extra, ok=True, estado=estado_cache(ctx, True), panel=panel.modelo(ctx))


def _p_tarea(ctx, d):
    tareas.alternar(ctx, _texto(d, "archivo"), _entero(d, "linea"), _texto(d, "texto"))
    return _de_las_bovedas(ctx)


def _p_decidir(ctx, d):
    texto = d.get("texto")
    revision = d.get("revision")
    if texto is not None and not isinstance(texto, str):
        raise ErrorHTTP(400, "texto debe ser un texto")
    if revision is not None and not isinstance(revision, str):
        raise ErrorHTTP(400, "revision debe ser un texto")
    r = decidir.decidir(ctx, _texto(d, "id"), _logico(d, "ok"), texto, revision)
    return _de_las_bovedas(ctx, resultado=r)


def _p_decidir_resumen(ctx, d):
    resumen = decidir.resumir(ctx, _texto(d, "id"), _texto(d, "texto"), _texto(d, "revision"))
    return {"ok": True, "resumen": resumen}


def _p_compilar(ctx, d):
    archivos = d.get("archivos") or []
    if not isinstance(archivos, list) or not all(isinstance(a, str) for a in archivos):
        raise ErrorHTTP(400, "archivos debe ser una lista de rutas")
    return {"ok": True, "trabajo": compilar.lanzar(ctx, archivos)}


def _p_cancelar(ctx, d):
    compilar.cancelar(ctx)
    return {"ok": True}


def _p_guardar(ctx, d):
    m = conocimiento.guardar_nota(ctx, _texto(d, "archivo"), _campo(d, "texto"), _campo(d, "mtime"))
    return _de_las_bovedas(ctx, mtime=m)


def _p_descartar(ctx, d):
    conocimiento.descartar_raw(ctx, _texto(d, "archivo"), _logico(d, "deshacer", False))
    return _de_las_bovedas(ctx)


def _p_foco(ctx, d):
    accion = _texto(d, "accion")
    if accion == "iniciar":
        return _propio(ctx, sesion=datos.foco_iniciar(ctx, d.get("texto"), d.get("area"), d.get("minutos")))
    if accion in ("terminar", "descartar"):
        return _propio(ctx, sesion=datos.foco_cerrar(ctx, accion == "terminar"))
    raise ErrorHTTP(400, "accion debe ser iniciar, terminar o descartar")


def _p_habito(ctx, d):
    return _propio(ctx, habito=datos.habito_marcar(ctx, _campo(d, "id"), _logico(d, "hecho")))


def _p_empezar_de_cero(ctx, d):
    return _propio(ctx, corte=datos.empezar_de_cero(ctx, d.get("deshacer", False)))


def _p_tarea_energia(ctx, d):
    return _propio(ctx, tarea=datos.tarea_energia(ctx, _campo(d, "id"), d.get("energia")))


def _p_energia_hoy(ctx, d):
    return _propio(ctx, energia_hoy=datos.energia_hoy_guardar(ctx, d.get("nivel")))


def _p_proyecto_nuevo(ctx, d):
    if d.get("boveda") is True:
        return _de_las_bovedas(ctx, boveda=bovedas.crear(ctx, d.get("nombre")))
    return _propio(ctx, proyecto=ligeros.nuevo(ctx, d.get("nombre"), d.get("area")))


def _p_proyecto_editar(ctx, d):
    return _propio(ctx, proyecto=ligeros.editar(ctx, d.get("id"), {k: v for k, v in d.items() if k != "id"}))


def _p_proyecto_borrar(ctx, d):
    return _propio(ctx, proyecto=ligeros.borrar(ctx, d.get("id")))


def _p_proyecto_a_boveda(ctx, d):
    return _de_las_bovedas(ctx, boveda=ligeros.a_boveda(ctx, d.get("id")))


def _p_diario(ctx, d):
    return _propio(ctx, diario=diario.guardar(ctx, d.get("respuestas"), d.get("animo")))


def _p_trimestral(ctx, d):
    return _propio(ctx, trimestral=trimestral.cerrar(ctx, d.get("nota")))


def _p_vencimiento_nuevo(ctx, d):
    return _propio(ctx, vencimiento=vencimientos.nuevo(ctx, d.get("nombre"), d.get("fecha"), d.get("categoria", "otro"),
                                                       d.get("repeticion", "ninguna"), d.get("aviso", vencimientos.AVISO_DEF),
                                                       d.get("importe"), d.get("area")))


def _p_vencimiento_borrar(ctx, d):
    vencimientos.borrar(ctx, d.get("id"))
    return _propio(ctx)


def _p_vencimiento_renovar(ctx, d):
    return _propio(ctx, vencimiento=vencimientos.renovar(ctx, d.get("id")))


def _p_vencimiento_tarea(ctx, d):
    return _propio(ctx, tarea=vencimientos.a_tarea(ctx, d.get("id")))


def _p_persona_nueva(ctx, d):
    return _propio(ctx, persona=personas.nueva(ctx, d.get("nombre"), d.get("relacion"), d.get("cada"), d.get("cumple"),
                                               d.get("notas"), d.get("proyecto")))


def _p_persona_editar(ctx, d):
    return _propio(ctx, persona=personas.editar(ctx, d.get("id"), {k: v for k, v in d.items() if k != "id"}))


def _p_persona_borrar(ctx, d):
    personas.borrar(ctx, d.get("id"))
    return _propio(ctx)


def _p_persona_contacto(ctx, d):
    return _propio(ctx, persona=personas.contacto(ctx, d.get("id"), d.get("nota")))


def _p_desglosar(ctx, d):
    return _propio(ctx, desglose=desglose.desglosar(ctx, d.get("area"), d.get("objetivo"), d.get("local", True)))


def _p_desglose_aprobar(ctx, d):
    return _propio(ctx, **desglose.aprobar(ctx, d.get("id"), d.get("tareas")))


def _p_desglose_descartar(ctx, d):
    desglose.descartar(ctx, d.get("id"))
    return _propio(ctx)


def _p_recurso_nuevo(ctx, d):
    return _de_las_bovedas(ctx, recurso=recursos.capturar(ctx, d.get("url"), d.get("nota") or "", "panel"))


def _p_recurso_estado(ctx, d):
    return _de_las_bovedas(ctx, estado_recurso=recursos.marcar(ctx, d.get("id"), d.get("estado")))


def _p_recursos_proponer(ctx, d):
    return _de_las_bovedas(ctx, propuestos=recursos.proponer(ctx))


def _p_bloque_nuevo(ctx, d):
    return _propio(ctx, bloque=datos.bloque_nuevo(ctx, d.get("fecha"), d.get("ini"), d.get("minutos"), d.get("texto"),
                                                  d.get("area"), d.get("tarea")))


def _p_bloque_borrar(ctx, d):
    return _propio(ctx, bloque=datos.bloque_borrar(ctx, d.get("id")))


def _p_equilibrio(ctx, d):
    return _propio(ctx, equilibrio=datos.equilibrio_guardar(ctx, d.get("puntos")))


def _p_habito_nuevo(ctx, d):
    return _propio(ctx, habito=datos.habito_nuevo(ctx, d.get("nombre"), d.get("area"), d.get("tipo", "hacer")))


def _p_habito_borrar(ctx, d):
    return _propio(ctx, habito=datos.habito_borrar(ctx, _campo(d, "id")))


def _p_area_objetivos(ctx, d):
    return _propio(ctx, area=datos.area_objetivos(ctx, d.get("area"), d.get("largo"), d.get("objetivos")))


def _p_objetivo(ctx, d):
    return _propio(ctx, objetivo=datos.objetivo_avance(ctx, d.get("area"), d.get("i"), d.get("actual")))


def _p_tarea_nueva(ctx, d):
    t = datos.tarea_nueva(ctx, d.get("texto"), d.get("area"), d.get("minutos"), d.get("due"), voz=d.get("voz", False),
                          prioridad=d.get("prioridad"), energia=d.get("energia"))
    return _propio(ctx, tarea=t)


def _p_tarea_propia(ctx, d):
    return _propio(ctx, tarea=datos.tarea_hecha(ctx, _campo(d, "id"), _logico(d, "hecha")))


def _p_tarea_prioridad(ctx, d):
    return _propio(ctx, tarea=datos.tarea_prioridad(ctx, _campo(d, "id"), _campo(d, "prioridad")))


def _p_apunte(ctx, d):
    return _propio(ctx, apunte=datos.nota_nueva(ctx, d.get("texto"), d.get("area")))


def _p_apunte_borrar(ctx, d):
    return _propio(ctx, borrado=datos.nota_borrar(ctx, _campo(d, "id")))


def _p_foco_semana(ctx, d):
    return _propio(ctx, foco_semana=datos.foco_semana_guardar(ctx, _campo(d, "items")))


def _p_capsula(ctx, d):
    r = capsula.escribir(ctx, _campo(d, "carta"), d.get("abrir"), _logico(d, "reescribir", False))
    return _propio(ctx, capsula=r)


def _g_mappy(ctx, q):
    return mappy.listar(ctx)


def _nombres_proyectos(ctx):
    try:
        return [p["n"] for p in estado_cache(ctx)["proyectos"]][:40]
    except (KeyError, TypeError, OSError, ValueError):
        return []


def _p_mappy_proponer(ctx, d):
    n = mappy.proponer(ctx, d.get("id"), _nombres_proyectos(ctx))
    return dict(mappy.listar(ctx), propuestas=n)


def _p_mappy_resolver(ctx, d):
    for nombre in ("titulo", "area", "fecha", "energia"):
        if d.get(nombre) is not None and not isinstance(d.get(nombre), str):
            raise ErrorHTTP(400, "%s debe ser un texto" % nombre)
    r = mappy.resolver(ctx, _texto(d, "id"), _texto(d, "accion"), d.get("titulo"), d.get("area") or None, d.get("fecha"),
                       d.get("energia"), d.get("minutos"))
    return _propio(ctx, resultado=r, mappy=mappy.listar(ctx))


def _p_ollama(ctx, d):
    return {"text": ia.preguntar_ollama(ctx, _campo(d, "messages"), d.get("model"))}


def _p_music(ctx, d):
    return {"pista": musica.controlar(d.get("cmd"), d.get("lista", ""), demo=ctx.demo)}


def _p_ia(ctx, d):
    for nombre in ("tipo", "proveedor", "boveda"):
        if d.get(nombre) is not None and not isinstance(d.get(nombre), str):
            raise ErrorHTTP(400, "%s debe ser un texto" % nombre)
    return enrutador.preguntar(ctx, _campo(d, "prompt"), d.get("tipo"), d.get("proveedor"), d.get("boveda"))


def _g_chats(ctx, q):
    return chats.ver(ctx)


def _p_chats_recoger(ctx, d):
    maximo = d.get("maximo", 5)
    if not isinstance(maximo, int) or isinstance(maximo, bool):
        raise ErrorHTTP(400, "maximo debe ser un entero")
    proyectos = []
    try:
        proyectos = [{"repo": p.get("repo"), "b": p.get("b")} for p in estado_cache(ctx)["proyectos"]]
    except (KeyError, TypeError, OSError, ValueError):
        pass
    r = chats.recoger(ctx, maximo, proyectos)
    return _de_las_bovedas(ctx, chats=dict(chats.ver(ctx), **r))


def _p_poner_al_dia(ctx, d):
    """Todas las bóvedas de proyecto: recoge los chats pendientes (si se puede), prepara el contexto y propone el STATUS."""
    recogidos = None
    if chats.ver(ctx)["activo"] and chats.carpeta_claude(ctx).is_dir():
        try:
            proyectos = [{"repo": p.get("repo"), "b": p.get("b")} for p in estado_cache(ctx)["proyectos"]]
            recogidos = len(chats.recoger(ctx, 10, proyectos)["recogidas"])
        except (KeyError, TypeError, OSError, ValueError):
            recogidos = None
    r = aldia.poner_al_dia(ctx, aldia.decididos(ctx))
    r["chats"] = recogidos
    return _de_las_bovedas(ctx, al_dia=r)


def _g_agentes(ctx, q):
    proyectos = []
    try:
        proyectos = [{"repo": p.get("repo"), "b": p.get("b")} for p in estado_cache(ctx)["proyectos"]]
    except (KeyError, TypeError, OSError, ValueError):
        pass
    return agentes.ver(ctx, proyectos)


def _g_finanzas(ctx, q):
    return finanzas.ver(ctx, q.get("forzar", [""])[0] == "1")


def _g_bovedas(ctx, q):
    return {"bovedas": bovedas.listar(ctx)}


def _p_boveda_preparar(ctx, d):
    return {"ok": True, "boveda": bovedas.preparar(ctx, _texto(d, "id")), "bovedas": bovedas.listar(ctx)}


def _p_boveda_crear(ctx, d):
    r = bovedas.crear(ctx, _texto(d, "nombre"))
    return _de_las_bovedas(ctx, boveda=r, bovedas=bovedas.listar(ctx))


def _p_claude(ctx, d):
    r = enrutador.preguntar(ctx, _campo(d, "prompt"), "general", "claude")     # pasa por el enrutador para contar el uso
    return {"text": r["text"]}


GETS = {"/api/diagnostico": _g_diagnostico, "/api/trabajo": _g_trabajo, "/api/nota": _g_nota,
        "/api/raw": _g_raw, "/api/estado": _g_estado, "/api/panel": _g_panel,
        "/api/decidir/item": _g_decidir_item, "/api/decidir/resueltas": _g_decidir_resueltas,
        "/api/configuracion": _g_configuracion, "/api/uso": _g_uso,
        "/api/mappy": _g_mappy, "/api/bovedas": _g_bovedas,
        "/api/chats": _g_chats, "/api/agentes": _g_agentes, "/api/finanzas": _g_finanzas}
POSTS = {"/api/tarea": _p_tarea, "/api/decidir": _p_decidir, "/api/compilar": _p_compilar,
         "/api/decidir/resumen": _p_decidir_resumen,
         "/api/compilar/cancelar": _p_cancelar, "/api/nota/guardar": _p_guardar, "/api/raw/descartar": _p_descartar,
         "/api/foco": _p_foco, "/api/habito": _p_habito, "/api/habito/nuevo": _p_habito_nuevo, "/api/habito/borrar": _p_habito_borrar,
         "/api/area/objetivos": _p_area_objetivos, "/api/area/objetivo": _p_objetivo, "/api/tarea/nueva": _p_tarea_nueva,
         "/api/tarea/propia": _p_tarea_propia, "/api/tarea/prioridad": _p_tarea_prioridad, "/api/apunte": _p_apunte, "/api/apunte/borrar": _p_apunte_borrar,
         "/api/capsula": _p_capsula, "/api/semana/foco": _p_foco_semana, "/api/semana/equilibrio": _p_equilibrio, "/api/bloque/nuevo": _p_bloque_nuevo, "/api/vencimiento/nuevo": _p_vencimiento_nuevo, "/api/vencimiento/borrar": _p_vencimiento_borrar,
         "/api/vencimiento/renovar": _p_vencimiento_renovar, "/api/persona/nueva": _p_persona_nueva, "/api/desglosar": _p_desglosar, "/api/recurso/nuevo": _p_recurso_nuevo,
         "/api/recurso/estado": _p_recurso_estado, "/api/recursos/proponer": _p_recursos_proponer,
         "/api/desglose/aprobar": _p_desglose_aprobar, "/api/desglose/descartar": _p_desglose_descartar,
         "/api/persona/editar": _p_persona_editar, "/api/persona/borrar": _p_persona_borrar, "/api/persona/contacto": _p_persona_contacto, "/api/vencimiento/tarea": _p_vencimiento_tarea, "/api/trimestral": _p_trimestral, "/api/diario": _p_diario, "/api/proyecto/nuevo": _p_proyecto_nuevo, "/api/proyecto/editar": _p_proyecto_editar,
         "/api/proyecto/borrar": _p_proyecto_borrar, "/api/proyecto/a-boveda": _p_proyecto_a_boveda, "/api/tarea/energia": _p_tarea_energia, "/api/empezar-de-cero": _p_empezar_de_cero, "/api/energia": _p_energia_hoy, "/api/bloque/borrar": _p_bloque_borrar, "/api/mappy/proponer": _p_mappy_proponer, "/api/mappy/resolver": _p_mappy_resolver,
         "/api/boveda/preparar": _p_boveda_preparar, "/api/boveda/crear": _p_boveda_crear,
         "/api/chats/recoger": _p_chats_recoger, "/api/poner-al-dia": _p_poner_al_dia,
         "/api/ollama": _p_ollama, "/api/music": _p_music, "/api/claude": _p_claude, "/api/ia": _p_ia,
         "/api/configuracion": _p_configuracion}


class Panel(BaseHTTPRequestHandler):
    server_version = "Bishop/" + __version__
    sys_version = ""
    timeout = 30            # un cliente que se queda a medias no se queda con el hilo para siempre

    def log_message(self, *a):
        pass

    @property
    def ctx(self):
        return self.server.ctx

    def _enviar(self, codigo, cuerpo=b"", tipo=None, extra=()):
        self.send_response(codigo)
        if tipo:
            self.send_header("Content-Type", tipo)
        if codigo != 204:
            self.send_header("Content-Length", str(len(cuerpo)))
        for k, v in CABECERAS + tuple(extra):
            self.send_header(k, v)
        self.end_headers()
        if cuerpo:
            self.wfile.write(cuerpo)

    def _json(self, obj, codigo=200):
        self._enviar(codigo, json.dumps(obj, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

    def _error(self, codigo, mensaje):
        self._json({"error": mensaje}, codigo)

    def _pagina(self, nombre):
        f = self.ctx.aqui / nombre
        if not f.is_file():
            return self._error(404, "no encuentro %s" % nombre)
        self._enviar(200, f.read_bytes(), "text/html; charset=utf-8")

    def _host_ok(self):
        p = self.server.server_address[1]
        return self.headers.get("Host") in ("%s:%d" % (HOST, p), "localhost:%d" % p)   # contra DNS rebinding

    def _origen_ok(self):
        p = self.server.server_address[1]
        return self.headers.get("Origin") in (None, "http://%s:%d" % (HOST, p), "http://localhost:%d" % p)

    def _leer(self):
        """Cuerpo de la petición como JSON. ValueError si no lo es; ErrorHTTP si no cabe o la longitud no es válida."""
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            raise ErrorHTTP(400, "Content-Length no válido")
        if n < 0:
            raise ErrorHTTP(400, "Content-Length no válido")
        if n > MAX_CUERPO:
            raise ErrorHTTP(413, "el cuerpo supera los %d MiB" % (MAX_CUERPO // (1024 * 1024)))
        return json.loads(self.rfile.read(n) or b"{}")

    def _cuerpo(self):
        try:
            d = self._leer()
        except ValueError:
            raise ErrorHTTP(400, "JSON no válido")
        if not isinstance(d, dict):
            raise ErrorHTTP(400, "el cuerpo debe ser un objeto JSON")
        return d

    def _atender(self, fn, entrada):
        try:
            res = fn(self.ctx, entrada)
        except Exception as e:                       # la API contesta siempre JSON, nunca una traza
            codigo, mensaje = _codigo(e)
            return self._error(codigo, mensaje[:300])
        self._json(res)

    def _mcp(self):
        try:
            m = self._leer()
        except ErrorHTTP as e:
            return self._error(e.codigo, e.mensaje)
        except ValueError:
            return self._json(mcp.error(None, -32700, "JSON no válido"), 400)
        r = mcp.responder(self.ctx, m)
        if r is None:
            return self._enviar(202)
        self._json(r)

    def do_GET(self):
        self.server.ultimo = time.monotonic()
        if not self._host_ok():
            return self._error(403, "host no permitido")
        self.ctx.recargar()
        url = urlparse(self.path)
        ruta = url.path
        if ruta in PAGINAS:
            return self._pagina(PAGINAS[ruta])
        if ruta == "/mcp":
            return self._enviar(405, extra=(("Allow", "POST"),))
        if ruta == "/estado.js":
            return self._enviar(200, STUB_ESTADO, "text/javascript")
        if ruta == "/favicon.ico":
            return self._enviar(204)
        if ruta in GETS:
            return self._atender(GETS[ruta], parse_qs(url.query, keep_blank_values=True))
        self._error(404, "no encontrado")

    def do_POST(self):
        self.server.ultimo = time.monotonic()
        if not self._host_ok():
            return self._error(403, "host no permitido")
        if not self._origen_ok():
            return self._error(403, "origen no permitido")
        ruta = urlparse(self.path).path
        if ruta == "/mcp":
            return self._mcp()
        if ruta != "/api/apagar" and ruta not in POSTS:
            return self._error(404, "no encontrado")
        self.ctx.recargar()
        try:
            d = self._cuerpo()
        except ErrorHTTP as e:
            return self._error(e.codigo, e.mensaje)
        if ruta == "/api/apagar":
            self._json({"ok": True})
            threading.Thread(target=self.server.shutdown, daemon=True).start()
            return
        self._atender(POSTS[ruta], d)


class Servidor(ThreadingHTTPServer):
    allow_reuse_address = os.name != "nt"   # en Windows evita dos servidores en el mismo puerto
    daemon_threads = True

    def __init__(self, direccion, ctx):
        self.ctx = ctx
        self.ultimo = time.monotonic()
        ThreadingHTTPServer.__init__(self, direccion, Panel)

    def shutdown_request(self, request):
        """Cierra sin dejar datos por leer: si el cliente aún envía el cuerpo de una petición que se rechazó
        sin leerlo, el RST del cierre puede llevarse por delante la respuesta (pasa en Windows)."""
        try:
            request.shutdown(socket.SHUT_WR)
            request.settimeout(0.5)
            limite, restante = time.monotonic() + 2, MAX_CUERPO
            while restante > 0 and time.monotonic() < limite:
                trozo = request.recv(65536)
                if not trozo:
                    break
                restante -= len(trozo)
        except OSError:
            pass
        self.close_request(request)

    def handle_error(self, request, client_address):
        if not isinstance(sys.exc_info()[1], ConnectionError):   # un cliente que corta no es un fallo nuestro
            ThreadingHTTPServer.handle_error(self, request, client_address)


def apagar_anterior(puerto):
    """Pide al servidor que esté en marcha que se cierre y espera a que el puerto quede libre."""
    try:
        req = urllib.request.Request("http://%s:%d/api/apagar" % (HOST, puerto), data=b"{}", method="POST",
                                     headers={"Content-Type": "application/json"})
        urllib.request.urlopen(req, timeout=3).read()
    except Exception:
        pass
    for _ in range(25):
        with socket.socket() as s:
            if s.connect_ex((HOST, puerto)) != 0:
                return True
        time.sleep(0.2)
    return False


def servir(ctx, abrir=True, reiniciar=False, siempre=False, puerto=None, servicio=None):
    """Arranca el panel. servicio es una función que arranca algo que vive con él (el bot de Telegram) y devuelve un objeto con
    parar() o None; se llama cuando el puerto ya es nuestro y, si arranca, el panel no se apaga por inactividad."""
    puerto = int(puerto or ctx.conf.get("puerto") or PUERTO)
    url = "http://%s:%d/" % (HOST, puerto)
    if reiniciar:
        apagar_anterior(puerto)
    try:
        srv = Servidor((HOST, puerto), ctx)
    except OSError:                          # ya está en marcha: solo abre la página
        print("El puerto %d ya está en uso (¿BISHOP ya está en marcha?)." % puerto)
        if abrir:
            webbrowser.open(url)
        return 0

    activo = None
    if servicio is not None:
        try:
            activo = servicio()
        except Exception as e:               # un servicio opcional que falla no tumba el panel
            print("No he podido arrancar un servicio opcional (%s). El panel sigue sin él." % type(e).__name__)

    def vigia():
        while time.monotonic() - srv.ultimo < MINUTOS_INACTIVO * 60:
            time.sleep(30)
        srv.shutdown()

    if not (siempre or activo):
        threading.Thread(target=vigia, daemon=True).start()
    print("BISHOP en %s  (Ctrl+C para parar)" % url)
    if abrir:
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        if activo:
            activo.parar()
        srv.server_close()
    return 0
