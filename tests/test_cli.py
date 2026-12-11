"""Línea de órdenes: opciones, precedencia entre acciones, --demo, configuración rota, rutas por entorno y `python -m`."""
import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from bishop import __version__, cli, config, demo
from bishop import estado as modulo_estado

from .ayuda import TAREAS_DEMO, carpeta_temporal, contexto_demo, escribir

RAIZ_REPO = Path(__file__).resolve().parent.parent
BOVEDAS_DEMO = ["Knowledge-vault", "Hodie-vault", "Software-Factory-vault", "Criba-vault"]
OPCIONES = ("--estatico", "--resumen", "--diagnostico", "--probar", "--json", "--demo", "--puerto", "--no-abrir",
            "--reiniciar", "--siempre", "--raiz", "--datos", "--version")
INDICADORES = ("estatico", "resumen", "diagnostico", "probar", "json", "demo", "no_abrir", "reiniciar", "siempre")


def correr(fn, *args, **kw):
    """(resultado, salida, errores) de una llamada, sin ensuciar la consola de la prueba."""
    sal, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(sal), contextlib.redirect_stderr(err):
        r = fn(*args, **kw)
    return r, sal.getvalue(), err.getvalue()


def salir(fn, *args):
    """(código de salida, salida, errores) de una llamada que termina con SystemExit, como hace argparse."""
    sal, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(sal), contextlib.redirect_stderr(err):
        try:
            fn(*args)
        except SystemExit as e:
            return e.code, sal.getvalue(), err.getvalue()
    raise AssertionError("no ha terminado con SystemExit")


class Parches(unittest.TestCase):
    def parchear(self, parche):
        valor = parche.start()
        self.addCleanup(parche.stop)
        return valor


class TestAnalizar(unittest.TestCase):
    def test_sin_argumentos_arranca_el_panel(self):
        a = cli.analizar([])
        for nombre in INDICADORES:
            self.assertIs(getattr(a, nombre), False, nombre)
        self.assertEqual((a.puerto, a.raiz, a.datos), (None, None, None))

    def test_cada_opcion_llega_a_su_campo(self):
        a = cli.analizar(["--estatico", "--resumen", "--diagnostico", "--probar", "--json", "--demo", "--no-abrir",
                          "--reiniciar", "--siempre", "--puerto", "9100", "--raiz", "R", "--datos", "D"])
        for nombre in INDICADORES:
            self.assertIs(getattr(a, nombre), True, nombre)
        self.assertEqual((a.puerto, a.raiz, a.datos), (9100, "R", "D"))

    def test_el_puerto_debe_ser_un_entero(self):
        for valor in ("abc", "1.5", ""):
            with self.subTest(valor=valor):
                codigo, _, err = salir(cli.analizar, ["--puerto", valor])
                self.assertEqual(codigo, 2)
                self.assertIn("--puerto", err)

    def test_opcion_desconocida(self):
        codigo, _, err = salir(cli.analizar, ["--nada"])
        self.assertEqual(codigo, 2)
        self.assertIn("--nada", err)

    def test_version(self):
        codigo, sal, _ = salir(cli.analizar, ["--version"])
        self.assertEqual((codigo, sal.strip()), (0, "BISHOP " + __version__))

    def test_la_ayuda_documenta_todas_las_opciones(self):
        codigo, sal, _ = salir(cli.analizar, ["--help"])
        self.assertEqual(codigo, 0)
        self.assertIn("bishop", sal)
        for opcion in OPCIONES:
            self.assertIn(opcion, sal)


class TestEjecutar(Parches):
    def setUp(self):
        self.ctx = contexto_demo(self)
        self.servir = self.parchear(mock.patch.object(cli, "servir", return_value=0))

    def ejecutar(self, *argv):
        return correr(cli.ejecutar, self.ctx, cli.analizar(list(argv)))

    def diagnostico(self, claude, *argv, activo=False):
        """Salida de --diagnostico con el comando de Claude que se diga (no depende de lo instalado en la máquina)."""
        self.ctx.conf["claude"]["activo"] = activo
        with mock.patch.object(modulo_estado, "claude_cmd", return_value=claude), mock.patch.object(modulo_estado, "cli_cmd", return_value=None):
            return self.ejecutar("--diagnostico", *argv)

    def test_resumen(self):
        r, sal, err = self.ejecutar("--resumen")
        self.assertEqual((r, err), (0, ""))
        self.assertTrue(sal.startswith("🤖 BISHOP · BISHOP · "))
        for trozo in ("📁 Proyecto Faro", "📁 Proyecto Ámbar", "✅ Vencidas 3 · pendientes 9 · bloqueadas 1",
                      "✋ Por decidir: 6", "🧠 Por compilar en conocimiento: 6"):
            self.assertIn(trozo, sal)
        self.servir.assert_not_called()

    def test_json_es_el_estado_completo(self):
        r, sal, _ = self.ejecutar("--json")
        e = json.loads(sal)
        self.assertEqual(r, 0)
        self.assertEqual((e["hoy"], len(e["tareas"])), ("2026-11-04", TAREAS_DEMO))
        self.assertEqual(sorted(e), sorted(modulo_estado.estado(self.ctx)))
        self.servir.assert_not_called()

    def test_estatico_escribe_estado_js_junto_al_codigo(self):
        r, sal, _ = self.ejecutar("--estatico")
        self.assertEqual((r, sal.strip()), (0, "estado.js escrito: %d tareas, 3 proyectos, 6 por decidir" % TAREAS_DEMO))
        texto = (self.ctx.aqui / "estado.js").read_text(encoding="utf-8")
        prefijo, sufijo = "window.BISHOP_ESTADO = ", ";\n"
        self.assertTrue(texto.startswith(prefijo) and texto.endswith(sufijo))
        e = json.loads(texto[len(prefijo):-len(sufijo)])
        self.assertEqual((e["hoy"], len(e["tareas"])), ("2026-11-04", TAREAS_DEMO))
        self.assertIn("Proyecto Ámbar", texto)           # UTF-8 tal cual, sin escapar
        self.servir.assert_not_called()

    def test_precedencia_entre_acciones(self):
        casos = ((("--estatico", "--resumen", "--diagnostico", "--json"), "estado.js escrito"),
                 (("--resumen", "--diagnostico", "--json"), "🤖 BISHOP"),
                 (("--diagnostico", "--json"), "Versión:"),
                 (("--json", "--no-abrir"), "{"))
        for argv, comienzo in casos:
            with self.subTest(argv=argv):
                r, sal, _ = self.ejecutar(*argv)
                self.assertEqual(r, 0)
                self.assertTrue(sal.startswith(comienzo), sal[:60])
        self.servir.assert_not_called()

    def test_sin_accion_arranca_el_panel_y_devuelve_su_resultado(self):
        self.servir.return_value = 7
        r, sal, _ = self.ejecutar()
        self.assertEqual((r, sal), (7, ""))
        self.servir.assert_called_once_with(self.ctx, abrir=True, reiniciar=False, siempre=False, puerto=None, servicio=mock.ANY)

    def test_las_opciones_del_servidor_se_pasan_tal_cual(self):
        self.ejecutar("--no-abrir", "--reiniciar", "--siempre", "--puerto", "9100")
        self.servir.assert_called_once_with(self.ctx, abrir=False, reiniciar=True, siempre=True, puerto=9100, servicio=mock.ANY)

    def test_el_servicio_que_se_pasa_arranca_el_bot_de_telegram_con_este_contexto(self):
        with mock.patch.object(cli.telegram, "arrancar", return_value="el bot") as arrancar:
            self.ejecutar()
            servicio = self.servir.call_args[1]["servicio"]
            arrancar.assert_not_called()             # lo arranca servir() cuando el puerto ya es suyo, no antes
            self.assertEqual(servicio(), "el bot")
        arrancar.assert_called_once_with(self.ctx)

    def test_las_acciones_que_no_sirven_el_panel_no_arrancan_telegram(self):
        with mock.patch.object(cli.telegram, "arrancar") as arrancar:
            for accion in ("--resumen", "--json", "--estatico"):
                self.ejecutar(accion)
        arrancar.assert_not_called()

    def test_diagnostico(self):
        r, sal, _ = self.diagnostico(None)
        lineas = sal.splitlines()
        self.assertEqual(r, 0)
        self.assertTrue(lineas[0].startswith("Versión: %s · Python " % __version__))
        for esperada in ("Raíz de las bóvedas: %s" % self.ctx.raiz, "Datos propios: %s" % self.ctx.datos,
                         "Bóvedas: %s · sin encontrar: ninguna" % ", ".join(BOVEDAS_DEMO),
                         "Lector de _dashboard/dashboard.py: no", "Claude: NO ENCONTRADO · desactivado",
                         "ChatGPT (codex): NO ENCONTRADO · desactivado", "Antigravity (agy): NO ENCONTRADO · desactivado",
                         "Ollama: apagado", "Gmail: conectado", "Calendario: conectado"):
            self.assertIn(esperada, lineas)
        self.assertFalse([x for x in lineas if x.startswith("Configuración:")])

    def test_diagnostico_boveda_que_falta(self):
        self.ctx.conf["bovedas"] = ["Knowledge-vault", "Fantasma-vault"]
        _, sal, _ = self.diagnostico(None)
        self.assertIn("Bóvedas: Knowledge-vault · sin encontrar: Fantasma-vault", sal.splitlines())
        self.ctx.conf["bovedas"] = []
        _, sal, _ = self.diagnostico(None)
        self.assertIn("Bóvedas: ninguna · sin encontrar: ninguna", sal.splitlines())

    def test_diagnostico_muestra_el_comando_de_claude_como_texto(self):
        for cmd, activo, linea in ((["/usr/local/bin/claude"], False, "Claude: /usr/local/bin/claude · desactivado"),
                                   (["claude", "--model", "x"], True, "Claude: claude --model x · activo")):
            with self.subTest(cmd=cmd):
                _, sal, _ = self.diagnostico(cmd, activo=activo)
                self.assertIn(linea, sal.splitlines())

    def test_diagnostico_ollama(self):
        for modelos, linea in ((["qwen2.5:7b", "llama3"], "Ollama: qwen2.5:7b, llama3"),
                               ([], "Ollama: sin modelos instalados"), (None, "Ollama: apagado")):
            with self.subTest(modelos=modelos), mock.patch.object(modulo_estado, "ollama_ok", return_value=modelos):
                _, sal, _ = self.ejecutar("--diagnostico")
                self.assertIn(linea, sal.splitlines())

    def test_diagnostico_telegram_no_cuenta_nada_secreto(self):
        _, sal, _ = self.ejecutar("--diagnostico")
        self.assertIn("Telegram: desactivado", sal.splitlines())
        self.ctx.conf["telegram"] = {"activo": True, "chat_ids": [1]}
        _, sal, _ = self.ejecutar("--diagnostico")
        self.assertIn("Telegram: no se activa en la demostración", sal.splitlines())

    def test_diagnostico_fuentes_y_configuracion_con_problemas(self):
        self.ctx.error_conf = "bishop.json no es un JSON válido: x"
        with mock.patch.object(modulo_estado, "gmail", return_value={"motivo": "falta la clave"}), \
                mock.patch.object(modulo_estado, "calendario", return_value={"motivo": "sin calendario"}):
            _, sal, _ = self.ejecutar("--diagnostico")
        lineas = sal.splitlines()
        for esperada in ("Gmail: falta la clave", "Calendario: sin calendario",
                         "Configuración: bishop.json no es un JSON válido: x"):
            self.assertIn(esperada, lineas)

    def test_probar_pregunta_a_claude_solo_si_esta_listo(self):
        casos = ((["claude"], True, True, True), (None, True, True, False), (["claude"], False, True, False),
                 (["claude"], True, False, False))
        for cmd, activo, probar, debe in casos:
            with self.subTest(cmd=cmd, activo=activo, probar=probar):
                with mock.patch.object(cli, "preguntar_claude", return_value="OK desde Claude") as q:
                    _, sal, _ = self.diagnostico(cmd, *(("--probar",) if probar else ()), activo=activo)
                self.assertEqual(q.called, debe)
                self.assertEqual("  respuesta: OK desde Claude" in sal.splitlines(), debe)
                if debe:
                    q.assert_called_once_with(self.ctx, "Responde solo: OK")

    def test_probar_recorta_la_respuesta_y_cuenta_los_fallos(self):
        with mock.patch.object(cli, "preguntar_claude", return_value="x" * 200):
            r, sal, _ = self.diagnostico(["claude"], "--probar", activo=True)
        self.assertEqual(r, 0)
        self.assertIn("  respuesta: " + "x" * 80, sal.splitlines())
        with mock.patch.object(cli, "preguntar_claude", side_effect=RuntimeError("se ha caído")):
            r, sal, _ = self.diagnostico(["claude"], "--probar", activo=True)
        self.assertEqual(r, 0)
        self.assertIn("  error: se ha caído", sal.splitlines())


class TestMain(Parches):
    def setUp(self):
        base = carpeta_temporal(self)
        self.aqui = base / "aqui"
        self.aqui.mkdir()
        self.servir = self.parchear(mock.patch.object(cli, "servir", return_value=0))

    def aislar(self, conf=None, **entorno):
        """El código vive en una carpeta temporal y ni la configuración ni el entorno de la máquina real cuentan."""
        base = {"ollama": {"activo": False}}
        base.update(conf or {})
        escribir(self.aqui, "bishop.json", json.dumps(base))
        self.parchear(mock.patch.object(config, "AQUI", self.aqui))
        self.parchear(mock.patch.dict(os.environ, entorno))
        for clave in (config.ENV_RAIZ, config.ENV_DATOS):
            if clave not in entorno:
                os.environ.pop(clave, None)

    def bovedas_demo(self):
        ctx = contexto_demo(self)
        return ctx.raiz, ctx.datos

    def demo_en_aqui(self):
        original = demo.contexto
        return self.parchear(mock.patch.object(demo, "contexto", lambda destino, **kw: original(destino, aqui=self.aqui, **kw)))

    def test_demo_usa_una_carpeta_temporal_y_la_borra(self):
        creadas, real = [], tempfile.mkdtemp

        def mkdtemp(*a, **k):
            d = real(*a, **k)
            creadas.append(Path(d))
            return d

        with mock.patch.object(cli.tempfile, "mkdtemp", mkdtemp):
            r, sal, err = correr(cli.main, ["--demo", "--json"])
        self.assertEqual((r, err), (0, ""))
        self.assertIn("Proyecto Faro", sal)
        self.assertEqual(len(creadas), 1)
        self.assertTrue(creadas[0].name.startswith("bishop-demo-"))
        self.assertFalse(creadas[0].exists())

    def test_demo_borra_la_carpeta_aunque_la_accion_falle(self):
        vistas = []

        def falla(ctx, a):
            vistas.append(ctx.raiz.parent)
            raise RuntimeError("se ha roto")

        with mock.patch.object(cli, "ejecutar", falla), self.assertRaises(RuntimeError):
            correr(cli.main, ["--demo", "--resumen"])
        self.assertEqual(len(vistas), 1)
        self.assertFalse(vistas[0].exists())

    def test_demo_sin_accion_sirve_la_demo_y_la_borra_al_terminar(self):
        vistas = []

        def servir(ctx, **kw):
            vistas.append((ctx.raiz, ctx.raiz.is_dir(), kw))
            return 0

        self.servir.side_effect = servir
        r, _, _ = correr(cli.main, ["--demo", "--no-abrir", "--puerto", "9101"])
        raiz, existia, kw = vistas[0]
        self.assertEqual(r, 0)
        self.assertTrue(existia)
        self.assertFalse(raiz.exists())
        self.assertEqual(kw, {"abrir": False, "reiniciar": False, "siempre": False, "puerto": 9101, "servicio": mock.ANY})

    def test_demo_estatico_escribe_estado_js_junto_al_codigo(self):
        self.demo_en_aqui()
        r, sal, _ = correr(cli.main, ["--demo", "--estatico"])
        self.assertEqual(r, 0)
        self.assertTrue(sal.startswith("estado.js escrito: "))
        self.assertIn("window.BISHOP_ESTADO = ", (self.aqui / "estado.js").read_text(encoding="utf-8"))

    def test_demo_no_lee_la_configuracion_de_la_maquina(self):
        escribir(self.aqui, "bishop.json", "{no es json")
        self.parchear(mock.patch.object(config, "AQUI", self.aqui))
        r, sal, err = correr(cli.main, ["--demo", "--resumen"])
        self.assertEqual((r, err), (0, ""))
        self.assertTrue(sal.startswith("🤖 BISHOP"))

    def test_demo_no_se_combina_con_rutas_propias(self):
        creadas = []
        with mock.patch.object(cli.tempfile, "mkdtemp", lambda *a, **k: creadas.append(1)):
            for opcion in ("--raiz", "--datos"):
                with self.subTest(opcion=opcion):
                    r, sal, err = correr(cli.main, ["--demo", opcion, "algo", "--resumen"])
                    self.assertEqual((r, sal), (2, ""))
                    self.assertIn("No puedo arrancar: --demo", err)
                    self.assertIn("--raiz ni --datos", err)
        self.assertEqual(creadas, [])
        self.servir.assert_not_called()

    def test_demo_ignora_las_variables_de_rutas_del_entorno(self):
        otra = carpeta_temporal(self)
        self.parchear(mock.patch.dict(os.environ, {config.ENV_RAIZ: str(otra), config.ENV_DATOS: str(otra)}))
        r, sal, err = correr(cli.main, ["--demo", "--json"])
        self.assertEqual((r, err), (0, ""))
        self.assertIn("Proyecto Faro", sal)
        self.assertEqual(list(otra.iterdir()), [])

    def test_rutas_por_opcion(self):
        raiz, datos = self.bovedas_demo()
        self.aislar({"bovedas": BOVEDAS_DEMO})
        r, sal, err = correr(cli.main, ["--raiz", str(raiz), "--datos", str(datos), "--resumen"])
        self.assertEqual((r, err), (0, ""))
        self.assertIn("📁 Proyecto Faro", sal)

    def test_rutas_por_entorno_y_las_opciones_ganan(self):
        raiz, datos = self.bovedas_demo()
        otra = carpeta_temporal(self)
        self.aislar({"bovedas": BOVEDAS_DEMO}, BISHOP_RAIZ=str(raiz), BISHOP_DATOS=str(datos))
        _, sal, _ = correr(cli.main, ["--diagnostico"])
        self.assertIn("Raíz de las bóvedas: %s" % raiz, sal.splitlines())
        self.assertIn("Datos propios: %s" % datos, sal.splitlines())
        _, sal, _ = correr(cli.main, ["--diagnostico", "--raiz", str(otra)])
        self.assertIn("Raíz de las bóvedas: %s" % otra, sal.splitlines())
        self.assertIn("Datos propios: %s" % datos, sal.splitlines())

    def test_sin_rutas_las_bovedas_son_la_carpeta_superior_y_los_datos_van_junto_al_codigo(self):
        self.aislar()
        _, sal, _ = correr(cli.main, ["--diagnostico"])
        self.assertIn("Raíz de las bóvedas: %s" % self.aqui.parent, sal.splitlines())
        self.assertIn("Datos propios: %s" % (self.aqui / "datos"), sal.splitlines())

    def test_el_registro_antiguo_se_migra_a_la_carpeta_de_datos(self):
        raiz, _ = self.bovedas_demo()
        nuevos = carpeta_temporal(self) / "datos"
        self.aislar({"bovedas": BOVEDAS_DEMO})
        antiguo = escribir(self.aqui, config.REGISTRO, '{"accion": "decision", "id": "x"}\n')
        r, _, _ = correr(cli.main, ["--raiz", str(raiz), "--datos", str(nuevos), "--resumen"])
        self.assertEqual(r, 0)
        self.assertEqual((nuevos / config.REGISTRO).read_bytes(), antiguo.read_bytes())

    def test_configuracion_rota_no_arranca(self):
        for contenido, mensaje in (("{no es json", "bishop.json no es un JSON válido"),
                                   ("[]", "bishop.json debe contener un objeto JSON")):
            with self.subTest(contenido=contenido):
                escribir(self.aqui, "bishop.json", contenido)
                with mock.patch.object(config, "AQUI", self.aqui):
                    r, sal, err = correr(cli.main, ["--resumen"])
                self.assertEqual((r, sal), (2, ""))
                self.assertTrue(err.startswith("No puedo arrancar: " + mensaje), err)
        self.servir.assert_not_called()

    def test_sin_accion_arranca_el_servidor_con_el_contexto_real(self):
        raiz, datos = self.bovedas_demo()
        self.aislar({"bovedas": BOVEDAS_DEMO}, BISHOP_RAIZ=str(raiz), BISHOP_DATOS=str(datos))
        r, _, _ = correr(cli.main, ["--no-abrir", "--siempre"])
        self.assertEqual(r, 0)
        (ctx,), kw = self.servir.call_args
        self.assertEqual((ctx.raiz, ctx.datos, ctx.aqui), (raiz, datos, self.aqui))
        self.assertEqual(kw, {"abrir": False, "reiniciar": False, "siempre": True, "puerto": None, "servicio": mock.ANY})


class TestComoPrograma(unittest.TestCase):
    """`python -m bishop`, tal como lo usan los lanzadores."""

    def correr(self, *argv):
        env = dict(os.environ, PYTHONIOENCODING="utf-8")
        p = subprocess.run([sys.executable, "-m", "bishop"] + list(argv), cwd=str(RAIZ_REPO), env=env,
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=120)
        return p.returncode, p.stdout.decode("utf-8").replace("\r\n", "\n"), p.stderr.decode("utf-8").replace("\r\n", "\n")

    def test_version(self):
        self.assertEqual(self.correr("--version")[:2], (0, "BISHOP %s\n" % __version__))

    def test_resumen_de_la_demo(self):
        codigo, sal, err = self.correr("--demo", "--resumen")
        self.assertEqual((codigo, err), (0, ""))
        self.assertTrue(sal.startswith("🤖 BISHOP · BISHOP · "))
        self.assertIn("📁 Proyecto Faro", sal)

    def test_json_de_la_demo(self):
        codigo, sal, _ = self.correr("--demo", "--json")
        self.assertEqual(codigo, 0)
        self.assertEqual(len(json.loads(sal)["tareas"]), TAREAS_DEMO)

    def test_diagnostico_de_la_demo(self):
        codigo, sal, _ = self.correr("--demo", "--diagnostico")
        self.assertEqual(codigo, 0)
        self.assertIn("Gmail: conectado", sal.splitlines())

    def test_una_opcion_desconocida_termina_con_2(self):
        codigo, sal, err = self.correr("--nada")
        self.assertEqual((codigo, sal), (2, ""))
        self.assertIn("--nada", err)


if __name__ == "__main__":
    unittest.main()
