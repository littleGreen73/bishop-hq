import json
import unittest
from collections import Counter
from unittest import mock

from mother_hq import __version__, mcp, musica

from .ayuda import ApiFalsa, contexto_demo, contexto_vacio, instantanea

HERRAMIENTAS = {"tareas_listar", "proyectos_estado", "decidir_listar", "calendario_hoy", "correo_triado",
                "conocimiento_buscar", "ollama_preguntar", "musica_control"}


def msg(metodo, params=None, id_=1):
    m = {"jsonrpc": "2.0", "method": metodo}
    if id_ is not None:
        m["id"] = id_
    if params is not None:
        m["params"] = params
    return m


def llamar(ctx, nombre, args=None):
    """Resultado de tools/call como (isError, texto)."""
    r = mcp.responder(ctx, msg("tools/call", {"name": nombre, "arguments": args or {}}))
    res = r["result"]
    assert res["content"][0]["type"] == "text"
    return res["isError"], res["content"][0]["text"]


class TestProtocolo(unittest.TestCase):
    def setUp(self):
        self.ctx = contexto_vacio(self)

    def test_initialize_negocia_la_version(self):
        for pedida, esperada in (("2025-11-25", "2025-11-25"), ("2025-06-18", "2025-06-18"), ("2025-03-26", "2025-03-26"),
                                 ("2024-01-01", "2025-11-25"), (None, "2025-11-25"), (5, "2025-11-25")):
            with self.subTest(pedida=pedida):
                r = mcp.responder(self.ctx, msg("initialize", {"protocolVersion": pedida}))
                self.assertEqual(r["result"]["protocolVersion"], esperada)

    def test_initialize_sin_parametros(self):
        self.assertEqual(mcp.responder(self.ctx, msg("initialize"))["result"]["protocolVersion"], mcp.VERSIONES[0])

    def test_initialize_describe_el_servidor(self):
        r = mcp.responder(self.ctx, msg("initialize", {"protocolVersion": "2025-06-18"}, id_="abc"))
        self.assertEqual((r["jsonrpc"], r["id"]), ("2.0", "abc"))
        self.assertEqual(r["result"]["serverInfo"], {"name": "madre-cg", "version": __version__})
        self.assertEqual(r["result"]["capabilities"], {"tools": {}})
        self.assertTrue(r["result"]["instructions"])

    def test_ping(self):
        self.assertEqual(mcp.responder(self.ctx, msg("ping")), {"jsonrpc": "2.0", "id": 1, "result": {}})

    def test_el_id_se_devuelve_tal_cual(self):
        for id_ in (0, "x", 12345):
            with self.subTest(id=id_):
                self.assertEqual(mcp.responder(self.ctx, msg("ping", id_=id_))["id"], id_)

    def test_lista_exactamente_las_herramientas_de_consulta(self):
        tools = mcp.responder(self.ctx, msg("tools/list"))["result"]["tools"]
        self.assertEqual({t["name"] for t in tools}, HERRAMIENTAS)
        self.assertEqual(len(tools), len(HERRAMIENTAS))
        for t in tools:
            esquema = t["inputSchema"]
            with self.subTest(herramienta=t["name"]):
                self.assertTrue(t["description"])
                self.assertEqual(esquema["type"], "object")
                self.assertTrue(set(esquema["required"]) <= set(esquema["properties"]))
        json.dumps(tools)

    def test_las_notificaciones_y_las_respuestas_no_se_contestan(self):
        self.assertIsNone(mcp.responder(self.ctx, msg("notifications/initialized", id_=None)))
        self.assertIsNone(mcp.responder(self.ctx, {"jsonrpc": "2.0", "id": 3, "result": {}}))
        self.assertIsNone(mcp.responder(self.ctx, {"jsonrpc": "2.0", "id": 4, "error": {"code": -1, "message": "x"}}))

    def test_peticiones_no_validas(self):
        for m in ([], [msg("ping")], "ping", None, 5, {"method": "ping", "id": 1}, {"jsonrpc": "1.0", "method": "ping", "id": 1}):
            with self.subTest(m=m):
                r = mcp.responder(self.ctx, m)
                self.assertEqual((r["error"]["code"], r["id"]), (-32600, None))

    def test_metodo_desconocido(self):
        r = mcp.responder(self.ctx, msg("resources/list", id_=9))
        self.assertEqual((r["id"], r["error"]["code"]), (9, -32601))

    def test_parametros_que_no_son_un_objeto(self):
        for params in ([1], "x", 5):
            with self.subTest(params=params):
                self.assertEqual(mcp.responder(self.ctx, msg("tools/list", params))["error"]["code"], -32602)

    def test_herramienta_o_argumentos_no_validos(self):
        for params in ({"name": "no_existe"}, {}, {"name": None}, {"name": 5}, {"name": ["tareas_listar"]}, {"name": {"x": 1}},
                       {"name": "tareas_listar", "arguments": [1]}, {"name": "tareas_listar", "arguments": "x"}):
            with self.subTest(params=params):
                r = mcp.responder(self.ctx, msg("tools/call", params))
                self.assertEqual(r["error"]["code"], -32602)

    def test_el_mensaje_de_error_no_repite_un_nombre_enorme(self):
        r = mcp.responder(self.ctx, msg("tools/call", {"name": "x" * 5000}))
        self.assertLess(len(r["error"]["message"]), 200)

    def test_faltan_argumentos_es_un_error_de_herramienta(self):
        for nombre, falta in (("conocimiento_buscar", "consulta"), ("ollama_preguntar", "prompt"), ("musica_control", "orden")):
            with self.subTest(herramienta=nombre):
                error, texto = llamar(self.ctx, nombre)
                self.assertTrue(error)
                self.assertEqual(texto, "faltan argumentos: " + falta)


class TestHerramientasConDemo(unittest.TestCase):
    def setUp(self):
        self.ctx = contexto_demo(self)

    def datos(self, nombre, args=None):
        error, texto = llamar(self.ctx, nombre, args)
        self.assertFalse(error, texto)
        return json.loads(texto)

    def test_tareas_listar_no_incluye_las_hechas(self):
        t = self.datos("tareas_listar")
        self.assertEqual(Counter(x["col"] for x in t), Counter({"p": 9, "e": 5, "v": 3, "b": 1}))

    def test_tareas_listar_filtra_por_columna(self):
        for col, n in (("v", 3), ("p", 9), ("b", 1), ("e", 5)):
            with self.subTest(columna=col):
                t = self.datos("tareas_listar", {"columna": col})
                self.assertEqual((len(t), {x["col"] for x in t}), (n, {col}))
        self.assertEqual(self.datos("tareas_listar", {"columna": "d"}), [])

    def test_proyectos_estado(self):
        p = self.datos("proyectos_estado")
        self.assertEqual([(x["n"], x["w"]) for x in p], [("Proyecto Faro", 60), ("Software Factory", 0), ("Proyecto Ámbar", 35)])

    def test_decidir_listar(self):
        d = self.datos("decidir_listar")
        self.assertEqual((len(d), Counter(x["tipo"] for x in d)), (6, Counter({"Revisar": 4, "Wiki": 2})))

    def test_calendario_hoy(self):
        self.assertEqual(self.datos("calendario_hoy"), {
            "fecha": "2026-11-04",
            "eventos": [{"titulo": "Seguimiento semanal · Proyecto Faro", "hora": "10:00", "area": "personal"},
                        {"titulo": "Entrenamiento de fuerza", "hora": "17:30", "area": "personal"},
                        {"titulo": "Pagar el seguro del coche", "hora": "tarea", "area": "estudio"}]})

    def test_correo_triado(self):
        c = self.datos("correo_triado")
        self.assertEqual((c["ok"], c["no_leidos"], len(c["correos"])), (True, 9, 6))
        self.assertNotIn("motivo", c)

    def test_conocimiento_buscar(self):
        r = self.datos("conocimiento_buscar", {"consulta": "Ollama"})
        self.assertEqual([(x["origen"], x["titulo"]) for x in r], [("wiki", "Ollama en local"), ("raw", "Ollama: primeros pasos")])
        self.assertEqual(len(self.datos("conocimiento_buscar", {"consulta": "prompt", "limite": 1})), 1)

    def test_errores_de_las_herramientas_no_son_errores_de_protocolo(self):
        casos = (("conocimiento_buscar", {"consulta": "a"}, "al menos 2 caracteres"),
                 ("conocimiento_buscar", {"consulta": "Ollama", "limite": "muchos"}, ""),
                 ("ollama_preguntar", {"prompt": "hola"}, "desactivado"),
                 ("musica_control", {"orden": "saltar"}, "orden de música no válida"))
        for nombre, args, esperado in casos:
            with self.subTest(herramienta=nombre, args=args):
                error, texto = llamar(self.ctx, nombre, args)
                self.assertTrue(error)
                self.assertIn(esperado, texto)

    def test_consultar_no_modifica_nada(self):
        antes = instantanea(self.ctx.raiz, self.ctx.datos, self.ctx.aqui)
        for nombre, args in (("tareas_listar", {}), ("proyectos_estado", {}), ("decidir_listar", {}), ("calendario_hoy", {}),
                             ("correo_triado", {}), ("conocimiento_buscar", {"consulta": "Ollama"})):
            self.datos(nombre, args)
        self.assertEqual(instantanea(self.ctx.raiz, self.ctx.datos, self.ctx.aqui), antes)

    def test_no_hay_ninguna_herramienta_para_resolver_o_escribir(self):
        for nombre in mcp.HERRAMIENTAS:
            with self.subTest(herramienta=nombre):
                self.assertNotRegex(nombre, r"(?i)(resolver|aprobar|rechazar|escribir|guardar|crear|borrar|enviar|compilar)")


class TestOllamaPorMcp(unittest.TestCase):
    def test_pregunta_al_modelo_local(self):
        api = ApiFalsa(self, {"/api/chat": {"message": {"role": "assistant", "content": "Hola desde el modelo"}}})
        ctx = contexto_vacio(self, ollama={"activo": True, "url": api.url, "modelo": "modelo-de-prueba"})
        self.assertEqual(llamar(ctx, "ollama_preguntar", {"prompt": "¿Qué tal?"}), (False, "Hola desde el modelo"))
        self.assertEqual(api.a("/api/chat")[0]["cuerpo"], {"model": "modelo-de-prueba", "stream": False,
                                                          "messages": [{"role": "user", "content": "¿Qué tal?"}]})

    def test_si_ollama_no_responde_es_un_error_de_herramienta(self):
        api = ApiFalsa(self)
        ctx = contexto_vacio(self, ollama={"activo": True, "url": api.url, "modelo": "m"})
        error, texto = llamar(ctx, "ollama_preguntar", {"prompt": "hola"})
        self.assertTrue(error)
        self.assertTrue(texto)


class TestMusicaPorMcp(unittest.TestCase):
    def setUp(self):
        self.ctx = contexto_vacio(self)

    def test_fuera_del_mac_no_se_ejecuta_nada(self):
        subproceso = mock.Mock()
        with mock.patch.object(musica, "sys", mock.Mock(platform="linux")), mock.patch.object(musica, "subprocess", subproceso):
            error, texto = llamar(self.ctx, "musica_control", {"orden": "play"})
        self.assertTrue(error)
        self.assertIn("solo funciona en el Mac", texto)
        subproceso.run.assert_not_called()

    def test_la_lista_viaja_como_argumento_y_no_dentro_del_script(self):
        lista = 'Mi "lista"; do shell script "x"'
        subproceso = mock.Mock()
        subproceso.run.return_value = mock.Mock(returncode=0, stdout="Pista · Artista\n", stderr="")
        with mock.patch.object(musica, "sys", mock.Mock(platform="darwin")), mock.patch.object(musica, "subprocess", subproceso):
            error, texto = llamar(self.ctx, "musica_control", {"orden": "play", "lista": lista})
        self.assertEqual((error, json.loads(texto)), (False, {"pista": "Pista · Artista"}))
        self.assertEqual(subproceso.run.call_args[0][0], ["osascript", "-e", musica.SCRIPT, "play", lista])
        self.assertNotIn("shell script", musica.SCRIPT)

    def test_osascript_con_error(self):
        subproceso = mock.Mock()
        subproceso.run.return_value = mock.Mock(returncode=1, stdout="", stderr="error de AppleScript\n")
        with mock.patch.object(musica, "sys", mock.Mock(platform="darwin")), mock.patch.object(musica, "subprocess", subproceso):
            error, texto = llamar(self.ctx, "musica_control", {"orden": "pause"})
        self.assertEqual((error, texto), (True, "error de AppleScript"))

    def test_en_la_demo_no_se_ejecuta_nada_ni_en_el_mac(self):
        self.ctx.demo = True
        subproceso = mock.Mock()
        with mock.patch.object(musica, "sys", mock.Mock(platform="darwin")), mock.patch.object(musica, "subprocess", subproceso):
            error, texto = llamar(self.ctx, "musica_control", {"orden": "play"})
        self.assertEqual((error, texto), (True, "La música no se controla desde el modo demo."))
        subproceso.run.assert_not_called()


if __name__ == "__main__":
    unittest.main()
