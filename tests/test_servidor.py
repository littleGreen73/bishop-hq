import json
import socket
import subprocess
import threading
import unittest
from unittest import mock

from mother_hq import __version__, datos, ia, musica, registro, servidor
from mother_hq.servidor import ErrorHTTP, MAX_CUERPO, STUB_ESTADO, _codigo

from .ayuda import TAREAS_DEMO, ApiFalsa, Reloj, ServidorPrueba, contexto_demo, escribir, esperar, instantanea, programa_falso

PAGINA_LEGADO = "<!doctype html><title>legado</title>"
PAGINA_NUEVA = "<!doctype html><title>nueva</title>"
CABECERAS = {"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY",
             "Referrer-Policy": "no-referrer"}
NOTA = "Knowledge-vault/wiki/conceptos/deuda-tecnica.md"
RAW = "Knowledge-vault/raw/inbox/idea-panel-de-energia.md"
REVISAR = "Hodie-vault/revisar/criterio-de-aceptacion.md"
PARA_CONOCIMIENTO = "Hodie-vault/_para_conocimiento/patron-de-reintentos.md"


def arrancar(test, paginas=True):
    ctx = contexto_demo(test)
    if paginas:
        escribir(ctx.aqui, "mother-hq.html", PAGINA_LEGADO)
        escribir(ctx.aqui, "index.html", PAGINA_NUEVA)
    return ServidorPrueba(test, ctx)


class Base(unittest.TestCase):
    def setUp(self):
        self.s = arrancar(self)
        self.ctx = self.s.ctx

    def host(self, nombre):
        return nombre % self.s.puerto if "%d" in nombre else nombre

    def estado(self):
        return self.s.get("/api/estado?forzar").json()


class TestPaginas(Base):
    def test_rutas_de_las_paginas(self):
        for ruta, pagina in (("/", PAGINA_NUEVA), ("/index.html", PAGINA_NUEVA), ("/madre", PAGINA_NUEVA),
                             ("/madre?desde=prueba", PAGINA_NUEVA), ("/legado", PAGINA_LEGADO),
                             ("/legado?desde=prueba", PAGINA_LEGADO)):
            with self.subTest(ruta=ruta):
                r = self.s.get(ruta)
                self.assertEqual((r.codigo, r.cuerpo.decode("utf-8"), r.cab("Content-Type")),
                                 (200, pagina, "text/html; charset=utf-8"))

    def test_falta_el_fichero_de_la_pagina(self):
        s = arrancar(self, paginas=False)
        for ruta, falta in (("/", "index.html"), ("/madre", "index.html"), ("/legado", "mother-hq.html")):
            with self.subTest(ruta=ruta):
                r = s.get(ruta)
                self.assertEqual((r.codigo, r.json()), (404, {"error": "no encuentro " + falta}))

    def test_favicon_sin_contenido(self):
        r = self.s.get("/favicon.ico")
        self.assertEqual((r.codigo, r.cuerpo, r.cab("Content-Length")), (204, b"", None))

    def test_estado_js_es_un_resguardo(self):
        r = self.s.get("/estado.js")
        self.assertEqual((r.codigo, r.cab("Content-Type"), r.cuerpo), (200, "text/javascript", STUB_ESTADO))

    def test_rutas_desconocidas(self):
        for ruta in ("/nada", "/api/nada", "/api", "/mother_hq.json", "/.gmail_clave", "/datos/decisiones.jsonl",
                     "/estado.json", "/tests/ayuda.py", "/..%2f..%2fmother_hq.json"):
            with self.subTest(ruta=ruta):
                r = self.s.get(ruta)
                self.assertEqual((r.codigo, r.json()), (404, {"error": "no encontrado"}))

    def test_no_sirve_ficheros_de_la_carpeta_de_codigo(self):
        escribir(self.ctx.aqui, "secreto.txt", "no debe salir")
        escribir(self.ctx.aqui, "mother_hq.json", "{}")
        for ruta in ("/secreto.txt", "/mother_hq.json"):
            with self.subTest(ruta=ruta):
                self.assertEqual(self.s.get(ruta).codigo, 404)

    def test_cabeceras_de_seguridad_en_todas_las_respuestas(self):
        peticiones = (("GET", "/"), ("GET", "/madre"), ("GET", "/legado"), ("GET", "/favicon.ico"), ("GET", "/estado.js"),
                      ("GET", "/nada"), ("GET", "/api/estado"), ("GET", "/api/madre"), ("GET", "/api/nota"), ("GET", "/mcp"),
                      ("POST", "/api/nada"), ("POST", "/api/tarea"), ("POST", "/api/foco"), ("POST", "/mcp"))
        for metodo, ruta in peticiones:
            with self.subTest(peticion="%s %s" % (metodo, ruta)):
                r = self.s.pedir(metodo, ruta, {} if metodo == "POST" else None)
                for nombre, valor in CABECERAS.items():
                    self.assertEqual(r.cab(nombre), valor)

    def test_hasta_los_rechazos_llevan_las_cabeceras(self):
        r = self.s.get("/api/estado", Host="evil.example")
        self.assertEqual(r.codigo, 403)
        self.assertEqual({k: r.cab(k) for k in CABECERAS}, CABECERAS)

    def test_no_concede_permisos_entre_origenes(self):
        for r in (self.s.get("/api/estado", Origin="http://evil.example"), self.s.pedir("OPTIONS", "/api/estado"),
                  self.s.pedir("OPTIONS", "/api/tarea", Origin="http://evil.example")):
            with self.subTest(codigo=r.codigo):
                self.assertNotIn("Access-Control-Allow-Origin", r.cabeceras)
        self.assertEqual(self.s.pedir("OPTIONS", "/api/tarea", Origin="http://evil.example").codigo, 501)

    def test_la_respuesta_no_dice_la_version_de_python(self):
        servidor_ = self.s.get("/").cab("Server")
        self.assertTrue(servidor_.startswith("MotherHQ/" + __version__))
        self.assertNotIn("Python", servidor_)

    def test_solo_escucha_en_localhost(self):
        self.assertEqual(self.s.servidor.server_address[0], "127.0.0.1")


class TestHostYOrigen(Base):
    def test_host_no_permitido(self):
        for host in ("evil.example", "evil.example:%d", "127.0.0.1", "localhost", "127.0.0.1:1", "0.0.0.0:%d",
                     "127.0.0.1.evil.example:%d", ""):
            with self.subTest(host=host):
                r = self.s.get("/api/estado", Host=self.host(host))
                self.assertEqual((r.codigo, r.json()), (403, {"error": "host no permitido"}))

    def test_localhost_es_un_host_valido(self):
        self.assertEqual(self.s.get("/api/diagnostico", Host="localhost:%d" % self.s.puerto).codigo, 200)

    def test_el_host_tambien_se_comprueba_en_post_y_en_mcp(self):
        for ruta in ("/api/compilar/cancelar", "/mcp"):
            with self.subTest(ruta=ruta):
                r = self.s.post(ruta, Host="evil.example")
                self.assertEqual((r.codigo, r.json()), (403, {"error": "host no permitido"}))

    def test_origen_no_permitido_en_post(self):
        for origen in ("http://evil.example", "https://127.0.0.1:%d", "http://127.0.0.1:1", "null",
                       "http://127.0.0.1:%d.evil.example", "http://localhost"):
            with self.subTest(origen=origen):
                for ruta in ("/api/compilar/cancelar", "/api/apagar", "/mcp"):
                    r = self.s.post(ruta, Origin=self.host(origen))
                    self.assertEqual((r.codigo, r.json()), (403, {"error": "origen no permitido"}))
        self.assertTrue(self.s.hilo.is_alive())

    def test_un_origen_ajeno_no_deja_ninguna_huella(self):
        antes = instantanea(self.ctx.raiz, self.ctx.datos)
        r = self.s.post("/api/decidir", {"id": REVISAR, "ok": True}, Origin="http://evil.example")
        self.assertEqual(r.codigo, 403)
        self.assertEqual(instantanea(self.ctx.raiz, self.ctx.datos), antes)

    def test_origenes_validos(self):
        for origen in (None, "http://127.0.0.1:%d", "http://localhost:%d"):
            with self.subTest(origen=origen):
                cab = {} if origen is None else {"Origin": self.host(origen)}
                r = self.s.post("/api/compilar/cancelar", **cab)
                self.assertEqual((r.codigo, r.json()), (400, {"error": "No hay ninguna compilación en marcha."}))

    def test_get_no_exige_origen(self):
        self.assertEqual(self.s.get("/api/diagnostico", Origin="http://evil.example").codigo, 200)


class TestEditorConfiguracion(Base):
    def setUp(self):
        super().setUp()
        self.ctx.carpeta_conf = self.ctx.aqui
        escribir(self.ctx.aqui, "mother_hq.json", json.dumps({
            "bovedas": ["Vault común"],
            "calendario": {"ics": "https://private.example/calendar.ics"},
        }))
        escribir(self.ctx.aqui, "mother_hq.local.json", json.dumps({
            "ollama": {"modelo": "qwen-local"},
            "gmail": {"usuario": "persona@example.com"},
        }))

    def test_get_lee_las_dos_capas_sin_devolver_la_url_privada(self):
        r = self.s.get("/api/configuracion")
        self.assertEqual(r.codigo, 200)
        j = r.json()
        self.assertEqual(j["capas"]["comun"]["bovedas"], ["Vault común"])
        self.assertEqual(j["capas"]["equipo"]["ollama"]["modelo"], "qwen-local")
        self.assertEqual(j["capas"]["equipo"]["gmail"]["usuario"], "persona@example.com")
        self.assertEqual(j["capas"]["comun"]["calendario"]["ics"], "")
        self.assertEqual(j["capas"]["equipo"]["calendario"]["ics"], "")
        self.assertEqual(j["ics"], {"comun": True, "equipo": False, "efectivo": True})
        self.assertNotIn("private.example", r.cuerpo.decode("utf-8"))
        self.assertNotIn("mother_hq.local.json", r.cuerpo.decode("utf-8"))

    def test_post_actualiza_solo_la_capa_local_y_preserva_valores_secretos_vacios(self):
        estado = self.s.get("/api/configuracion").json()
        equipo = estado["capas"]["equipo"]
        equipo["ollama"]["modelo"] = "modelo-nuevo"
        equipo["gmail"]["max"] = 25
        r = self.s.post("/api/configuracion", {
            "capa": "equipo", "revision": estado["revisiones"]["equipo"],
            "valores": {"ollama": equipo["ollama"], "gmail": equipo["gmail"],
                        "calendario": equipo["calendario"]},
            "borrar_ics": False,
        })
        self.assertEqual(r.codigo, 200, r.json())
        local = json.loads((self.ctx.aqui / "mother_hq.local.json").read_text(encoding="utf-8"))
        comun = json.loads((self.ctx.aqui / "mother_hq.json").read_text(encoding="utf-8"))
        self.assertEqual(local["ollama"], {"modelo": "modelo-nuevo"})
        self.assertEqual(local["gmail"], {"usuario": "persona@example.com", "max": 25})
        self.assertNotIn("calendario", local)
        self.assertEqual(comun["calendario"]["ics"], "https://private.example/calendar.ics")
        self.assertTrue(r.json()["editor"]["ics"]["efectivo"])

    def test_post_a_comun_guarda_cambios_y_advierte_si_necesita_reinicio(self):
        estado = self.s.get("/api/configuracion").json()
        valores = estado["capas"]["comun"]
        valores["puerto"] = 8780
        valores["ollama"]["modelo"] = "qwen-compartido"
        r = self.s.post("/api/configuracion", {
            "capa": "comun", "revision": estado["revisiones"]["comun"],
            "valores": {"puerto": valores["puerto"], "ollama": valores["ollama"]},
            "borrar_ics": False,
        })
        self.assertEqual(r.codigo, 200, r.json())
        self.assertTrue(r.json()["reiniciar"])
        comun = json.loads((self.ctx.aqui / "mother_hq.json").read_text(encoding="utf-8"))
        self.assertEqual(comun["puerto"], 8780)
        self.assertEqual(comun["ollama"]["modelo"], "qwen-compartido")
        self.assertEqual(self.ctx.conf["ollama"]["modelo"], "qwen-local",
                         "el valor local sigue prevaleciendo sobre el cambio común")

    def test_post_rechaza_edicion_concurrente_y_campos_no_permitidos(self):
        estado = self.s.get("/api/configuracion").json()
        escribir(self.ctx.aqui, "mother_hq.local.json", '{"ollama":{"modelo":"otra-edicion"}}')
        stale = self.s.post("/api/configuracion", {
            "capa": "equipo", "revision": estado["revisiones"]["equipo"],
            "valores": {"ollama": {"modelo": "pisar"}}, "borrar_ics": False,
        })
        self.assertEqual((stale.codigo, stale.json()), (409, {"error": "La configuración cambió desde que la abriste. Recarga antes de guardar."}))
        actual = self.s.get("/api/configuracion").json()
        invalido = self.s.post("/api/configuracion", {
            "capa": "equipo", "revision": actual["revisiones"]["equipo"],
            "valores": {"desconocido": "valor"}, "borrar_ics": False,
        })
        self.assertEqual(invalido.codigo, 400)
        self.assertIn("no permitido", invalido.json()["error"])

    def test_post_elimina_solo_la_url_de_la_capa_seleccionada_si_se_pide(self):
        estado = self.s.get("/api/configuracion").json()
        r = self.s.post("/api/configuracion", {
            "capa": "comun", "revision": estado["revisiones"]["comun"],
            "valores": {"calendario": {"ics": ""}}, "borrar_ics": True,
        })
        self.assertEqual(r.codigo, 200, r.json())
        self.assertNotIn("ics", json.loads((self.ctx.aqui / "mother_hq.json").read_text(encoding="utf-8")).get("calendario", {}))
        self.assertFalse(r.json()["editor"]["ics"]["efectivo"])

    def test_post_valida_tipos_y_valores_del_esquema(self):
        estado = self.s.get("/api/configuracion").json()
        for valores in ({"puerto": True}, {"puerto": 70000}, {"bovedas": []},
                        {"telegram": {"chat_ids": ["no-es-un-numero"]}}):
            with self.subTest(valores=valores):
                r = self.s.post("/api/configuracion", {
                    "capa": "equipo", "revision": estado["revisiones"]["equipo"],
                    "valores": valores, "borrar_ics": False,
                })
                self.assertEqual(r.codigo, 400)
        self.assertEqual(json.loads((self.ctx.aqui / "mother_hq.local.json").read_text(encoding="utf-8"))["ollama"]["modelo"], "qwen-local")

    def test_configuracion_rechaza_origenes_ajenos(self):
        r = self.s.post("/api/configuracion", {
            "capa": "equipo", "revision": "ausente", "valores": {}, "borrar_ics": False,
        }, Origin="http://evil.example")
        self.assertEqual((r.codigo, r.json()), (403, {"error": "origen no permitido"}))


class TestCuerpos(Base):
    def test_cuerpo_demasiado_grande_se_rechaza_sin_leerlo(self):
        r = self.s.pedir("POST", "/api/tarea", None, Content_Length=str(MAX_CUERPO + 1))
        self.assertEqual((r.codigo, r.json()), (413, {"error": "el cuerpo supera los 4 MiB"}))

    def test_un_cuerpo_justo_en_el_limite_se_lee(self):
        r = self.s.pedir("POST", "/api/tarea", "{" + " " * (MAX_CUERPO - 2) + "}")
        self.assertEqual((r.codigo, r.json()), (400, {"error": "falta el campo archivo"}))

    def test_longitud_no_valida(self):
        for valor in ("abc", "-1", "1.5"):
            with self.subTest(valor=valor):
                r = self.s.pedir("POST", "/api/tarea", None, Content_Length=valor)
                self.assertEqual((r.codigo, r.json()), (400, {"error": "Content-Length no válido"}))

    def test_json_no_valido(self):
        for cuerpo in ('{"a":', "no es json", b"\xff\xfe\x00", "{'a': 1}"):
            with self.subTest(cuerpo=cuerpo):
                r = self.s.pedir("POST", "/api/tarea", cuerpo)
                self.assertEqual((r.codigo, r.json()), (400, {"error": "JSON no válido"}))

    def test_el_cuerpo_debe_ser_un_objeto(self):
        for cuerpo in ("[]", '"x"', "5", "null", "true", '[{"archivo": "x"}]'):
            with self.subTest(cuerpo=cuerpo):
                r = self.s.pedir("POST", "/api/tarea", cuerpo)
                self.assertEqual((r.codigo, r.json()), (400, {"error": "el cuerpo debe ser un objeto JSON"}))

    def test_un_cuerpo_vacio_es_un_objeto_vacio(self):
        r = self.s.pedir("POST", "/api/tarea", None)
        self.assertEqual((r.codigo, r.json()), (400, {"error": "falta el campo archivo"}))

    def test_post_a_una_ruta_desconocida_no_lee_el_cuerpo(self):
        r = self.s.pedir("POST", "/api/nada", None, Content_Length=str(MAX_CUERPO + 1))
        self.assertEqual((r.codigo, r.json()), (404, {"error": "no encontrado"}))

    def test_una_peticion_rechazada_con_cuerpo_recibe_su_respuesta(self):
        # se rechaza sin leer el cuerpo; si el cierre dejara datos sin leer, el RST se llevaría la respuesta (Windows)
        cuerpo = {"relleno": "x" * 300000}
        casos = (("/api/tarea", {"Host": "evil.example"}, 403), ("/api/tarea", {"Origin": "http://evil.example"}, 403),
                 ("/mcp", {"Host": "evil.example"}, 403), ("/api/nada", {}, 404))
        for ruta, cabeceras, codigo in casos:
            for i in range(8):
                with self.subTest(ruta=ruta, cabeceras=cabeceras, intento=i):
                    self.assertEqual(self.s.pedir("POST", ruta, cuerpo, **cabeceras).codigo, codigo)

    def test_las_rutas_get_no_aceptan_post_ni_al_reves(self):
        self.assertEqual(self.s.post("/api/estado").codigo, 404)
        self.assertEqual(self.s.post("/api/madre").codigo, 404)
        self.assertEqual(self.s.get("/api/tarea").codigo, 404)
        self.assertEqual(self.s.get("/api/foco").codigo, 404)
        self.assertEqual(self.s.post("/").codigo, 404)

    def test_un_cliente_que_deja_la_peticion_a_medias_no_se_queda_con_el_hilo(self):
        with mock.patch.object(servidor.Panel, "timeout", 0.3):
            con = socket.create_connection(("127.0.0.1", self.s.puerto), timeout=5)
            self.addCleanup(con.close)
            con.sendall(("POST /api/tarea HTTP/1.0\r\nHost: 127.0.0.1:%d\r\nContent-Length: 50\r\n\r\n{" % self.s.puerto).encode())
            self.assertEqual(con.recv(1024), b"")       # el servidor cuelga sin contestar cuando se agota la espera
        self.assertEqual(self.s.get("/api/diagnostico").codigo, 200)

    def test_el_tiempo_de_espera_no_corta_a_un_cliente_normal(self):
        self.assertGreaterEqual(servidor.Panel.timeout, 10)
        self.assertEqual(self.s.post("/api/tarea", {"archivo": "x"}).codigo, 400)

    def test_las_respuestas_son_json_utf8(self):
        r = self.s.get("/api/estado")
        self.assertEqual(r.cab("Content-Type"), "application/json; charset=utf-8")
        self.assertIn("Proyecto Ámbar", r.cuerpo.decode("utf-8"))
        self.assertEqual(int(r.cab("Content-Length")), len(r.cuerpo))


class TestMcpPorHttp(Base):
    def rpc(self, metodo, params=None, id_=1, **cabeceras):
        m = {"jsonrpc": "2.0", "id": id_, "method": metodo}
        if params is not None:
            m["params"] = params
        return self.s.post("/mcp", m, **cabeceras)

    def test_ping_e_initialize(self):
        self.assertEqual(self.rpc("ping").json(), {"jsonrpc": "2.0", "id": 1, "result": {}})
        r = self.rpc("initialize", {"protocolVersion": "2025-06-18"}).json()
        self.assertEqual((r["result"]["protocolVersion"], r["result"]["serverInfo"]["name"]), ("2025-06-18", "madre-cg"))

    def test_las_notificaciones_dan_202_sin_cuerpo(self):
        r = self.s.post("/mcp", {"jsonrpc": "2.0", "method": "notifications/initialized"})
        self.assertEqual((r.codigo, r.cuerpo, r.cab("Content-Length")), (202, b"", "0"))

    def test_json_no_valido(self):
        r = self.s.post("/mcp", "{no")
        j = r.json()
        self.assertEqual((r.codigo, j["error"]["code"], j["id"]), (400, -32700, None))

    def test_lote_no_admitido(self):
        self.assertEqual(self.s.post("/mcp", [{"jsonrpc": "2.0", "id": 1, "method": "ping"}]).json()["error"]["code"], -32600)

    def test_cuerpo_demasiado_grande_o_longitud_no_valida(self):
        r = self.s.pedir("POST", "/mcp", None, Content_Length=str(MAX_CUERPO + 1))
        self.assertEqual((r.codigo, r.json()), (413, {"error": "el cuerpo supera los 4 MiB"}))
        r = self.s.pedir("POST", "/mcp", None, Content_Length="abc")
        self.assertEqual((r.codigo, r.json()), (400, {"error": "Content-Length no válido"}))

    def test_get_no_esta_permitido(self):
        r = self.s.get("/mcp")
        self.assertEqual((r.codigo, r.cab("Allow"), r.cuerpo), (405, "POST", b""))

    def test_una_herramienta_de_punta_a_punta(self):
        r = self.rpc("tools/call", {"name": "tareas_listar", "arguments": {"columna": "b"}}).json()["result"]
        self.assertFalse(r["isError"])
        self.assertEqual([t["x"] for t in json.loads(r["content"][0]["text"])], ["Integración con el ERP del cliente"])

    def test_un_nombre_de_herramienta_que_no_es_texto_no_tumba_la_conexion(self):
        for nombre in (["tareas_listar"], {"x": 1}):
            with self.subTest(nombre=nombre):
                r = self.rpc("tools/call", {"name": nombre})
                self.assertEqual((r.codigo, r.json()["error"]["code"]), (200, -32602))

    def test_el_origen_ajeno_tambien_se_rechaza(self):
        r = self.rpc("ping", Origin="http://evil.example")
        self.assertEqual((r.codigo, r.json()), (403, {"error": "origen no permitido"}))


class TestApiLectura(Base):
    def test_estado(self):
        e = self.s.get("/api/estado").json()
        self.assertEqual(e["hoy"], "2026-11-04")
        self.assertEqual(len(e["tareas"]), TAREAS_DEMO)
        self.assertEqual(len(e["decidir"]), 6)

    def test_forzar_recalcula(self):
        with mock.patch.object(servidor, "estado_cache", return_value={"x": 1}) as m:
            for ruta, forzado in (("/api/estado", False), ("/api/estado?forzar", True), ("/api/estado?forzar=1", True),
                                  ("/api/estado?forzar=", True), ("/api/estado?otro=1", False)):
                with self.subTest(ruta=ruta):
                    self.assertEqual(self.s.get(ruta).json(), {"x": 1})
                    self.assertEqual(m.call_args[0][1], forzado)

    def test_diagnostico(self):
        d = self.s.get("/api/diagnostico").json()
        self.assertEqual((d["version"], d["gmail"], d["calendario"]), (__version__, "ok", "ok"))
        self.assertEqual(d["bovedas_sin_encontrar"], [])

    def test_madre(self):
        m = self.s.get("/api/madre").json()
        self.assertEqual((m["fuente"], m["hoy"]), ("demo", "2026-11-04"))
        self.assertEqual(m["ahora"]["tarea"]["x"], "Renovar el carné de la biblioteca")
        self.assertEqual([h["n"] for h in m["habitos"]][:2], ["Entreno", "Macros apuntadas"])
        self.assertEqual([p["n"] for p in m["proyectos"]], ["Proyecto Faro", "Software Factory", "Proyecto Ámbar"])

    def test_madre_forzar_recalcula(self):
        with mock.patch.object(servidor.madre, "modelo", return_value={"x": 1}) as m:
            for ruta, forzado in (("/api/madre", False), ("/api/madre?forzar", True), ("/api/madre?forzar=1", True),
                                  ("/api/madre?forzar=", True), ("/api/madre?otro=1", False)):
                with self.subTest(ruta=ruta):
                    self.assertEqual(self.s.get(ruta).json(), {"x": 1})
                    self.assertEqual(m.call_args[0][1], forzado)

    def test_madre_y_estado_cuentan_lo_mismo(self):
        m, e = self.s.get("/api/madre").json(), self.s.get("/api/estado").json()
        self.assertEqual((m["hoy"], m["bandeja"], m["decidir"], m["biblia"]), (e["hoy"], e["bandeja"], e["decidir"], e["biblia"]))
        self.assertEqual(len(m["proyectos"]), len(e["proyectos"]))

    def test_trabajo_libre(self):
        self.assertEqual(self.s.get("/api/trabajo").json(), {"estado": "libre"})

    def test_ver_una_nota_del_wiki(self):
        n = self.s.get("/api/nota?archivo=" + NOTA).json()
        self.assertEqual((n["archivo"], n["editable"], n["cortado"]), (NOTA, True, False))
        self.assertTrue(n["mtime"].isdigit())
        self.assertIn("deuda", n["texto"].lower())

    def test_una_captura_se_puede_leer_pero_no_editar(self):
        n = self.s.get("/api/nota?archivo=" + RAW).json()
        self.assertEqual((n["editable"], n["archivo"]), (False, RAW))

    def test_ver_una_captura_cruda(self):
        n = self.s.get("/api/raw?archivo=" + RAW).json()
        self.assertEqual((n["archivo"], n["cortado"]), (RAW, False))
        self.assertGreater(n["bytes"], 0)

    def test_rutas_no_permitidas(self):
        casos = ("", "../x.md", "Knowledge-vault/../../x.md", "C%3A%5CWindows%5Cwin.ini", "/etc/passwd", "%2Fetc%2Fpasswd.md",
                 "Hodie-vault/revisar/criterio-de-aceptacion.md", "Knowledge-vault/wiki/conceptos", "Knowledge-vault/wiki/nada.md",
                 "Knowledge-vault/wiki/conceptos/deuda-tecnica.txt", "Knowledge-vault/index.md")
        for archivo in casos:
            for ruta in ("/api/nota", "/api/raw"):
                with self.subTest(ruta=ruta, archivo=archivo):
                    r = self.s.get("%s?archivo=%s" % (ruta, archivo))
                    self.assertEqual(r.codigo, 400)
                    self.assertIn("error", r.json())

    def test_una_nota_del_wiki_no_se_abre_como_captura(self):
        r = self.s.get("/api/raw?archivo=" + NOTA)
        self.assertEqual((r.codigo, r.json()["error"]), (400, "solo se aceptan ficheros .md de raw/ de la bóveda de conocimiento"))

    def test_leer_no_modifica_nada(self):
        antes = instantanea(self.ctx.raiz, self.ctx.datos, self.ctx.aqui)
        for ruta in ("/api/estado", "/api/estado?forzar", "/api/madre", "/api/madre?forzar", "/api/diagnostico", "/api/trabajo",
                     "/api/nota?archivo=" + NOTA, "/api/raw?archivo=" + RAW, "/", "/madre", "/legado", "/estado.js"):
            self.assertEqual(self.s.get(ruta).codigo, 200)
        self.assertEqual(instantanea(self.ctx.raiz, self.ctx.datos, self.ctx.aqui), antes)


class TestApiTareas(Base):
    def vencida(self):
        return next(t for t in self.estado()["tareas"] if t["col"] == "v")

    def test_marcar_una_tarea(self):
        t = self.vencida()
        r = self.s.post("/api/tarea", {"archivo": t["archivo"], "linea": t["linea"], "texto": t["texto"]})
        self.assertEqual(r.codigo, 200)
        j = r.json()
        self.assertTrue(j["ok"])
        self.assertIn(t["x"], [x["x"] for x in j["estado"]["tareas"] if x["col"] == "d"])
        self.assertNotIn(t["x"], [x["x"] for x in j["estado"]["tareas"] if x["col"] == "v"])
        linea = (self.ctx.raiz / t["archivo"]).read_text(encoding="utf-8").split("\n")[t["linea"]]
        self.assertIn("- [x] Pagar el seguro del coche", linea)
        self.assertIn("✅ 2026-11-04", linea)
        self.assertIn(t["id"], j["madre"]["hechas_hoy"])           # el panel nuevo recibe lo mismo, ya recalculado

    def test_repetir_la_peticion_con_el_texto_viejo_falla(self):
        t = self.vencida()
        datos = {"archivo": t["archivo"], "linea": t["linea"], "texto": t["texto"]}
        self.assertEqual(self.s.post("/api/tarea", datos).codigo, 200)
        r = self.s.post("/api/tarea", datos)
        self.assertEqual((r.codigo, r.json()), (400, {"error": "la nota ha cambiado; recarga el panel"}))

    def test_campos_mal_formados(self):
        base = {"archivo": "Knowledge-vault/personal/tareas.md", "linea": 2, "texto": "x"}
        casos = (({}, "falta el campo archivo"), ({"archivo": base["archivo"]}, "falta el campo linea"),
                 ({"archivo": base["archivo"], "linea": 2}, "falta el campo texto"),
                 (dict(base, archivo=5), "archivo debe ser un texto"), (dict(base, texto=None), "texto debe ser un texto"),
                 (dict(base, linea="dos"), "linea debe ser un número entero"),
                 (dict(base, linea=True), "linea debe ser un número entero"),
                 (dict(base, linea=None), "linea debe ser un número entero"))
        for cuerpo, mensaje in casos:
            with self.subTest(cuerpo=cuerpo):
                r = self.s.post("/api/tarea", cuerpo)
                self.assertEqual((r.codigo, r.json()), (400, {"error": mensaje}))

    def test_rutas_no_permitidas(self):
        for archivo in ("../fuera.md", "Knowledge-vault/../../fuera.md", "Knowledge-vault/personal/tareas.txt",
                        "Knowledge-vault/personal/no-existe.md", "C:\\Windows\\win.ini", "/etc/passwd"):
            with self.subTest(archivo=archivo):
                r = self.s.post("/api/tarea", {"archivo": archivo, "linea": 0, "texto": "x"})
                self.assertEqual(r.codigo, 400)

    def test_una_peticion_rechazada_no_toca_el_disco(self):
        t = self.vencida()
        antes = instantanea(self.ctx.raiz, self.ctx.datos)
        for cuerpo in ({"archivo": t["archivo"], "linea": t["linea"] + 1, "texto": t["texto"]},
                       {"archivo": t["archivo"], "linea": t["linea"], "texto": t["texto"] + " "},
                       {"archivo": t["archivo"], "linea": 999, "texto": t["texto"]}):
            self.assertEqual(self.s.post("/api/tarea", cuerpo).codigo, 400)
        self.assertEqual(instantanea(self.ctx.raiz, self.ctx.datos), antes)


class TestApiDecidir(Base):
    def registro(self):
        return [r for r in registro.leer(self.ctx) if r.get("accion") == "decision"]

    def test_aprobar_una_revision_solo_se_registra(self):
        antes = len(self.registro())
        r = self.s.post("/api/decidir", {"id": REVISAR, "ok": True})
        j = r.json()
        self.assertEqual((r.codigo, j["ok"], j["resultado"]), (200, True, "registrado"))
        self.assertNotIn(REVISAR, [d["id"] for d in j["estado"]["decidir"]])
        self.assertEqual(len(j["estado"]["decidir"]), 5)
        self.assertEqual([d["id"] for d in j["madre"]["decidir"]], [d["id"] for d in j["estado"]["decidir"]])
        nuevo = self.registro()[antes:]
        self.assertEqual([(x["id"], x["aprobado"], x["resultado"]) for x in nuevo], [(REVISAR, True, "registrado")])

    def test_leer_y_resumir_propuesta_con_ollama_local(self):
        r = self.s.get("/api/decidir/item?id=" + REVISAR)
        j = r.json()
        self.assertEqual((r.codigo, j["id"], j["texto"].splitlines()[0]), (200, REVISAR, "# Criterio de aceptación del informe semanal"))
        self.assertEqual(len(j["revision"]), 64)
        with mock.patch("mother_hq.decidir.ia.preguntar_ollama", return_value="Resumen actualizado") as ollama:
            r = self.s.post("/api/decidir/resumen", {"id": REVISAR, "texto": j["texto"] + "\nAñadido.\n",
                                                      "revision": j["revision"]})
        self.assertEqual((r.codigo, r.json()["resumen"]), (200, "Resumen actualizado"))
        self.assertIn("Añadido.", ollama.call_args.args[1][1]["content"])

    def test_lectura_decidir_rechaza_rutas_no_permitidas(self):
        for id_ in ("../x.md", "Knowledge-vault/wiki/conceptos/deuda-tecnica.md", "Hodie-vault/revisar/no-existe.md"):
            with self.subTest(id=id_):
                r = self.s.get("/api/decidir/item?id=" + id_)
                self.assertEqual(r.codigo, 400)

    def test_aprobar_edicion_rechaza_conflicto_y_no_registra(self):
        antes = self.registro()
        original = self.s.get("/api/decidir/item?id=" + REVISAR).json()
        escribir(self.ctx.raiz, REVISAR, "# Cambio externo\n")
        r = self.s.post("/api/decidir", {"id": REVISAR, "ok": True, "texto": "# Borrador\n",
                                         "revision": original["revision"]})
        self.assertEqual(r.codigo, 409)
        self.assertEqual(self.registro(), antes)

    def test_aprobar_una_propuesta_la_copia_a_raw_inbox(self):
        destino = self.ctx.raiz / "Knowledge-vault" / "raw" / "inbox" / "patron-de-reintentos.md"
        self.assertFalse(destino.exists())
        j = self.s.post("/api/decidir", {"id": PARA_CONOCIMIENTO, "ok": True}).json()
        self.assertEqual(j["resultado"], "copiado a Knowledge-vault/raw/inbox/patron-de-reintentos.md")
        self.assertTrue(destino.is_file())
        self.assertTrue((self.ctx.raiz / PARA_CONOCIMIENTO).is_file())

    def test_rechazar_una_propuesta_no_copia_nada(self):
        antes = instantanea(self.ctx.raiz / "Knowledge-vault")
        j = self.s.post("/api/decidir", {"id": PARA_CONOCIMIENTO, "ok": False}).json()
        self.assertEqual(j["resultado"], "registrado")
        self.assertEqual(instantanea(self.ctx.raiz / "Knowledge-vault"), antes)
        self.assertFalse(self.registro()[-1]["aprobado"])

    def test_ok_debe_ser_verdadero_o_falso(self):
        antes = instantanea(self.ctx.raiz, self.ctx.datos)
        for cuerpo, mensaje in (({"id": PARA_CONOCIMIENTO}, "falta el campo ok"),
                                ({"id": PARA_CONOCIMIENTO, "ok": "false"}, "ok debe ser verdadero o falso"),
                                ({"id": PARA_CONOCIMIENTO, "ok": "true"}, "ok debe ser verdadero o falso"),
                                ({"id": PARA_CONOCIMIENTO, "ok": 1}, "ok debe ser verdadero o falso"),
                                ({"id": PARA_CONOCIMIENTO, "ok": 0}, "ok debe ser verdadero o falso"),
                                ({"id": PARA_CONOCIMIENTO, "ok": None}, "ok debe ser verdadero o falso"),
                                ({"ok": True}, "falta el campo id"), ({"id": 5, "ok": True}, "id debe ser un texto")):
            with self.subTest(cuerpo=cuerpo):
                r = self.s.post("/api/decidir", cuerpo)
                self.assertEqual((r.codigo, r.json()), (400, {"error": mensaje}))
        self.assertEqual(instantanea(self.ctx.raiz, self.ctx.datos), antes)

    def test_elementos_no_validos(self):
        for id_ in ("", "../x.md", "Hodie-vault/otra/x.md", "Hodie-vault/revisar/no-existe.md", "Otra-vault/revisar/x.md",
                    "Hodie-vault/revisar/sub/x.md", "Knowledge-vault/wiki/conceptos/deuda-tecnica.md"):
            with self.subTest(id=id_):
                r = self.s.post("/api/decidir", {"id": id_, "ok": True})
                self.assertEqual(r.codigo, 400)


class TestApiNotas(Base):
    def abrir(self, archivo=NOTA):
        return self.s.get("/api/nota?archivo=" + archivo).json()

    def test_guardar_una_nota(self):
        n = self.abrir()
        r = self.s.post("/api/nota/guardar", {"archivo": NOTA, "texto": n["texto"] + "\nUna línea nueva.\n", "mtime": n["mtime"]})
        j = r.json()
        self.assertEqual((r.codigo, j["ok"]), (200, True))
        p = self.ctx.raiz / NOTA
        self.assertEqual(j["mtime"], str(p.stat().st_mtime_ns))
        self.assertIn("Una línea nueva.", p.read_text(encoding="utf-8"))
        self.assertEqual([x for x in registro.leer(self.ctx) if x.get("accion") == "nota_editada"][-1]["archivo"], NOTA)

    def test_guardar_con_una_version_vieja_falla_sin_perder_nada(self):
        n = self.abrir()
        self.s.post("/api/nota/guardar", {"archivo": NOTA, "texto": "primero\n", "mtime": n["mtime"]})
        antes = (self.ctx.raiz / NOTA).read_bytes()
        r = self.s.post("/api/nota/guardar", {"archivo": NOTA, "texto": "segundo\n", "mtime": n["mtime"]})
        self.assertEqual(r.codigo, 400)
        self.assertIn("ha cambiado en el disco", r.json()["error"])
        self.assertEqual((self.ctx.raiz / NOTA).read_bytes(), antes)

    def test_las_capturas_no_se_editan(self):
        n = self.abrir(RAW)
        antes = instantanea(self.ctx.raiz)
        r = self.s.post("/api/nota/guardar", {"archivo": RAW, "texto": "x", "mtime": n["mtime"]})
        self.assertEqual((r.codigo, r.json()["error"]), (400, "solo se pueden guardar notas de wiki/ (raw/ no se edita)"))
        self.assertEqual(instantanea(self.ctx.raiz), antes)

    def test_campos_mal_formados(self):
        n = self.abrir()
        for cuerpo, mensaje in (({"texto": "x", "mtime": n["mtime"]}, "falta el campo archivo"),
                                ({"archivo": NOTA, "mtime": n["mtime"]}, "falta el campo texto"),
                                ({"archivo": NOTA, "texto": "x"}, "falta el campo mtime"),
                                ({"archivo": NOTA, "texto": 5, "mtime": n["mtime"]}, "texto no válido"),
                                ({"archivo": NOTA, "texto": None, "mtime": n["mtime"]}, "texto no válido"),
                                ({"archivo": 5, "texto": "x", "mtime": n["mtime"]}, "archivo debe ser un texto")):
            with self.subTest(cuerpo=cuerpo):
                r = self.s.post("/api/nota/guardar", cuerpo)
                self.assertEqual((r.codigo, r.json()["error"]), (400, mensaje))

    def test_no_se_guarda_mientras_se_compila(self):
        n = self.abrir()
        self.ctx.trabajo["estado"] = "corriendo"
        r = self.s.post("/api/nota/guardar", {"archivo": NOTA, "texto": "x", "mtime": n["mtime"]})
        self.assertEqual((r.codigo, r.json()["error"]), (400, "Hay una compilación en marcha: espera a que termine para guardar."))

    def test_descartar_y_recuperar_una_captura(self):
        pendientes = lambda e: len(e["conocimiento"]["pendientes"])
        self.assertEqual(pendientes(self.estado()), 6)
        j = self.s.post("/api/raw/descartar", {"archivo": RAW}).json()
        self.assertEqual((j["ok"], pendientes(j["estado"])), (True, 5))
        j = self.s.post("/api/raw/descartar", {"archivo": RAW, "deshacer": True}).json()
        self.assertEqual(pendientes(j["estado"]), 6)

    def test_descartar_con_datos_no_validos(self):
        antes = instantanea(self.ctx.raiz, self.ctx.datos)
        for cuerpo, mensaje in (({}, "falta el campo archivo"), ({"archivo": RAW, "deshacer": "si"}, "deshacer debe ser verdadero o falso"),
                                ({"archivo": RAW, "deshacer": 1}, "deshacer debe ser verdadero o falso"),
                                ({"archivo": NOTA}, "solo se aceptan ficheros .md de raw/ de la bóveda de conocimiento"),
                                ({"archivo": "../x.md"}, None)):
            with self.subTest(cuerpo=cuerpo):
                r = self.s.post("/api/raw/descartar", cuerpo)
                self.assertEqual(r.codigo, 400)
                if mensaje:
                    self.assertEqual(r.json()["error"], mensaje)
        self.assertEqual(instantanea(self.ctx.raiz, self.ctx.datos), antes)


class TestApiPropia(Base):
    """Lo que Madre CG guarda por su cuenta (foco, hábitos, tareas propias y apuntes): datos/estado.json."""

    def setUp(self):
        super().setUp()
        self.reloj = Reloj(self.ctx)
        self.archivo = self.ctx.datos / "estado.json"

    def madre(self):
        return self.s.get("/api/madre").json()

    def foco(self, **cuerpo):
        return self.s.post("/api/foco", cuerpo)

    def test_las_respuestas_traen_lo_hecho_y_la_pantalla_al_dia(self):
        r = self.s.post("/api/apunte", {"texto": "Algo"})
        j = r.json()
        self.assertEqual((r.codigo, j["ok"], sorted(j)), (200, True, ["apunte", "madre", "ok"]))
        self.assertEqual(sorted(j["madre"]), sorted(self.madre()))

    def test_iniciar_y_terminar_una_sesion_de_foco(self):
        r = self.foco(accion="iniciar", texto="  Escribir   la guía ", area="estudio", minutos=30)
        j = r.json()
        self.assertEqual((r.codigo, j["ok"]), (200, True))
        self.assertEqual((j["sesion"]["t"], j["sesion"]["ar"], j["sesion"]["min"]), ("Escribir la guía", "estudio", 30))
        activo = j["madre"]["foco"]["activo"]
        self.assertEqual((activo["t"], activo["restante"]), ("Escribir la guía", 1800))
        self.reloj.avanzar(minutes=10)
        self.assertEqual(self.madre()["foco"]["activo"]["restante"], 1200)
        j = self.foco(accion="terminar").json()
        f = j["madre"]["foco"]
        self.assertEqual((f["activo"], f["min_hoy"], f["sesiones_hoy"]), (None, 35, 2))
        self.assertEqual(f["hist_hoy"][-1], {"t": "Escribir la guía", "ar": "estudio", "min": 10, "h": "10:10"})
        self.assertEqual((j["sesion"]["t"], j["sesion"]["min"], j["sesion"]["h"]), ("Escribir la guía", 10, "10:10"))
        self.assertEqual(j["madre"]["puntuacion"]["foco"], 12)

    def test_terminar_antes_de_medio_minuto_no_apunta_nada(self):
        self.foco(accion="iniciar", texto="Probar", minutos=25)
        self.reloj.avanzar(seconds=20)
        j = self.foco(accion="terminar").json()
        f = j["madre"]["foco"]
        self.assertEqual((j["sesion"], f["activo"], f["sesiones_hoy"], f["min_hoy"]), (None, None, 1, 25))

    def test_la_pantalla_ve_de_donde_viene_la_sesion_pero_no_el_chat(self):
        datos.foco_iniciar(self.ctx, "Desde el móvil", minutos=25, origen="telegram", chat=4242)
        activo = self.madre()["foco"]["activo"]
        self.assertEqual((activo["t"], activo["origen"], activo["restante"]), ("Desde el móvil", "telegram", 1500))
        self.assertNotIn("chat", activo)
        self.assertNotIn("4242", self.s.get("/api/madre").cuerpo.decode("utf-8"))

    def test_una_sesion_que_se_acaba_sola_pasa_al_historial(self):
        self.foco(accion="iniciar", texto="Leer", minutos=20)
        self.reloj.avanzar(minutes=25)
        f = self.madre()["foco"]
        self.assertEqual((f["activo"], f["sesiones_hoy"], f["min_hoy"]), (None, 2, 45))
        self.assertEqual(f["hist_hoy"][-1], {"t": "Leer", "ar": "trabajo", "min": 20, "h": "10:20"})

    def test_descartar_no_apunta_nada(self):
        self.foco(accion="iniciar", texto="Probar", minutos=25)
        self.reloj.avanzar(minutes=5)
        j = self.foco(accion="descartar").json()
        f = j["madre"]["foco"]
        self.assertEqual((j["sesion"], f["activo"], f["sesiones_hoy"], f["min_hoy"]), (None, None, 1, 25))

    def test_terminar_sin_nada_en_marcha_no_hace_nada(self):
        antes = instantanea(self.ctx.datos)
        for accion in ("terminar", "descartar"):
            j = self.foco(accion=accion).json()
            self.assertEqual((j["ok"], j["sesion"]), (True, None))
        self.assertEqual(instantanea(self.ctx.datos), antes)

    def test_no_se_empiezan_dos_sesiones_a_la_vez(self):
        self.foco(accion="iniciar", texto="Primera")
        r = self.foco(accion="iniciar", texto="Segunda")
        self.assertEqual((r.codigo, r.json()),
                         (400, {"error": "Ya hay una sesión de foco en marcha. Para la actual antes de empezar otra."}))
        self.assertEqual(self.madre()["foco"]["activo"]["t"], "Primera")

    def test_sin_mas_datos_la_sesion_es_libre_de_25_minutos(self):
        s = self.foco(accion="iniciar").json()["sesion"]
        self.assertEqual((s["t"], s["min"], s["ar"], s["origen"]), ("Sesión libre", 25, "trabajo", "panel"))

    def test_foco_con_datos_no_validos(self):
        antes = instantanea(self.ctx.datos)
        minutos = "Los minutos tienen que ser un entero entre 1 y 240."
        casos = (({}, "falta el campo accion"), ({"accion": 5}, "accion debe ser un texto"),
                 ({"accion": "pausar"}, "accion debe ser iniciar, terminar o descartar"),
                 ({"accion": "iniciar", "area": "ocio"}, "Área no válida."), ({"accion": "iniciar", "area": 5}, "Área no válida."),
                 ({"accion": "iniciar", "minutos": 0}, minutos), ({"accion": "iniciar", "minutos": 241}, minutos),
                 ({"accion": "iniciar", "minutos": "25"}, minutos), ({"accion": "iniciar", "minutos": True}, minutos),
                 ({"accion": "iniciar", "minutos": 2.5}, minutos))
        for cuerpo, mensaje in casos:
            with self.subTest(cuerpo=cuerpo):
                r = self.s.post("/api/foco", cuerpo)
                self.assertEqual((r.codigo, r.json()), (400, {"error": mensaje}))
        self.assertEqual(instantanea(self.ctx.datos), antes)

    def test_marcar_y_desmarcar_un_habito(self):
        j = self.s.post("/api/habito", {"id": 1, "hecho": True}).json()
        self.assertTrue(j["habito"]["hoy"])
        h = next(x for x in j["madre"]["habitos"] if x["id"] == 1)
        self.assertEqual((h["hoy"], h["racha"], h["mes"]), (True, 3, 17))
        self.assertEqual(j["madre"]["puntuacion"], {"total": 34, "tareas": 8, "foco": 8, "hab": 8, "ent": 10})
        j = self.s.post("/api/habito", {"id": 1, "hecho": False}).json()
        h = next(x for x in j["madre"]["habitos"] if x["id"] == 1)
        self.assertEqual((h["hoy"], h["racha"], h["mes"]), (False, 2, 16))
        self.assertEqual(j["madre"]["puntuacion"]["total"], 20)

    def test_el_identificador_del_habito_puede_ser_un_texto_y_repetirlo_no_escribe(self):
        self.s.post("/api/habito", {"id": 1, "hecho": True})
        antes = instantanea(self.ctx.datos)
        self.assertEqual(self.s.post("/api/habito", {"id": "1", "hecho": True}).codigo, 200)
        self.assertEqual(instantanea(self.ctx.datos), antes)

    def test_habito_con_datos_no_validos(self):
        antes = instantanea(self.ctx.datos)
        casos = (({}, "falta el campo id"), ({"id": 1}, "falta el campo hecho"),
                 ({"id": 1, "hecho": "true"}, "hecho debe ser verdadero o falso"),
                 ({"id": 1, "hecho": 1}, "hecho debe ser verdadero o falso"),
                 ({"id": 99, "hecho": True}, "Ese hábito no existe."), ({"id": None, "hecho": True}, "Ese hábito no existe."),
                 ({"id": True, "hecho": True}, "Ese hábito no existe."), ({"id": [1], "hecho": True}, "Ese hábito no existe."))
        for cuerpo, mensaje in casos:
            with self.subTest(cuerpo=cuerpo):
                r = self.s.post("/api/habito", cuerpo)
                self.assertEqual((r.codigo, r.json()), (400, {"error": mensaje}))
        self.assertEqual(instantanea(self.ctx.datos), antes)

    def test_crear_una_tarea_propia_y_marcarla(self):
        r = self.s.post("/api/tarea/nueva", {"texto": " Llamar  a la gestoría ", "area": "finanzas", "minutos": 15,
                                             "due": "2026-11-04"})
        j = r.json()
        t = j["tarea"]
        self.assertEqual((r.codigo, j["ok"]), (200, True))
        self.assertEqual((t["x"], t["ar"], t["min"], t["due"], t["hecha"]), ("Llamar a la gestoría", "finanzas", 15, "2026-11-04", False))
        fila = next(x for x in j["madre"]["tareas"] if x["id"] == t["id"])
        self.assertEqual((fila["col"], fila["d"], fila["ar"], fila["min"], fila["propia"], fila["hecha"]),
                         ("h", "hoy", "finanzas", 15, True, False))
        j = self.s.post("/api/tarea/propia", {"id": t["id"], "hecha": True}).json()
        self.assertTrue(j["tarea"]["hecha"])
        self.assertIn(t["id"], j["madre"]["hechas_hoy"])
        self.assertEqual(j["madre"]["puntuacion"]["tareas"], 16)
        j = self.s.post("/api/tarea/propia", {"id": t["id"], "hecha": False}).json()
        self.assertNotIn(t["id"], j["madre"]["hechas_hoy"])
        self.assertEqual(j["madre"]["puntuacion"]["tareas"], 8)

    def test_una_tarea_sin_mas_datos_es_personal_de_25_minutos_y_sin_fecha(self):
        t = self.s.post("/api/tarea/nueva", {"texto": "Algo"}).json()["tarea"]
        self.assertEqual((t["ar"], t["min"], t["due"], t["voz"], t["p"]), ("personal", 25, "", False, "Madre CG"))
        j = self.s.post("/api/tarea/nueva", {"texto": "Dictada", "voz": True}).json()
        self.assertTrue(j["tarea"]["voz"])
        self.assertTrue(next(x for x in j["madre"]["tareas"] if x["id"] == j["tarea"]["id"])["voz"])

    def test_tarea_nueva_con_datos_no_validos(self):
        antes = instantanea(self.ctx.datos)
        casos = (({}, "Escribe la tarea."), ({"texto": "   "}, "Escribe la tarea."), ({"texto": 5}, "Escribe la tarea."),
                 ({"texto": "x" * 201}, "Máximo 200 caracteres."), ({"texto": "x", "area": "ocio"}, "Área no válida."),
                 ({"texto": "x", "minutos": 0}, "Los minutos tienen que ser un entero entre 1 y 480."),
                 ({"texto": "x", "due": "mañana"}, "La fecha tiene que ser aaaa-mm-dd."),
                 ({"texto": "x", "due": "2026-02-30"}, "La fecha tiene que ser aaaa-mm-dd."),
                 ({"texto": "x", "voz": "si"}, "«voz» tiene que ser verdadero o falso."))
        for cuerpo, mensaje in casos:
            with self.subTest(cuerpo=cuerpo):
                r = self.s.post("/api/tarea/nueva", cuerpo)
                self.assertEqual((r.codigo, r.json()), (400, {"error": mensaje}))
        self.assertEqual(instantanea(self.ctx.datos), antes)

    def test_marcar_una_tarea_propia_con_datos_no_validos(self):
        antes = instantanea(self.ctx.datos)
        casos = (({}, "falta el campo id"), ({"id": "u-demo-01"}, "falta el campo hecha"),
                 ({"id": "u-demo-01", "hecha": "true"}, "hecha debe ser verdadero o falso"),
                 ({"id": "no-existe", "hecha": True}, "Esa tarea no existe."), ({"id": 5, "hecha": True}, "Esa tarea no existe."),
                 ({"id": "Knowledge-vault/personal/tareas.md:5", "hecha": True}, "Esa tarea no existe."))
        for cuerpo, mensaje in casos:
            with self.subTest(cuerpo=cuerpo):
                r = self.s.post("/api/tarea/propia", cuerpo)
                self.assertEqual((r.codigo, r.json()), (400, {"error": mensaje}))
        self.assertEqual(instantanea(self.ctx.datos), antes)

    def test_apuntar_y_borrar(self):
        self.reloj.avanzar(hours=1)
        j = self.s.post("/api/apunte", {"texto": " Idea   para el mapa ", "area": "estudio"}).json()
        n = j["apunte"]
        self.assertEqual((n["t"], n["ar"], n["c"]), ("Idea para el mapa", "estudio", "2026-11-04T11:00"))
        self.assertEqual(([x["id"] for x in j["madre"]["notas"]][0], len(j["madre"]["notas"])), (n["id"], 7))
        j = self.s.post("/api/apunte/borrar", {"id": n["id"]}).json()
        self.assertEqual((j["borrado"], len(j["madre"]["notas"])), (True, 6))
        j = self.s.post("/api/apunte/borrar", {"id": n["id"]}).json()
        self.assertEqual((j["ok"], j["borrado"]), (True, False))

    def test_apuntes_con_datos_no_validos(self):
        antes = instantanea(self.ctx.datos)
        casos = (("/api/apunte", {}, "Escribe la nota."), ("/api/apunte", {"texto": " "}, "Escribe la nota."),
                 ("/api/apunte", {"texto": "x" * 501}, "Máximo 500 caracteres."),
                 ("/api/apunte", {"texto": "x", "area": "ocio"}, "Área no válida."),
                 ("/api/apunte/borrar", {}, "falta el campo id"),
                 ("/api/apunte/borrar", {"id": 5}, "Falta el identificador del apunte."),
                 ("/api/apunte/borrar", {"id": ""}, "Falta el identificador del apunte."))
        for ruta, cuerpo, mensaje in casos:
            with self.subTest(ruta=ruta, cuerpo=cuerpo):
                r = self.s.post(ruta, cuerpo)
                self.assertEqual((r.codigo, r.json()), (400, {"error": mensaje}))
        self.assertEqual(instantanea(self.ctx.datos), antes)

    def test_solo_se_escribe_en_la_carpeta_de_datos(self):
        antes = instantanea(self.ctx.raiz, self.ctx.aqui)
        self.foco(accion="iniciar", texto="x")
        self.foco(accion="terminar")
        self.s.post("/api/habito", {"id": 2, "hecho": True})
        self.s.post("/api/tarea/nueva", {"texto": "x"})
        self.s.post("/api/apunte", {"texto": "Anotado"})
        self.assertEqual(instantanea(self.ctx.raiz, self.ctx.aqui), antes)
        d = json.loads(self.archivo.read_text(encoding="utf-8"))
        self.assertEqual(d["version"], 1)
        self.assertIn("Anotado", [n["t"] for n in d["notas"]])

    def test_peticiones_a_la_vez_no_se_pisan(self):
        textos = ["Apunte %02d" % i for i in range(12)]
        hilos = [threading.Thread(target=self.s.post, args=("/api/apunte", {"texto": t})) for t in textos]
        for h in hilos:
            h.start()
        for h in hilos:
            h.join(30)
        notas = self.madre()["notas"]
        self.assertEqual(sorted(n["t"] for n in notas if n["t"].startswith("Apunte ")), textos)
        self.assertEqual(len({n["id"] for n in notas}), 6 + 12)

    def test_los_datos_propios_no_cambian_lo_que_se_lee_de_las_bovedas(self):
        antes = self.estado()
        self.s.post("/api/apunte", {"texto": "x"})
        self.s.post("/api/tarea/nueva", {"texto": "y"})
        self.s.post("/api/habito", {"id": 3, "hecho": True})
        despues = self.estado()
        antes.pop("generado"), despues.pop("generado")
        self.assertEqual(despues, antes)


class TestApiMotores(Base):
    def ollama(self, rutas=None, **conf):
        api = ApiFalsa(self, rutas if rutas is not None else {"/api/chat": {"message": {"role": "assistant", "content": "Hola, soy el modelo"}}})
        self.ctx.conf["ollama"].update(activo=True, url=api.url, modelo="modelo-base", **conf)
        return api

    def test_ollama_y_claude_apagados(self):
        for ruta, cuerpo in (("/api/ollama", {"messages": [{"role": "user", "content": "hola"}]}), ("/api/claude", {"prompt": "hola"})):
            with self.subTest(ruta=ruta):
                r = self.s.post(ruta, cuerpo)
                self.assertEqual(r.codigo, 503)
                self.assertIn("desactivado", r.json()["error"])

    def test_ollama_responde(self):
        api = self.ollama()
        r = self.s.post("/api/ollama", {"messages": [{"role": "user", "content": "hola"}]})
        self.assertEqual((r.codigo, r.json()), (200, {"text": "Hola, soy el modelo"}))
        self.assertEqual(api.a("/api/chat")[0]["cuerpo"], {"model": "modelo-base", "stream": False,
                                                          "messages": [{"role": "user", "content": "hola"}]})

    def test_ollama_con_otro_modelo(self):
        api = self.ollama()
        self.s.post("/api/ollama", {"messages": [{"role": "user", "content": "hola"}], "model": "otro"})
        self.assertEqual(api.a("/api/chat")[0]["cuerpo"]["model"], "otro")

    def test_ollama_con_datos_no_validos(self):
        api = self.ollama()
        validos = [{"role": "user", "content": "hola"}]
        casos = (({}, "falta el campo messages"), ({"messages": []}, "messages debe ser una lista"),
                 ({"messages": "hola"}, "messages debe ser una lista"), ({"messages": [1]}, "messages debe ser una lista"),
                 ({"messages": {"role": "user"}}, "messages debe ser una lista"),
                 ({"messages": validos, "model": 5}, "model debe ser un texto"),
                 ({"messages": validos, "model": ["a"]}, "model debe ser un texto"))
        for cuerpo, mensaje in casos:
            with self.subTest(cuerpo=cuerpo):
                r = self.s.post("/api/ollama", cuerpo)
                self.assertEqual(r.codigo, 400)
                self.assertIn(mensaje, r.json()["error"])
        self.assertEqual(api.peticiones, [])

    def test_ollama_contesta_con_un_error(self):
        self.ollama({"/api/chat": (404, {"error": "model not found"})})
        r = self.s.post("/api/ollama", {"messages": [{"role": "user", "content": "hola"}]})
        self.assertEqual((r.codigo, r.json()["error"]), (502, "Ollama respondió 404 Not Found"))

    def test_ollama_contesta_algo_que_no_se_entiende(self):
        for salida in ({"x": 1}, {"message": None}, {"message": {"content": 5}}, [1, 2]):
            with self.subTest(salida=salida):
                self.ollama({"/api/chat": salida})
                r = self.s.post("/api/ollama", {"messages": [{"role": "user", "content": "hola"}]})
                self.assertEqual((r.codigo, r.json()["error"]), (502, "Ollama devolvió una respuesta que no entiendo."))

    def test_ollama_apagado_o_inalcanzable(self):
        api = self.ollama()
        api.cerrar()
        r = self.s.post("/api/ollama", {"messages": [{"role": "user", "content": "hola"}]})
        self.assertEqual(r.codigo, 502)
        self.assertIn("No consigo hablar con Ollama", r.json()["error"])

    def test_claude_con_un_programa_falso(self):
        comando = programa_falso(self, "import sys\nprint('te leo: ' + sys.stdin.read())\n")
        self.ctx.conf["claude"].update(activo=True, comando=comando, carpeta="", segundos=30)
        r = self.s.post("/api/claude", {"prompt": "hola"})
        self.assertEqual((r.codigo, r.json()), (200, {"text": "te leo: hola"}))

    def test_claude_con_datos_no_validos(self):
        comando = programa_falso(self, "print('no debería ejecutarse')\n")
        self.ctx.conf["claude"].update(activo=True, comando=comando, carpeta="", segundos=30)
        for cuerpo, mensaje in (({}, "falta el campo prompt"), ({"prompt": ""}, "falta el texto de la pregunta"),
                                ({"prompt": "  "}, "falta el texto de la pregunta"), ({"prompt": 5}, "falta el texto de la pregunta")):
            with self.subTest(cuerpo=cuerpo):
                r = self.s.post("/api/claude", cuerpo)
                self.assertEqual((r.codigo, r.json()["error"]), (400, mensaje))

    def test_claude_que_tarda_demasiado(self):
        comando = programa_falso(self, "import time\ntime.sleep(30)\n")
        self.ctx.conf["claude"].update(activo=True, comando=comando, carpeta="", segundos=1)
        r = self.s.post("/api/claude", {"prompt": "hola"})
        self.assertEqual((r.codigo, r.json()["error"]), (504, "el motor tardó demasiado en responder"))

    def test_claude_que_falla(self):
        comando = programa_falso(self, "import sys\nsys.stderr.buffer.write('se rompió todo'.encode('utf-8'))\nsys.exit(3)\n")
        self.ctx.conf["claude"].update(activo=True, comando=comando, carpeta="", segundos=30)
        r = self.s.post("/api/claude", {"prompt": "hola"})
        self.assertEqual((r.codigo, r.json()["error"]), (502, "se rompió todo"))

    def test_musica_fuera_del_mac(self):
        self.ctx.demo = False
        subproceso = mock.Mock()
        with mock.patch.object(musica, "sys", mock.Mock(platform="linux")), mock.patch.object(musica, "subprocess", subproceso):
            r = self.s.post("/api/music", {"cmd": "play"})
        self.assertEqual((r.codigo, r.json()["error"]), (501, "La música solo funciona en el Mac, con la app Música."))
        subproceso.run.assert_not_called()

    def test_musica_en_el_mac(self):
        self.ctx.demo = False
        subproceso = mock.Mock()
        subproceso.run.return_value = mock.Mock(returncode=0, stdout="Una pista\n", stderr="")
        with mock.patch.object(musica, "sys", mock.Mock(platform="darwin")), mock.patch.object(musica, "subprocess", subproceso):
            r = self.s.post("/api/music", {"cmd": "next", "lista": 'a"b'})
        self.assertEqual((r.codigo, r.json()), (200, {"pista": "Una pista"}))
        self.assertEqual(subproceso.run.call_args[0][0], ["osascript", "-e", musica.SCRIPT, "next", 'a"b'])

    def test_musica_en_la_demo_no_se_ejecuta_ni_en_el_mac(self):
        self.assertTrue(self.ctx.demo)
        subproceso = mock.Mock()
        with mock.patch.object(musica, "sys", mock.Mock(platform="darwin")), mock.patch.object(musica, "subprocess", subproceso):
            r = self.s.post("/api/music", {"cmd": "play"})
        self.assertEqual((r.codigo, r.json()["error"]), (501, "La música no se controla desde el modo demo."))
        subproceso.run.assert_not_called()

    def test_musica_con_ordenes_no_validas(self):
        for cuerpo in ({}, {"cmd": "saltar"}, {"cmd": None}, {"cmd": 5}, {"cmd": ["play"]}):
            with self.subTest(cuerpo=cuerpo):
                r = self.s.post("/api/music", cuerpo)
                self.assertEqual((r.codigo, r.json()["error"]), (400, "orden de música no válida: usa play, pause, next o prev"))

    def test_compilar_sin_claude(self):
        r = self.s.post("/api/compilar", {"archivos": [RAW]})
        self.assertEqual(r.codigo, 400)
        self.assertIn("desactivado", r.json()["error"])

    def test_compilar_con_archivos_mal_formados(self):
        for archivos in ("x", [1], {"a": 1}, [RAW, 2], 5):
            with self.subTest(archivos=archivos):
                r = self.s.post("/api/compilar", {"archivos": archivos})
                self.assertEqual((r.codigo, r.json()["error"]), (400, "archivos debe ser una lista de rutas"))

    def test_cancelar_sin_nada_en_marcha(self):
        r = self.s.post("/api/compilar/cancelar")
        self.assertEqual((r.codigo, r.json()["error"]), (400, "No hay ninguna compilación en marcha."))


class TestApagar(Base):
    def test_apagar_cierra_el_servidor(self):
        r = self.s.post("/api/apagar")
        self.assertEqual((r.codigo, r.json()), (200, {"ok": True}))
        self.assertTrue(esperar(lambda: not self.s.hilo.is_alive(), 5))


class TestCodigos(unittest.TestCase):
    def test_cada_error_tiene_su_codigo(self):
        casos = ((ErrorHTTP(418, "tetera"), (418, "tetera")), (musica.NoDisponible("sin Mac"), (501, "sin Mac")),
                 (ia.MotorApagado("apagado"), (503, "apagado")), (ValueError("mal"), (400, "mal")),
                 (subprocess.TimeoutExpired("x", 5), (504, "el motor tardó demasiado en responder")),
                 (OSError("disco"), (502, "disco")), (RuntimeError("motor"), (502, "motor")),
                 (ConnectionRefusedError("cerrado"), (502, "cerrado")), (KeyError("x"), (500, "error interno: 'x'")),
                 (ZeroDivisionError("división"), (500, "error interno: división")))
        for error, esperado in casos:
            with self.subTest(error=repr(error)):
                self.assertEqual(_codigo(error), esperado)

    def test_motor_apagado_se_comprueba_antes_que_value_error(self):
        self.assertTrue(issubclass(ia.MotorApagado, ValueError))
        self.assertEqual(_codigo(ia.MotorApagado("x"))[0], 503)


class TestErroresInternos(Base):
    def test_un_fallo_inesperado_no_filtra_una_traza(self):
        with mock.patch.object(servidor, "estado_cache", side_effect=KeyError("secreto")):
            r = self.s.get("/api/estado")
        self.assertEqual((r.codigo, r.json()), (500, {"error": "error interno: 'secreto'"}))
        self.assertNotIn("Traceback", r.cuerpo.decode("utf-8"))

    def test_los_mensajes_se_recortan(self):
        with mock.patch.object(servidor, "estado_cache", side_effect=RuntimeError("x" * 1000)):
            r = self.s.get("/api/estado")
        self.assertEqual((r.codigo, len(r.json()["error"])), (502, 300))

    def test_el_servidor_sigue_vivo_despues_de_un_error(self):
        with mock.patch.object(servidor, "estado_cache", side_effect=ZeroDivisionError("x")):
            self.assertEqual(self.s.get("/api/estado").codigo, 500)
        self.assertEqual(self.s.get("/api/estado").codigo, 200)


if __name__ == "__main__":
    unittest.main()
