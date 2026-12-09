"""Motores: Claude Code (claude -p), Ollama, compilar al wiki y Música. Cada módulo por separado y sin red real."""
import contextlib
import http.client
import json
import re
import socket
import subprocess
import threading
import time
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

from mother_hq import compilar, conocimiento, ia, musica, registro
from mother_hq.config import CONF_DEF
from mother_hq.ia import MotorApagado

from .ayuda import ApiFalsa, carpeta_temporal, contexto_demo, contexto_vacio, escribir, esperar, programa_falso

ECO = r'''
import os, sys
entrada = sys.stdin.buffer.read().decode("utf-8")
salida = "args=%s|cwd=%s|prompt=%s" % (" ".join(sys.argv[1:]), os.path.basename(os.getcwd()), entrada)
sys.stdout.buffer.write(salida.encode("utf-8"))
'''

# Lo que tienen en común los «claude» falsos de compilar: anotan lo que reciben y pueden esperar a que se abra una puerta.
PRELUDIO = r'''
import json, os, sys, time
from pathlib import Path

prompt = sys.stdin.buffer.read().decode("utf-8")
Path(SALIDA).write_text(json.dumps({"args": sys.argv[1:], "cwd": os.getcwd(), "prompt": prompt}), encoding="utf-8")


def esperar_la_puerta():
    for _ in range(1500):
        if os.path.exists(PUERTA):
            return
        time.sleep(0.02)

'''

COMPILA = r'''
fuentes = [l[2:].strip() for l in prompt.splitlines() if l.startswith("- raw/")]
esperar_la_puerta()
for f in fuentes:
    nota = Path("wiki") / "compilado" / (Path(f).stem + ".md")
    nota.parent.mkdir(parents=True, exist_ok=True)
    nota.write_text("---\ntipo: concepto\nfecha: 2026-11-04\nfuentes: [%s]\n---\n\n# Nota de %s\n\nResumen.\n" % (f, Path(f).stem),
                    encoding="utf-8")
print("Fuentes procesadas: %d" % len(fuentes))
'''

MENSAJES = [{"role": "user", "content": "¿Qué toca hoy?"}]


class TestClaudeCmd(unittest.TestCase):
    def setUp(self):
        self.casa = carpeta_temporal(self)
        inexistente = mock.Mock(exists=mock.Mock(return_value=False))
        falso = mock.Mock(return_value=inexistente)             # las rutas absolutas de Mac no existen
        falso.home.return_value = self.casa
        parche = mock.patch.object(ia, "Path", falso)
        parche.start()
        self.addCleanup(parche.stop)

    def cmd(self, comando="claude", en_el_path=True):
        def busca(nombre):
            if not en_el_path:
                return None
            return nombre if "/" in nombre or "\\" in nombre else "/donde/esta/" + nombre

        with mock.patch.object(ia.shutil, "which", side_effect=busca) as which:
            return ia.claude_cmd({"comando": comando}), which

    def test_el_nombre_se_busca_en_el_path(self):
        self.assertEqual(self.cmd("claude")[0], ["/donde/esta/claude"])

    def test_sin_un_comando_valido_se_usa_claude(self):
        for comando in (None, "", "   ", 7, ["claude"], "-p"):
            with self.subTest(comando=comando):
                self.assertEqual(self.cmd(comando)[0], ["/donde/esta/claude"])

    def test_quita_el_p_y_conserva_el_resto_de_argumentos(self):
        self.assertEqual(self.cmd("claude -p --model opus")[0], ["/donde/esta/claude", "--model", "opus"])
        self.assertEqual(self.cmd("claude -p")[0], ["/donde/esta/claude"])

    def test_una_ruta_con_espacios_entre_comillas(self):
        comando, which = self.cmd('"/mi carpeta/claude" --x')
        which.assert_called_once_with("/mi carpeta/claude")
        self.assertEqual(comando, ["/mi carpeta/claude", "--x"])

    def test_en_windows_las_barras_invertidas_se_respetan(self):
        windows = mock.Mock()
        windows.name = "nt"
        with mock.patch.object(ia, "os", windows):
            comando, _ = self.cmd(r"C:\Users\yo\AppData\Roaming\npm\claude.cmd -p")
        self.assertEqual(comando, [r"C:\Users\yo\AppData\Roaming\npm\claude.cmd"])

    def test_comillas_sin_cerrar_no_son_un_comando(self):
        self.assertIsNone(self.cmd('"claude')[0])

    def test_fuera_del_path_prueba_las_rutas_de_instalacion_habituales(self):
        for ruta in (".local/bin/claude.exe", ".local/bin/claude", "AppData/Roaming/npm/claude.cmd", ".claude/local/claude"):
            with self.subTest(ruta=ruta):
                fichero = escribir(self.casa, ruta, "")
                try:
                    self.assertEqual(self.cmd("claude -p --x", en_el_path=False)[0], [str(self.casa / ruta), "--x"])
                finally:
                    fichero.unlink()

    def test_las_rutas_de_instalacion_se_prueban_en_orden(self):
        for ruta in (".local/bin/claude", ".local/bin/claude.exe", ".claude/local/claude"):
            escribir(self.casa, ruta, "")
        self.assertEqual(self.cmd(en_el_path=False)[0], [str(self.casa / ".local/bin/claude.exe")])

    def test_si_no_esta_en_ninguna_parte_no_hay_comando(self):
        self.assertIsNone(self.cmd(en_el_path=False)[0])

    def test_claude_listo_necesita_estar_activo_y_encontrarse(self):
        activo, apagado = contexto_vacio(self, claude={"activo": True}), contexto_vacio(self, claude={"activo": False})
        for ctx, comando, esperado in ((activo, ["claude"], True), (activo, None, False), (apagado, ["claude"], False)):
            with self.subTest(activo=ctx.conf["claude"]["activo"], comando=comando), \
                    mock.patch.object(ia, "claude_cmd", return_value=comando):
                self.assertIs(ia.claude_listo(ctx), esperado)

    def test_sin_ventana_de_consola_solo_en_windows(self):
        for sistema, esperado in (("nt", {"creationflags": 0x08000000}), ("posix", {})):
            falso = mock.Mock()
            falso.name = sistema
            with self.subTest(sistema=sistema), mock.patch.object(ia, "os", falso):
                self.assertEqual(ia.sin_ventana(), esperado)


class TestPreguntarClaude(unittest.TestCase):
    def ctx(self, codigo, **k):
        comando = programa_falso(self, codigo)
        return contexto_vacio(self, claude=dict({"activo": True, "comando": comando, "carpeta": "", "segundos": 30}, **k))

    def test_la_pregunta_va_por_stdin_con_el_argumento_p(self):
        respuesta = ia.preguntar_claude(self.ctx(ECO), "¿Qué tal, ñandú?  \n")
        self.assertEqual(respuesta, "args=-p|cwd=bovedas|prompt=¿Qué tal, ñandú?")

    def test_se_ejecuta_en_la_carpeta_configurada(self):
        self.assertIn("|cwd=Kb-vault|", ia.preguntar_claude(self.ctx(ECO, carpeta="Kb-vault"), "hola"))

    def test_los_argumentos_de_la_llamada(self):
        ctx = contexto_vacio(self, claude={"activo": True, "carpeta": "Kb-vault"})
        ejecucion = mock.Mock(returncode=0, stdout="  ok \n", stderr="")
        with mock.patch.object(ia, "claude_cmd", return_value=["/x/claude", "--flag"]), \
                mock.patch.object(ia.subprocess, "run", return_value=ejecucion) as run:
            self.assertEqual(ia.preguntar_claude(ctx, "hola"), "ok")
        (cmd,), k = run.call_args
        self.assertEqual(cmd, ["/x/claude", "--flag", "-p"])
        self.assertEqual((k["input"], k["cwd"], k["timeout"]), ("hola", str(ctx.raiz / "Kb-vault"), CONF_DEF["claude"]["segundos"]))
        self.assertEqual((k["capture_output"], k["text"], k["encoding"], k["errors"]), (True, True, "utf-8", "replace"))

    def test_los_segundos_de_espera_se_leen_de_la_configuracion(self):
        ctx = contexto_vacio(self, claude={"activo": True, "segundos": "45"})
        with mock.patch.object(ia, "claude_cmd", return_value=["claude"]), \
                mock.patch.object(ia.subprocess, "run", return_value=mock.Mock(returncode=0, stdout="ok", stderr="")) as run:
            ia.preguntar_claude(ctx, "hola")
        self.assertEqual(run.call_args[1]["timeout"], 45)

    def test_desactivado_no_lanza_nada(self):
        ctx = contexto_vacio(self, claude={"activo": False})
        with mock.patch.object(ia.subprocess, "run") as run, self.assertRaisesRegex(MotorApagado, "claude.activo"):
            ia.preguntar_claude(ctx, "hola")
        run.assert_not_called()

    def test_sin_el_comando_instalado(self):
        ctx = contexto_vacio(self, claude={"activo": True, "comando": "no-existe"})
        with mock.patch.object(ia, "claude_cmd", return_value=None), mock.patch.object(ia.subprocess, "run") as run, \
                self.assertRaisesRegex(MotorApagado, "claude.comando"):
            ia.preguntar_claude(ctx, "hola")
        run.assert_not_called()

    def test_un_motor_apagado_es_un_error_de_valor_para_que_el_servidor_lo_distinga(self):
        self.assertTrue(issubclass(MotorApagado, ValueError))

    def test_pregunta_vacia_o_que_no_es_texto(self):
        ctx = self.ctx(ECO)
        for pregunta in ("", "   \n", None, 5, ["hola"], {"a": 1}):
            with self.subTest(pregunta=pregunta), self.assertRaisesRegex(ValueError, "falta el texto de la pregunta"):
                ia.preguntar_claude(ctx, pregunta)

    def test_un_fallo_sin_respuesta_cuenta_lo_que_dijo_stderr(self):
        ctx = self.ctx("import sys\nsys.stderr.buffer.write('  se rompió todo \\n'.encode('utf-8'))\nsys.exit(3)\n")
        with self.assertRaises(RuntimeError) as c:
            ia.preguntar_claude(ctx, "hola")
        self.assertEqual(str(c.exception), "se rompió todo")

    def test_el_mensaje_de_error_se_corta_a_400_caracteres(self):
        ctx = self.ctx("import sys\nsys.stderr.write('x' * 1000)\nsys.exit(1)\n")
        with self.assertRaises(RuntimeError) as c:
            ia.preguntar_claude(ctx, "hola")
        self.assertEqual(str(c.exception), "x" * 400)

    def test_sin_respuesta_ni_error_dice_el_codigo_de_salida(self):
        with self.assertRaisesRegex(RuntimeError, "^claude terminó con código 5$"):
            ia.preguntar_claude(self.ctx("import sys\nsys.exit(5)\n"), "hola")

    def test_si_hay_respuesta_se_devuelve_aunque_el_codigo_no_sea_cero(self):
        self.assertEqual(ia.preguntar_claude(self.ctx("import sys\nprint('algo util')\nsys.exit(1)\n"), "hola"), "algo util")

    def test_los_bytes_que_no_son_utf8_no_rompen_la_respuesta(self):
        ctx = self.ctx("import sys\nsys.stdout.buffer.write(b'ni\\xc3\\xb1o \\xff')\n")
        self.assertEqual(ia.preguntar_claude(ctx, "hola"), "niño \ufffd")

    def test_se_pasa_del_tiempo(self):
        ctx = self.ctx("import time\ntime.sleep(30)\n", segundos=1)
        inicio = time.monotonic()
        with self.assertRaises(subprocess.TimeoutExpired):
            ia.preguntar_claude(ctx, "hola")
        self.assertLess(time.monotonic() - inicio, 15)


class CortaAMitad:
    """Servidor que anuncia 100 bytes de respuesta, manda 10 y cuelga: lo que pasa si Ollama se cae contestando."""

    def __init__(self, test):
        self.sock = socket.socket()
        self.sock.bind(("127.0.0.1", 0))
        self.sock.listen(1)
        self.url = "http://127.0.0.1:%d" % self.sock.getsockname()[1]
        threading.Thread(target=self.atender, daemon=True).start()
        test.addCleanup(self.sock.close)

    def atender(self):
        try:
            con, _ = self.sock.accept()
        except OSError:
            return
        with con:
            con.settimeout(5)
            datos = b""
            while b"\r\n\r\n" not in datos:
                trozo = con.recv(4096)
                if not trozo:
                    return
                datos += trozo
            cabecera, _, cuerpo = datos.partition(b"\r\n\r\n")
            falta = int(re.search(rb"(?i)content-length:\s*(\d+)", cabecera).group(1)) - len(cuerpo)
            while falta > 0:
                trozo = con.recv(4096)
                if not trozo:
                    break
                falta -= len(trozo)
            con.sendall(b'HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: 100\r\n\r\n{"message"')


class TestOllamaModelos(unittest.TestCase):
    def ctx(self, api=None, **o):
        return contexto_vacio(self, ollama=dict({"activo": True, "url": api.url if api else "http://127.0.0.1:9",
                                                 "modelo": "modelo-por-defecto"}, **o))

    def test_desactivado_ni_siquiera_pregunta(self):
        api = ApiFalsa(self, {"/api/tags": {"models": [{"name": "a"}]}})
        self.assertIsNone(ia.ollama_ok(self.ctx(api, activo=False)))
        self.assertEqual(api.peticiones, [])

    def test_lista_los_modelos(self):
        api = ApiFalsa(self, {"/api/tags": {"models": [{"name": "llama3.2:3b"}, {"name": "qwen2.5:7b", "size": 1}]}})
        self.assertEqual(ia.ollama_ok(self.ctx(api)), ["llama3.2:3b", "qwen2.5:7b"])
        self.assertEqual([p["metodo"] for p in api.peticiones], ["GET"])

    def test_sin_modelos_instalados_es_una_lista_vacia_y_no_none(self):
        for cuerpo in ({}, {"models": []}):
            with self.subTest(cuerpo=cuerpo):
                self.assertEqual(ia.ollama_ok(self.ctx(ApiFalsa(self, {"/api/tags": cuerpo}))), [])

    def test_lo_que_no_se_entiende_cuenta_como_apagado(self):
        for respuesta in ((500, {"error": "x"}), (404, {}), [], "texto", {"models": [{"sin_nombre": 1}]}, {"models": 5}):
            with self.subTest(respuesta=respuesta):
                self.assertIsNone(ia.ollama_ok(self.ctx(ApiFalsa(self, {"/api/tags": respuesta}))))

    def test_inalcanzable(self):
        with mock.patch.object(ia.urllib.request, "urlopen", side_effect=urllib.error.URLError("sin red")) as urlopen:
            self.assertIsNone(ia.ollama_ok(self.ctx()))
        self.assertEqual((urlopen.call_args[0][0], urlopen.call_args[1]), ("http://127.0.0.1:9/api/tags", {"timeout": 2}))


class TestOllamaChat(unittest.TestCase):
    def preparar(self, **o):
        self.respuesta = {"message": {"role": "assistant", "content": "Hola"}}
        self.api = ApiFalsa(self, {"/api/chat": lambda peticion: self.respuesta})
        self.ctx = contexto_vacio(self, ollama=dict({"activo": True, "url": self.api.url, "modelo": "modelo-por-defecto"}, **o))
        return self.ctx

    def cruda(self, bruto):
        """urlopen que devuelve estos bytes tal cual, para respuestas que ApiFalsa no sabe fabricar (JSON roto)."""
        respuesta = mock.MagicMock()
        respuesta.__enter__.return_value.read.return_value = bruto
        return mock.patch.object(ia.urllib.request, "urlopen", return_value=respuesta)

    def test_envia_el_modelo_y_los_mensajes_y_devuelve_el_texto(self):
        ctx = self.preparar()
        mensajes = [{"role": "system", "content": "Eres Roboti"}, {"role": "user", "content": "¿Qué toca hoy? ñ"}]
        self.assertEqual(ia.preguntar_ollama(ctx, mensajes), "Hola")
        (p,) = self.api.a("/api/chat")
        self.assertEqual((p["metodo"], p["cuerpo"]), ("POST", {"model": "modelo-por-defecto", "stream": False, "messages": mensajes}))

    def test_el_modelo_se_puede_cambiar_por_peticion(self):
        ctx = self.preparar()
        ia.preguntar_ollama(ctx, MENSAJES, "otro:7b")
        ia.preguntar_ollama(ctx, MENSAJES, "")
        ia.preguntar_ollama(ctx, MENSAJES, None)
        self.assertEqual([p["cuerpo"]["model"] for p in self.api.a("/api/chat")], ["otro:7b", "modelo-por-defecto", "modelo-por-defecto"])

    def test_desactivado_no_conecta(self):
        ctx = self.preparar(activo=False)
        with self.assertRaisesRegex(MotorApagado, "ollama.activo"):
            ia.preguntar_ollama(ctx, MENSAJES)
        self.assertEqual(self.api.peticiones, [])

    def test_mensajes_mal_formados(self):
        ctx = self.preparar()
        for mensajes in (None, "hola", {"role": "user"}, [], [1], ["hola"], [MENSAJES[0], "y"], [None]):
            with self.subTest(mensajes=mensajes), self.assertRaisesRegex(ValueError, "messages debe ser una lista"):
                ia.preguntar_ollama(ctx, mensajes)
        self.assertEqual(self.api.peticiones, [])

    def test_el_modelo_tiene_que_ser_texto(self):
        ctx = self.preparar()
        for modelo in (5, ["llama"], {"a": 1}, True):
            with self.subTest(modelo=modelo), self.assertRaisesRegex(ValueError, "model debe ser un texto"):
                ia.preguntar_ollama(ctx, MENSAJES, modelo)
        self.assertEqual(self.api.peticiones, [])

    def test_un_error_http_dice_el_codigo(self):
        ctx = self.preparar()
        for codigo, texto in ((404, "Not Found"), (500, "Internal Server Error")):
            self.respuesta = (codigo, {"error": "model 'x' not found"})
            with self.subTest(codigo=codigo), self.assertRaisesRegex(RuntimeError, "^Ollama respondió %d %s$" % (codigo, texto)):
                ia.preguntar_ollama(ctx, MENSAJES)

    def test_respuestas_con_otra_forma_no_se_entienden(self):
        ctx = self.preparar()
        for cuerpo in ({}, [], "texto", {"message": {}}, {"message": None}, {"message": "x"}, {"message": {"content": None}},
                       {"message": {"content": 5}}, {"message": {"content": ["a"]}}):
            self.respuesta = cuerpo
            with self.subTest(cuerpo=cuerpo), self.assertRaisesRegex(RuntimeError, "^Ollama devolvió una respuesta que no entiendo.$"):
                ia.preguntar_ollama(ctx, MENSAJES)

    def test_json_roto_o_que_no_es_utf8_no_se_entiende(self):
        ctx = self.preparar()
        for bruto in (b"<html>no es json</html>", b"", b"\x80abc", b'{"message": '):
            with self.subTest(bruto=bruto), self.cruda(bruto), self.assertRaisesRegex(RuntimeError, "no entiendo"):
                ia.preguntar_ollama(ctx, MENSAJES)

    def test_si_no_se_puede_hablar_con_ollama(self):
        ctx = self.preparar()
        casos = (urllib.error.URLError("Connection refused"), ConnectionResetError("reset"), TimeoutError("timed out"),
                 http.client.RemoteDisconnected("cortado"), http.client.IncompleteRead(b"abc", 10))
        for error in casos:
            with self.subTest(error=type(error).__name__), mock.patch.object(ia.urllib.request, "urlopen", side_effect=error), \
                    self.assertRaisesRegex(RuntimeError, r"^No consigo hablar con Ollama \(¿está abierto\?\): "):
                ia.preguntar_ollama(ctx, MENSAJES)

    def test_el_motivo_de_una_conexion_rechazada_se_cuenta(self):
        ctx = self.preparar()
        with mock.patch.object(ia.urllib.request, "urlopen", side_effect=urllib.error.URLError("Connection refused")), \
                self.assertRaisesRegex(RuntimeError, r"\(¿está abierto\?\): Connection refused$"):
            ia.preguntar_ollama(ctx, MENSAJES)

    def test_una_respuesta_cortada_a_mitad_es_un_error_legible(self):
        servidor = CortaAMitad(self)
        ctx = contexto_vacio(self, ollama={"activo": True, "url": servidor.url, "modelo": "m"})
        with self.assertRaisesRegex(RuntimeError, r"^No consigo hablar con Ollama \(¿está abierto\?\): "):
            ia.preguntar_ollama(ctx, MENSAJES)


class TestCompilar(unittest.TestCase):
    def setUp(self):
        self.ctx = contexto_demo(self)
        self.kb = self.ctx.raiz / self.ctx.conf["conocimiento"]
        self.base = carpeta_temporal(self)
        self.puerta = self.base / "puerta"
        self.hilos = threading.active_count()
        self.previos = len(self.apuntes())                      # la demo ya trae compilaciones en su registro

    # ---- ayudantes
    def claude(self, cuerpo, cerrada=False, **conf):
        """Pone un «claude» de mentira en la configuración. Devuelve el fichero donde anota lo que recibe.
        Con cerrada=True espera a que se abra la puerta (abrir_puerta) antes de escribir las notas."""
        anotado = self.base / "recibido.json"
        comando = programa_falso(self, "SALIDA, PUERTA = %r, %r\n" % (str(anotado), str(self.puerta)) + PRELUDIO + cuerpo)
        self.ctx.conf["claude"] = dict({"activo": True, "comando": comando, "carpeta": "", "segundos": 60}, **conf)
        if not cerrada:
            self.abrir_puerta()
        self.addCleanup(self.terminar)
        return anotado

    def abrir_puerta(self):
        self.puerta.write_bytes(b"")

    def terminar(self):
        """Que no quede ningún proceso ni hilo escribiendo en carpetas que ya se están borrando."""
        self.abrir_puerta()
        with contextlib.suppress(ValueError):
            compilar.cancelar(self.ctx)
        esperar(lambda: threading.active_count() <= self.hilos, 20)

    def pendientes(self):
        return [x["archivo"] for x in conocimiento.boveda(self.ctx, self.kb)["pendientes"]]

    def apuntes(self):
        return [r for r in registro.leer(self.ctx) if r.get("accion") == "compilacion"]

    def nuevos(self):
        return self.apuntes()[self.previos:]

    def esperar_fin(self, apuntes=1):
        """Espera a que acabe la compilación y a que quede apuntada. Devuelve (último apunte, trabajo)."""
        esperar(lambda: len(self.nuevos()) >= apuntes, 30)
        self.assertGreaterEqual(len(self.nuevos()), apuntes, "no ha terminado: %r" % compilar.trabajo_publico(self.ctx))
        return self.nuevos()[-1], compilar.trabajo_publico(self.ctx)

    # ---- lo que hace bien
    def test_compila_solo_lo_que_se_le_pide(self):
        anotado = self.claude(COMPILA)
        antes = self.pendientes()
        elegidas = antes[:2]
        with mock.patch.object(self.ctx, "invalidar") as invalidar:
            compilar.lanzar(self.ctx, elegidas)
            apunte, trabajo = self.esperar_fin()
            self.assertTrue(esperar(lambda: invalidar.called, 5))
        self.assertEqual(len(antes), 6)
        self.assertEqual({k: trabajo[k] for k in ("estado", "fuentes", "antes", "despues", "salida")},
                         {"estado": "hecho", "fuentes": elegidas, "antes": 6, "despues": 4, "salida": "Fuentes procesadas: 2"})
        self.assertRegex(trabajo["fin"], r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}$")
        self.assertNotIn("proc", trabajo)
        self.assertEqual({k: v for k, v in apunte.items() if k != "cuando"},
                         {"accion": "compilacion", "estado": "hecho", "fuentes": elegidas, "resultado": "6 → 4 por compilar"})
        self.assertEqual(set(self.pendientes()), set(antes) - set(elegidas))
        for a in elegidas:
            self.assertTrue((self.kb / "wiki" / "compilado" / (Path(a).stem + ".md")).is_file(), a)
        self.assertTrue(anotado.is_file())

    def test_sin_indicar_fuentes_compila_todas_las_pendientes(self):
        self.claude(COMPILA)
        todas = sorted(self.pendientes())
        compilar.lanzar(self.ctx, None)
        apunte, trabajo = self.esperar_fin()
        self.assertEqual((trabajo["fuentes"], trabajo["antes"], trabajo["despues"], apunte["resultado"]),
                         (todas, 6, 0, "6 → 0 por compilar"))
        self.assertEqual(self.pendientes(), [])

    def test_una_segunda_compilacion_puede_lanzarse_cuando_acaba_la_primera(self):
        self.claude(COMPILA)
        compilar.lanzar(self.ctx, self.pendientes()[:2])
        self.esperar_fin()
        compilar.lanzar(self.ctx, None)
        apunte, trabajo = self.esperar_fin(apuntes=2)
        self.assertEqual((trabajo["antes"], trabajo["despues"], apunte["resultado"]), (4, 0, "4 → 0 por compilar"))
        self.assertEqual(len(self.nuevos()), 2)

    def test_el_prompt_y_los_argumentos_que_recibe_claude(self):
        anotado = self.claude(COMPILA)
        elegidas = self.pendientes()[:2]
        compilar.lanzar(self.ctx, elegidas)
        self.esperar_fin()
        recibido = json.loads(anotado.read_text(encoding="utf-8"))
        self.assertEqual(recibido["args"], ["-p", "--permission-mode", "acceptEdits", "--allowedTools", compilar.HERRAMIENTAS])
        self.assertEqual(Path(recibido["cwd"]).name, self.kb.name)
        prompt = recibido["prompt"]
        self.assertTrue(prompt.startswith("Eres el agente de la bóveda %s." % self.kb.name))
        self.assertEqual([l for l in prompt.splitlines() if l.startswith("- raw/")],
                         ["- " + a.split("/", 1)[1] for a in elegidas])
        for frase in ("2026-11-04", "No muevas, renombres ni edites nada de raw/", "No hagas push.", "revisar/compilacion-2026-11-04.md"):
            self.assertIn(frase, prompt)

    def test_las_herramientas_permitidas_son_las_minimas(self):
        permitidas = compilar.HERRAMIENTAS.split(",")
        self.assertEqual([h for h in permitidas if not h.startswith("Bash(")], ["Read", "Write", "Edit", "MultiEdit", "Glob", "Grep", "LS"])
        self.assertEqual([h for h in permitidas if h.startswith("Bash(")],
                         ["Bash(git status:*)", "Bash(git add:*)", "Bash(git commit:*)", "Bash(git diff:*)", "Bash(git log:*)"])

    def test_mientras_corre_el_estado_es_una_copia_sin_el_proceso(self):
        self.claude(COMPILA, cerrada=True)
        elegidas = self.pendientes()[:2]
        devuelto = compilar.lanzar(self.ctx, elegidas)
        self.assertEqual({k: devuelto[k] for k in ("estado", "fuentes", "antes")}, {"estado": "corriendo", "fuentes": elegidas, "antes": 6})
        self.assertIsInstance(devuelto["segundos"], int)
        self.assertNotIn("proc", devuelto)
        publico = compilar.trabajo_publico(self.ctx)
        publico["estado"] = "manipulado"
        self.assertEqual(self.ctx.trabajo["estado"], "corriendo")
        self.assertIn("proc", self.ctx.trabajo)
        self.abrir_puerta()
        self.assertEqual(self.esperar_fin()[1]["estado"], "hecho")

    def test_dos_lanzamientos_a_la_vez_dejan_pasar_solo_uno(self):
        self.claude(COMPILA, cerrada=True)
        intentos, salida, barrera = 6, [], threading.Barrier(6)

        def intentar():
            barrera.wait(10)
            try:
                salida.append(compilar.lanzar(self.ctx, None))
            except ValueError as e:
                salida.append(e)

        hilos = [threading.Thread(target=intentar) for _ in range(intentos)]
        for h in hilos:
            h.start()
        for h in hilos:
            h.join(20)
        self.assertEqual(len([s for s in salida if isinstance(s, dict)]), 1)
        self.assertEqual([str(s) for s in salida if isinstance(s, ValueError)], ["Ya hay una compilación en marcha."] * (intentos - 1))

    # ---- lo que sale mal
    def test_un_error_de_claude_queda_en_el_estado_y_en_el_registro(self):
        self.claude("sys.stderr.buffer.write('se rompió'.encode('utf-8'))\nsys.exit(3)\n")
        compilar.lanzar(self.ctx, self.pendientes()[:2])
        apunte, trabajo = self.esperar_fin()
        self.assertEqual((trabajo["estado"], trabajo["salida"], trabajo["antes"], trabajo["despues"]), ("error", "se rompió", 6, 6))
        self.assertEqual((apunte["estado"], apunte["resultado"]), ("error", "6 → 6 por compilar"))

    def test_sin_texto_de_salida_dice_el_codigo(self):
        self.claude("sys.exit(5)\n")
        compilar.lanzar(self.ctx, None)
        self.assertEqual(self.esperar_fin()[1]["salida"], "claude terminó con código 5")

    def test_la_salida_larga_se_queda_con_el_final(self):
        self.claude("print('a' * 6000 + 'FINAL')\nsys.exit(1)\n")
        compilar.lanzar(self.ctx, None)
        salida = self.esperar_fin()[1]["salida"]
        self.assertEqual((len(salida), salida[-5:]), (4000, "FINAL"))

    def test_si_se_pasa_del_tiempo_se_para_y_se_apunta_como_error(self):
        self.claude(COMPILA, cerrada=True)
        self.ctx.conf["compilar"] = {"segundos": 1}
        antes = self.pendientes()
        compilar.lanzar(self.ctx, None)
        apunte, trabajo = self.esperar_fin()
        self.assertEqual((trabajo["estado"], apunte["estado"]), ("error", "error"))
        self.assertRegex(trabajo["salida"], r"^Se pasó de \d+ min y lo he parado\. Sube compilar\.segundos en mother_hq\.json\.$")
        self.assertEqual((trabajo["despues"], self.pendientes()), (trabajo["antes"], antes))

    def test_cancelar(self):
        self.claude(COMPILA, cerrada=True)
        compilar.lanzar(self.ctx, self.pendientes()[:1])
        compilar.cancelar(self.ctx)
        apunte, trabajo = self.esperar_fin()
        self.assertEqual((trabajo["estado"], apunte["estado"]), ("cancelado", "cancelado"))
        self.assertRegex(trabajo["salida"], r"^claude terminó con código ")
        self.assertEqual(trabajo["despues"], trabajo["antes"])
        with self.assertRaisesRegex(ValueError, "^No hay ninguna compilación en marcha.$"):
            compilar.cancelar(self.ctx)

    def test_cancelar_sin_nada_en_marcha(self):
        with self.assertRaisesRegex(ValueError, "^No hay ninguna compilación en marcha.$"):
            compilar.cancelar(self.ctx)

    # ---- lo que se comprueba antes de lanzar nada
    def comprobar_que_no_lanza(self, mensaje, archivos=None):
        antes = (dict(self.ctx.trabajo), registro.leer(self.ctx))
        with mock.patch.object(compilar.subprocess, "Popen") as popen, self.assertRaisesRegex(ValueError, mensaje):
            compilar.lanzar(self.ctx, archivos)
        popen.assert_not_called()
        self.assertEqual((dict(self.ctx.trabajo), registro.leer(self.ctx)), antes)

    def test_sin_la_boveda_de_conocimiento(self):
        self.ctx.conf["conocimiento"] = "No-existe"
        self.comprobar_que_no_lanza("^no encuentro la bóveda No-existe$")

    def test_con_claude_desactivado(self):
        self.comprobar_que_no_lanza("claude.activo")

    def test_sin_el_comando_de_claude(self):
        self.ctx.conf["claude"] = {"activo": True, "comando": "no-existe"}
        with mock.patch.object(compilar, "claude_cmd", return_value=None):
            self.comprobar_que_no_lanza("claude.comando")

    def test_lo_que_no_esta_pendiente_se_ignora(self):
        self.ctx.conf["claude"] = {"activo": True}
        compilada = next(rel for rel in self.todas_las_capturas() if rel not in self.pendientes())
        with mock.patch.object(compilar, "claude_cmd", return_value=["claude"]):
            for archivos in (["Knowledge-vault/raw/web/no-existe.md"], [compilada], ["../fuera.md"], ["wiki/x.md", compilada]):
                with self.subTest(archivos=archivos):
                    self.comprobar_que_no_lanza("^No hay nada por compilar.$", archivos)

    def test_sin_capturas_pendientes(self):
        ctx = contexto_vacio(self, claude={"activo": True})
        with mock.patch.object(compilar, "claude_cmd", return_value=["claude"]), mock.patch.object(compilar.subprocess, "Popen") as popen, \
                self.assertRaisesRegex(ValueError, "^No hay nada por compilar.$"):
            compilar.lanzar(ctx, None)
        popen.assert_not_called()

    def test_mientras_hay_una_en_marcha_no_se_lanza_otra(self):
        self.claude(COMPILA, cerrada=True)
        compilar.lanzar(self.ctx, self.pendientes()[:2])
        with self.assertRaisesRegex(ValueError, "^Ya hay una compilación en marcha.$"):
            compilar.lanzar(self.ctx, None)
        self.assertEqual(self.ctx.trabajo["estado"], "corriendo")

    def todas_las_capturas(self):
        return [str(p.relative_to(self.ctx.raiz)).replace("\\", "/") for p in sorted((self.kb / "raw").rglob("*.md"))
                if "/chats/" not in p.as_posix()]


@contextlib.contextmanager
def sistema(plataforma, returncode=0, stdout="", stderr=""):
    """Música en otro sistema: sin llamar a osascript de verdad. Da el run() simulado."""
    subproceso = mock.Mock()
    subproceso.run.return_value = mock.Mock(returncode=returncode, stdout=stdout, stderr=stderr)
    with mock.patch.object(musica, "sys", mock.Mock(platform=plataforma)), mock.patch.object(musica, "subprocess", subproceso):
        yield subproceso.run


class TestMusica(unittest.TestCase):
    def test_las_ordenes_son_estas_cuatro(self):
        self.assertEqual(musica.ORDENES, ("play", "pause", "next", "prev"))

    def test_solo_acepta_las_cuatro_ordenes_y_no_ejecuta_nada_con_otra(self):
        with sistema("darwin") as run:
            for orden in ("saltar", "", None, "PLAY", " play", 'play"; do shell script "x', 1):
                with self.subTest(orden=orden), self.assertRaisesRegex(ValueError, "orden de música no válida"):
                    musica.controlar(orden)
        run.assert_not_called()

    def test_fuera_del_mac_y_de_windows_no_esta_disponible(self):
        with sistema("linux") as run, self.assertRaisesRegex(musica.NoDisponible, "solo funciona en el Mac"):
            musica.controlar("play")
        run.assert_not_called()

    def test_en_windows_pulsa_la_tecla_multimedia_y_no_llama_a_osascript(self):
        esperadas = {"play": 0xB3, "pause": 0xB3, "next": 0xB0, "prev": 0xB1}
        for orden, tecla in esperadas.items():
            with self.subTest(orden=orden), sistema("win32") as run, \
                    mock.patch.object(musica, "_pulsar_tecla") as pulsar:
                self.assertEqual(musica.controlar(orden, "Mi lista"), "")
                pulsar.assert_called_once_with(tecla)
            run.assert_not_called()

    def test_en_windows_la_demo_tampoco_toca_la_musica(self):
        with sistema("win32"), mock.patch.object(musica, "_pulsar_tecla") as pulsar, \
                self.assertRaisesRegex(musica.NoDisponible, "modo demo"):
            musica.controlar("play", demo=True)
        pulsar.assert_not_called()

    def test_la_orden_y_la_lista_viajan_como_argumentos_de_osascript(self):
        with sistema("darwin", stdout="Canción · Artista\n") as run:
            for orden in musica.ORDENES:
                for lista, esperada in (("Mi lista", "Mi lista"), ('a"b', 'a"b'), ("", ""), (None, ""), (5, "5")):
                    with self.subTest(orden=orden, lista=lista):
                        self.assertEqual(musica.controlar(orden, lista), "Canción · Artista")
                        self.assertEqual(run.call_args[0][0], ["osascript", "-e", musica.SCRIPT, orden, esperada])
        self.assertNotIn("do shell script", musica.SCRIPT)

    def test_sin_lista_se_manda_la_cadena_vacia(self):
        with sistema("darwin") as run:
            musica.controlar("pause")
        self.assertEqual(run.call_args[0][0][-2:], ["pause", ""])

    def test_en_la_demo_no_se_toca_la_musica_ni_siquiera_en_el_mac(self):
        with sistema("darwin") as run:
            for orden in musica.ORDENES:
                with self.subTest(orden=orden), self.assertRaisesRegex(musica.NoDisponible, "modo demo"):
                    musica.controlar(orden, "Mi lista", demo=True)
            with self.assertRaisesRegex(ValueError, "orden de música no válida"):
                musica.controlar("saltar", demo=True)
        run.assert_not_called()

    def test_un_fallo_de_osascript_se_cuenta_y_se_corta_a_300(self):
        with sistema("darwin", returncode=1, stderr="x" * 500), self.assertRaises(RuntimeError) as c:
            musica.controlar("play")
        self.assertEqual(str(c.exception), "x" * 300)
        with sistema("darwin", returncode=1), self.assertRaisesRegex(RuntimeError, "^osascript falló$"):
            musica.controlar("play")


if __name__ == "__main__":
    unittest.main()
