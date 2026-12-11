"""Utilidades comunes de las pruebas: demo con fecha fija, bóvedas mínimas, contextos temporales y APIs falsas."""
import http.client
import json
import shutil
import sys
import tempfile
import threading
import time
import unittest
from datetime import date, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

from bishop import demo
from bishop.config import Contexto

HOY = date(2026, 11, 4)          # miércoles; la fecha con la que se congeló tests/golden/estado_demo.json
TAREAS_DEMO = 21                 # tareas que ve estado() en la demo a esa fecha (Ámbar lleva 9 días parado: sus hechas ya no cuentan)
GOLDEN = Path(__file__).resolve().parent / "golden" / "estado_demo.json"

# Nombres de antes de BISHOP. Se montan por trozos para que este fichero no los contenga a la letra.
NOMBRES_ANTIGUOS = ("roboti" + "_cg", "roboti" + "-cg", "Roboti" + " CG", "ROBOTI" + "_",
                    "mother" + "_hq", "Mother" + " HQ", "MOTHER" + "_HQ", "Madre" + " CG", "madre" + "-cg")


def carpeta_temporal(test):
    """Carpeta que se borra sola al terminar la prueba."""
    d = Path(tempfile.mkdtemp(prefix="mhq-test-")).resolve()
    test.addCleanup(shutil.rmtree, str(d), True)
    return d


def esperar(condicion, segundos=15.0, paso=0.02):
    """Espera a que condicion() sea verdadera y devuelve su valor; None si se acaba el tiempo."""
    limite = time.monotonic() + segundos
    while time.monotonic() < limite:
        valor = condicion()
        if valor:
            return valor
        time.sleep(paso)
    return None


class Reloj:
    """Reloj de mentira para un contexto: fija «ahora» (y con él «hoy») y deja avanzarlo a mano."""

    def __init__(self, ctx, cuando=None):
        self.cuando = cuando or datetime(HOY.year, HOY.month, HOY.day, 10, 0, 0)
        ctx._hoy = None
        ctx.reloj = lambda: self.cuando

    def avanzar(self, **tiempo):
        self.cuando += timedelta(**tiempo)
        return self.cuando


class ApiFalsa:
    """Servidor HTTP local para las pruebas: anota cada petición y contesta lo que digan las rutas.

    rutas = {"/ruta": objeto | funcion(peticion) -> objeto | (codigo, objeto)}. Una ruta que falta da 404.
    Cada petición anotada es {"metodo", "ruta", "consulta", "cuerpo"} (el cuerpo, ya como JSON si lo es).
    """

    def __init__(self, test, rutas=None):
        self.rutas = dict(rutas or {})
        self.peticiones = []
        api = self

        class Manejador(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _atender(self):
                n = int(self.headers.get("Content-Length") or 0)
                bruto = self.rfile.read(n) if n else b""
                try:
                    cuerpo = json.loads(bruto.decode("utf-8")) if bruto else None
                except ValueError:
                    cuerpo = bruto
                url = urlparse(self.path)
                peticion = {"metodo": self.command, "ruta": url.path, "consulta": url.query, "cuerpo": cuerpo}
                api.peticiones.append(peticion)
                accion = api.rutas.get(url.path)
                codigo, salida = 404, {"error": "no encontrado"}
                if accion is not None:
                    res = accion(peticion) if callable(accion) else accion
                    codigo, salida = res if isinstance(res, tuple) else (200, res)
                datos = json.dumps(salida).encode("utf-8")
                self.send_response(codigo)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(datos)))
                self.end_headers()
                self.wfile.write(datos)

            do_GET = do_POST = _atender

        self.servidor = ThreadingHTTPServer(("127.0.0.1", 0), Manejador)
        self.servidor.daemon_threads = True
        self.url = "http://127.0.0.1:%d" % self.servidor.server_address[1]
        self.hilo = threading.Thread(target=lambda: self.servidor.serve_forever(poll_interval=0.02), daemon=True)
        self.hilo.start()
        test.addCleanup(self.cerrar)

    def cerrar(self):
        self.servidor.shutdown()
        self.servidor.server_close()
        self.hilo.join(5)

    def a(self, ruta):
        """Peticiones recibidas en esa ruta."""
        return [p for p in self.peticiones if p["ruta"] == ruta]


class Respuesta:
    def __init__(self, codigo, cabeceras, cuerpo):
        self.codigo, self.cabeceras, self.cuerpo = codigo, cabeceras, cuerpo

    def json(self):
        return json.loads(self.cuerpo.decode("utf-8"))

    def cab(self, nombre):
        return self.cabeceras.get(nombre)


class ServidorPrueba:
    """Servidor de BISHOP de verdad, en un puerto libre, con peticiones HTTP crudas para poder falsear cabeceras."""

    def __init__(self, test, ctx):
        from bishop.servidor import Servidor
        self.ctx = ctx
        self.servidor = Servidor(("127.0.0.1", 0), ctx)
        self.puerto = self.servidor.server_address[1]
        self.hilo = threading.Thread(target=lambda: self.servidor.serve_forever(poll_interval=0.02), daemon=True)
        self.hilo.start()
        test.addCleanup(self.cerrar)

    def cerrar(self):
        if self.hilo.is_alive():
            self.servidor.shutdown()
        self.servidor.server_close()
        self.hilo.join(5)

    def pedir(self, metodo, ruta, cuerpo=None, **cabeceras):
        """Respuesta. cuerpo: dict/list → JSON; str/bytes → tal cual; None → sin cuerpo.
        Las cabeceras llevan guion bajo en lugar de guion (Content_Length → Content-Length)."""
        h = {"Host": "127.0.0.1:%d" % self.puerto}
        h.update({k.replace("_", "-"): v for k, v in cabeceras.items()})
        if cuerpo is not None and not isinstance(cuerpo, (bytes, str)):
            cuerpo = json.dumps(cuerpo)
            h.setdefault("Content-Type", "application/json")
        if isinstance(cuerpo, str):
            cuerpo = cuerpo.encode("utf-8")
        con = http.client.HTTPConnection("127.0.0.1", self.puerto, timeout=10)
        try:
            con.request(metodo, ruta, body=cuerpo, headers=h)
            r = con.getresponse()
            return Respuesta(r.status, r.msg, r.read())
        finally:
            con.close()

    def get(self, ruta, **cabeceras):
        return self.pedir("GET", ruta, **cabeceras)

    def post(self, ruta, cuerpo=None, **cabeceras):
        return self.pedir("POST", ruta, {} if cuerpo is None else cuerpo, **cabeceras)


def programa_falso(test, codigo, nombre="claude_falso.py"):
    """Un «claude» de mentira: un script de Python con ese código. Devuelve el valor para claude.comando.

    El script lee el prompt por stdin y recibe los argumentos que le pasa el panel (-p, --permission-mode…).
    """
    ruta = carpeta_temporal(test) / nombre
    ruta.write_bytes(codigo.encode("utf-8"))
    if " " in str(ruta):
        raise unittest.SkipTest("la carpeta temporal tiene espacios y el comando de prueba no los admite")
    return '"%s" %s' % (sys.executable, ruta)


def contexto_demo(test, hoy=HOY):
    """Contexto sobre una copia de demo/ con las fechas de «hoy». Su carpeta de código (aqui) es temporal y vacía."""
    base = carpeta_temporal(test)
    (base / "aqui").mkdir()
    return demo.contexto(base / "demo", hoy=hoy, aqui=base / "aqui")


def escribir(raiz, ruta, texto, fin="\n"):
    """Crea un fichero de texto UTF-8 con los saltos de línea indicados (por defecto LF)."""
    p = Path(raiz) / ruta
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(texto.replace("\n", fin).encode("utf-8"))
    return p


def instantanea(*carpetas):
    """{ruta: (tamaño, mtime_ns)} de todos los ficheros bajo las carpetas. Sirve para comprobar que algo no escribe."""
    foto = {}
    for carpeta in carpetas:
        if Path(carpeta).is_dir():
            for p in sorted(Path(carpeta).rglob("*")):
                if p.is_file():
                    st = p.stat()
                    foto[str(p)] = (st.st_size, st.st_mtime_ns)
    return foto


def contexto_vacio(test, bovedas=("Proy-vault",), conocimiento="Kb-vault", hoy=HOY, **conf):
    """Contexto sobre carpetas vacías (sin demo): cada prueba escribe solo los ficheros que necesita."""
    base = carpeta_temporal(test)
    raiz, datos, aqui = base / "bovedas", base / "datos", base / "aqui"
    raiz.mkdir()
    aqui.mkdir()
    for nombre in tuple(bovedas) + (conocimiento,):
        (raiz / nombre).mkdir(exist_ok=True)
    c = {"bovedas": list(bovedas), "conocimiento": conocimiento, "ollama": {"activo": False}, "claude": {"activo": False}}
    c.update(conf)
    return Contexto(raiz, datos, conf=c, aqui=aqui, hoy=hoy)
