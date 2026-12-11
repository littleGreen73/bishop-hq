"""Enrutador de IA (Fase 4): cadena con respaldo, agotados, reserva de Claude, registro de uso SQLite, CLI de Codex y Antigravity,
avisos y /uso por Telegram. Ningún CLI real: «programas falsos» de Python y _llamar sustituido."""
import json
import subprocess
import unittest
from datetime import datetime
from unittest import mock

from bishop import config, enrutador, ia, panel, telegram

from .ayuda import Reloj, ServidorPrueba, contexto_vacio, programa_falso, instantanea
from .test_telegram import CHAT, TOKEN, TelegramFalso

ECO = r'''
import os, sys
entrada = sys.stdin.buffer.read().decode("utf-8") if not sys.stdin.isatty() else ""
sys.stdout.buffer.write(("args=%s|cwd=%s|stdin=%s" % (" ".join(sys.argv[1:]), os.path.basename(os.getcwd()), entrada)).encode("utf-8"))
'''
LIMITE_CODEX = r'''
import sys
sys.stderr.write("progreso...\nERROR: You've hit your usage limit. Try again at 3:40 PM.\n")
sys.exit(1)
'''
LIMITE_CLAUDE = r'''
import sys
sys.stdout.write("Claude AI usage limit reached|1767225600")
sys.exit(1)
'''
FALLA = r'''
import sys
sys.stderr.write("algo se rompió")
sys.exit(2)
'''


class Base(unittest.TestCase):
    def setUp(self):
        self.ctx = contexto_vacio(self, hoy=None, claude={"activo": True}, codex={"activo": True}, antigravity={"activo": True},
                                  ollama={"activo": True, "url": "http://127.0.0.1:9", "modelo": "m"},
                                  telegram={"activo": True, "chat_ids": [CHAT]})
        self.ctx.conf = config.fusionar(config.CONF_DEF, self.ctx.conf)
        self.reloj = Reloj(self.ctx, datetime(2026, 12, 11, 10, 0, 0))
        self.respuestas = {}
        self.llamadas = []
        p = mock.patch.object(enrutador, "_llamar", side_effect=self._llamar)
        p.start()
        self.addCleanup(p.stop)
        q = mock.patch.object(enrutador, "listo", side_effect=lambda ctx, prov: self.listos.get(prov, True))
        q.start()
        self.addCleanup(q.stop)
        self.listos = {}

    def _llamar(self, ctx, p, prompt, boveda=None):
        self.llamadas.append(p)
        r = self.respuestas.get(p, "respuesta de %s" % p)
        if isinstance(r, Exception):
            raise r
        return r


class TestCadena(Base):
    def test_responde_el_primero_de_la_cadena(self):
        r = enrutador.preguntar(self.ctx, "hola")
        self.assertEqual((r["proveedor"], r["nombre"], r["text"], r["motivo"], r["saltados"]),
                         ("claude", "Claude", "respuesta de claude", "", []))

    def test_si_claude_se_agota_pasa_a_chatgpt_lo_marca_y_lo_dice(self):
        self.respuestas["claude"] = ia.Agotado("Claude: límite", datetime(2026, 12, 11, 15, 40))
        r = enrutador.preguntar(self.ctx, "hola")
        self.assertEqual(r["proveedor"], "chatgpt")
        self.assertEqual(r["motivo"], "↪ Claude se acaba de agotar; vuelve a las 15:40 → responde ChatGPT")
        self.llamadas.clear()
        r = enrutador.preguntar(self.ctx, "otra")
        self.assertEqual(self.llamadas, ["chatgpt"])
        self.assertEqual(r["saltados"], [{"proveedor": "claude", "motivo": "agotado hasta las 15:40"}])
        self.reloj.cuando = datetime(2026, 12, 11, 15, 41)
        self.respuestas.pop("claude")
        self.assertEqual(enrutador.preguntar(self.ctx, "ya")["proveedor"], "claude")

    def test_sin_hora_de_reinicio_espera_una_hora_y_antigravity_hasta_manana(self):
        self.respuestas["claude"] = ia.Agotado("x")
        self.respuestas["chatgpt"] = RuntimeError("caído")
        self.respuestas["antigravity"] = ia.Agotado("y")
        r = enrutador.preguntar(self.ctx, "hola")
        self.assertEqual(r["proveedor"], "ollama")
        u = {x["id"]: x for x in enrutador.uso(self.ctx)["proveedores"]}
        self.assertEqual(u["claude"]["agotado_hasta"], "2026-12-11T11:00:00")
        self.assertEqual(u["antigravity"]["agotado_hasta"], "2026-12-12T00:05:00")
        self.assertEqual(u["chatgpt"]["agotado_hasta"], "")
        self.assertEqual(u["chatgpt"]["ultimo_error"], "caído")

    def test_lo_no_conectado_se_salta(self):
        self.listos = {"claude": False, "chatgpt": False}
        r = enrutador.preguntar(self.ctx, "hola")
        self.assertEqual(r["proveedor"], "antigravity")
        self.assertEqual(r["motivo"], "↪ ChatGPT no está conectado → responde Antigravity")

    def test_si_nadie_responde_lo_resume(self):
        for p in enrutador.PROVEEDORES:
            self.respuestas[p] = RuntimeError("no")
        with self.assertRaisesRegex(RuntimeError, "Ningún proveedor de IA ha respondido: Claude falló: no · ChatGPT falló: no"):
            enrutador.preguntar(self.ctx, "hola")

    def test_ollama_va_siempre_el_ultimo_y_la_cadena_se_respeta(self):
        self.ctx.conf["ia"]["cadena"] = ["ollama", "antigravity", "antigravity", "nada"]
        self.respuestas["antigravity"] = RuntimeError("no")
        enrutador.preguntar(self.ctx, "hola")
        self.assertEqual(self.llamadas, ["antigravity", "ollama"])
        self.assertEqual(enrutador.uso(self.ctx)["cadena"], ["antigravity", "ollama"])

    def test_rapido_prueba_antes_ollama(self):
        self.assertEqual(enrutador.preguntar(self.ctx, "hola", "rapido")["proveedor"], "ollama")

    def test_un_proveedor_concreto_no_salta_y_da_su_propio_error(self):
        self.respuestas["chatgpt"] = ia.MotorApagado("apagado")
        with self.assertRaises(ia.MotorApagado):
            enrutador.preguntar(self.ctx, "hola", proveedor="chatgpt")
        self.assertEqual(self.llamadas, ["chatgpt"])
        self.respuestas["chatgpt"] = subprocess.TimeoutExpired("codex", 1)
        with self.assertRaises(subprocess.TimeoutExpired):
            enrutador.preguntar(self.ctx, "hola", proveedor="chatgpt")

    def test_valida_lo_que_recibe(self):
        for args, msg in ((("",), "falta el texto"), (("x", "otro"), "tipo debe ser"), (("x", "general", "gemini"), "proveedor debe ser")):
            with self.subTest(args=args), self.assertRaisesRegex(ValueError, msg):
                enrutador.preguntar(self.ctx, *args)


class TestReserva(Base):
    def gastar(self, n):
        for _ in range(n):
            enrutador.anotar(self.ctx, "claude", "general", True, 1)

    def test_a_partir_de_la_reserva_claude_solo_atiende_codigo_y_documentos(self):
        self.ctx.conf["ia"]["claude_llamadas"] = 10
        self.gastar(8)
        r = enrutador.preguntar(self.ctx, "hola")
        self.assertEqual(r["proveedor"], "chatgpt")
        self.assertEqual(r["saltados"][0]["motivo"], "reservado para código y documentos (80 % usado)")
        self.assertEqual(enrutador.preguntar(self.ctx, "arregla esto", "codigo")["proveedor"], "claude")

    def test_la_ventana_es_de_cinco_horas(self):
        self.ctx.conf["ia"]["claude_llamadas"] = 10
        self.gastar(9)
        self.reloj.cuando = datetime(2026, 12, 11, 15, 0, 1)
        self.assertEqual(enrutador.preguntar(self.ctx, "hola")["proveedor"], "claude")

    def test_uso_cuenta_hoy_y_las_ultimas_cinco_horas(self):
        self.gastar(4)
        u = {x["id"]: x for x in enrutador.uso(self.ctx)["proveedores"]}
        self.assertEqual((u["claude"]["hoy"], u["claude"]["ultimas_5h"], u["claude"]["uso_pct"], u["claude"]["reserva"]), (4, 4, 10, 80))

    def test_leer_el_uso_sin_registro_no_crea_nada(self):
        antes = instantanea(self.ctx.datos)
        enrutador.uso(self.ctx)
        panel.modelo(self.ctx)
        self.assertEqual(instantanea(self.ctx.datos), antes)


class TestLimites(unittest.TestCase):
    AHORA = datetime(2026, 12, 11, 10, 0)

    def test_hora_de_reinicio(self):
        casos = {"resets 3pm": datetime(2026, 12, 11, 15, 0), "Try again at 3:40 PM.": datetime(2026, 12, 11, 15, 40),
                 "limit reached · resets at 09:30": datetime(2026, 12, 12, 9, 30), "usage limit": None, "resets 25:00": None}
        for texto, esperado in casos.items():
            with self.subTest(texto):
                self.assertEqual(ia.hora_de_reinicio(texto, self.AHORA), esperado)
        self.assertEqual(ia.hora_de_reinicio("limit|1767225600", self.AHORA), datetime.fromtimestamp(1767225600))

    def test_que_cuenta_como_limite(self):
        for t in ("You've hit your usage limit", "429 Too Many Requests", "RESOURCE_EXHAUSTED", "quota exceeded"):
            self.assertTrue(ia.es_limite(t), t)
        self.assertFalse(ia.es_limite("todo bien"))


class TestCli(unittest.TestCase):
    def ctx(self, clave, codigo, **extra):
        k = dict({"activo": True, "comando": programa_falso(self, codigo)}, **extra)
        c = contexto_vacio(self, **{clave: k})
        c.conf = config.fusionar(config.CONF_DEF, c.conf)
        (c.raiz / "Knowledge-vault").mkdir()
        return c

    def test_codex_exec_en_solo_lectura_con_el_prompt_por_stdin(self):
        r = ia.preguntar_codex(self.ctx("codex", ECO, modelo="gpt-5"), "¿qué toca?")
        self.assertEqual(r, "args=exec --skip-git-repo-check --sandbox read-only -m gpt-5 -|cwd=Knowledge-vault|stdin=¿qué toca?")

    def test_antigravity_con_p_y_el_prompt_como_argumento(self):
        r = ia.preguntar_antigravity(self.ctx("antigravity", ECO), "hola")
        self.assertTrue(r.startswith("args=-p hola|cwd=Knowledge-vault"), r)
        with self.assertRaisesRegex(ValueError, "demasiado larga"):
            ia.preguntar_antigravity(self.ctx("antigravity", ECO), "x" * (ia.MAX_ARGUMENTO + 1))

    def test_el_aviso_de_limite_de_codex_es_agotado_con_su_hora(self):
        c = self.ctx("codex", LIMITE_CODEX)
        c.reloj = lambda: datetime(2026, 12, 11, 10, 0)
        with self.assertRaises(ia.Agotado) as e:
            ia.preguntar_codex(c, "hola")
        self.assertEqual(e.exception.hasta, datetime(2026, 12, 11, 15, 40))

    def test_el_aviso_de_limite_de_claude_es_agotado(self):
        c = contexto_vacio(self, claude={"activo": True, "comando": programa_falso(self, LIMITE_CLAUDE), "carpeta": ""})
        c.conf = config.fusionar(config.CONF_DEF, c.conf)
        with self.assertRaises(ia.Agotado) as e:
            ia.preguntar_claude(c, "hola")
        self.assertEqual(e.exception.hasta, datetime.fromtimestamp(1767225600))

    def test_un_fallo_normal_cuenta_lo_que_dijo(self):
        with self.assertRaisesRegex(RuntimeError, "algo se rompió"):
            ia.preguntar_codex(self.ctx("codex", FALLA), "hola")

    def test_apagado_o_sin_comando(self):
        c = contexto_vacio(self)
        c.conf = config.fusionar(config.CONF_DEF, c.conf)
        with self.assertRaisesRegex(ia.MotorApagado, "codex.activo"):
            ia.preguntar_codex(c, "hola")
        c.conf["antigravity"] = {"activo": True, "comando": "no-existe-este-agy"}
        sin_rutas = dict(ia.CLIS, antigravity=dict(ia.CLIS["antigravity"], rutas=(".local/bin/agy",)))   # no depende de lo instalado
        with mock.patch.object(ia.Path, "home", return_value=c.raiz), mock.patch.dict(ia.CLIS, sin_rutas):
            with self.assertRaisesRegex(ia.MotorApagado, "No encuentro el comando agy"):
                ia.preguntar_antigravity(c, "hola")
            self.assertFalse(ia.cli_listo(c, "antigravity"))

    def test_rutas_habituales_de_windows_y_mac(self):
        c = contexto_vacio(self)
        cand = c.raiz / "AppData" / "Local" / "agy" / "bin" / "agy.exe"
        cand.parent.mkdir(parents=True)
        cand.write_text("")
        with mock.patch.object(ia.shutil, "which", return_value=None), mock.patch.object(ia.Path, "home", return_value=c.raiz):
            self.assertEqual(ia.cli_cmd("antigravity", {"comando": "agy"}), [str(cand)])


class TestApiYTelegram(Base):
    def test_post_ia_y_get_uso(self):
        s = ServidorPrueba(self, self.ctx)
        r = s.post("/api/ia", {"prompt": "hola", "tipo": "codigo"})
        self.assertEqual((r.codigo, r.json()["proveedor"]), (200, "claude"))
        self.assertEqual(s.post("/api/ia", {"prompt": "hola", "tipo": 3}).codigo, 400)
        self.assertEqual(s.post("/api/ia", {}).codigo, 400)
        u = s.get("/api/uso").json()
        self.assertEqual({x["id"]: x["hoy"] for x in u["proveedores"]}["claude"], 1)
        self.assertEqual(s.post("/api/claude", {"prompt": "hola"}).json(), {"text": "respuesta de claude"})

    def test_el_panel_ensena_chatgpt_y_antigravity_y_el_uso_de_claude(self):
        self.respuestas["claude"] = ia.Agotado("x", datetime(2026, 12, 11, 12, 0))
        enrutador.preguntar(self.ctx, "hola")
        m = {x[0]: x for x in panel.modelo(self.ctx)["motores"]}
        self.assertEqual(m["Claude"][1], "agotado hasta 12:00")
        self.assertIn("% de 5 h", m["Claude"][2])
        self.assertEqual(m["ChatGPT"][:3], ["ChatGPT", "listo", "codex exec · 1 hoy"])
        self.assertEqual(m["Antigravity"][1], "listo")

    def test_telegram_avisa_una_vez_al_agotarse_y_responde_a_uso(self):
        tg = TelegramFalso(self)
        bot = telegram.Bot(self.ctx, TOKEN, api=tg.url, salida=lambda *_: None, pausa=0.02, esperas=(0.02,))
        self.addCleanup(bot.parar)
        self.respuestas["claude"] = ia.Agotado("x", datetime(2026, 12, 11, 15, 40))
        enrutador.preguntar(self.ctx, "hola")
        bot._avisar_agotados()
        bot._avisar_agotados()
        self.assertEqual(tg.enviados, [{"chat_id": CHAT, "text": "Claude se ha agotado; vuelve a las 15:40. Mientras, respondo con el "
                                                                 "siguiente de la cadena."}])
        texto = bot.atender(CHAT, "/uso")
        self.assertIn("Claude: agotado hasta 15:40", texto)
        self.assertIn("cadena: Claude → ChatGPT → Antigravity → Ollama", texto)
        self.assertIn("/uso", bot.atender(CHAT, "hola"))


class TestEditor(unittest.TestCase):
    def test_la_cadena_se_valida_y_se_limpia(self):
        v = config._validar_valor_editor
        self.assertEqual(v("ia.cadena", [" Claude", "ollama", "claude"]), ["claude", "ollama"])
        for malo in (["gemini"], [], "claude", [3]):
            with self.subTest(malo=malo), self.assertRaises(ValueError):
                v("ia.cadena", malo)
        self.assertEqual(v("ia.reserva_claude", 90), 90)
        for ruta, valor in (("ia.reserva_claude", 40), ("ia.claude_llamadas", 0), ("codex.segundos", 0)):
            with self.subTest(ruta=ruta), self.assertRaises(ValueError):
                v(ruta, valor)
        self.assertEqual(v("antigravity.modelo", " gemini-flash "), "gemini-flash")


if __name__ == "__main__":
    unittest.main()
