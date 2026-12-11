"""Cierre del día: preguntas, nota en la bóveda, ánimo en estado.json y el diálogo por Telegram."""
import unittest
from datetime import datetime

from bishop import datos, diario, panel, telegram

from .ayuda import Reloj, ServidorPrueba, contexto_vacio
from .test_telegram import CHAT, TOKEN, TelegramFalso


class Base(unittest.TestCase):
    def setUp(self):
        self.ctx = contexto_vacio(self, hoy=None, telegram={"activo": True, "chat_ids": [CHAT]})
        self.reloj = Reloj(self.ctx, datetime(2026, 12, 11, 20, 0, 0))
        self.kb = self.ctx.raiz / self.ctx.conf["conocimiento"]
        self.kb.mkdir(parents=True, exist_ok=True)


class TestDiario(Base):
    def test_preguntas_por_defecto_y_configurables(self):
        self.assertEqual(len(diario.preguntas(self.ctx)), 5)
        self.ctx.conf["diario"] = {"preguntas": " ¿Qué tal? | | ¿Y mañana? "}
        self.assertEqual(diario.preguntas(self.ctx), ["¿Qué tal?", "¿Y mañana?"])

    def test_guardar_escribe_la_nota_y_el_animo(self):
        r = diario.guardar(self.ctx, ["Terminé la fase", "", "Madrugar"], 4)
        self.assertTrue(r["hecho"])
        self.assertEqual(r["nota"], self.ctx.conf["conocimiento"] + "/personal/diario/2026-12-11.md")
        texto = (self.kb / "personal" / "diario" / "2026-12-11.md").read_text(encoding="utf-8")
        self.assertIn("animo: 4", texto)
        self.assertIn("## ¿Qué ha ido bien hoy?\n\nTerminé la fase", texto)
        self.assertIn("## ¿De qué estás agradecido?\n\n—", texto)
        self.assertEqual(datos.cargar(self.ctx)["animo"], {"2026-12-11": 4})
        m = panel.modelo(self.ctx)["diario"]
        self.assertEqual((m["hecho"], m["animo"], m["semana"][-1]), (True, 4, {"fecha": "2026-12-11", "animo": 4}))

    def test_errores(self):
        for resp, animo in (([], 0), ([], 6), ([], True), ("texto", 3), ([1], 3), (["x"] * 6, 3), (["x" * 1001], 3)):
            with self.assertRaises(ValueError, msg=repr((resp, animo))):
                diario.guardar(self.ctx, resp, animo)

    def test_ruta(self):
        s = ServidorPrueba(self, self.ctx)
        r = s.post("/api/diario", {"respuestas": ["Bien"], "animo": 3})
        self.assertEqual((r.codigo, r.json()["panel"]["diario"]["animo"]), (200, 3))
        self.assertEqual(s.post("/api/diario", {"respuestas": [], "animo": 9}).codigo, 400)


class TestTelegram(Base):
    def setUp(self):
        super().setUp()
        self.ctx.conf["diario"] = {"preguntas": "¿Bien?|¿Mal?"}
        self.tg = TelegramFalso(self)
        self.reloj_mono = [0.0]
        self.bot = telegram.Bot(self.ctx, TOKEN, api=self.tg.url, salida=[].append, pausa=0.02, esperas=(0.02,),
                                mono=lambda: self.reloj_mono[0])
        self.addCleanup(self.bot.parar)

    def test_a_la_hora_pregunta_una_vez_y_guarda(self):
        self.bot._preguntar_cierre()
        self.assertEqual(self.tg.enviados, [])                       # antes de las 21:30
        self.reloj.cuando = datetime(2026, 12, 11, 21, 31, 0)
        self.bot._preguntar_cierre()
        self.bot._preguntar_cierre()
        self.assertEqual(len(self.tg.enviados), 1)
        self.assertTrue(self.tg.enviados[0]["text"].endswith("¿Bien?"))
        self.assertEqual(self.bot.atender(CHAT, "Todo"), "¿Mal?")
        self.assertIn("ánimo", self.bot.atender(CHAT, "-"))
        self.assertEqual(self.bot.atender(CHAT, "siete"), "Dime un número del 1 al 5.")
        self.assertIn("ánimo 5", self.bot.atender(CHAT, "5"))
        self.assertEqual(datos.cargar(self.ctx)["animo"], {"2026-12-11": 5})
        self.assertIn("Soy BISHOP", self.bot.atender(CHAT, "hola"))  # el cierre ya terminó

    def test_si_no_contestas_en_media_hora_se_abandona(self):
        self.assertIn("¿Bien?", self.bot.atender(CHAT, "/cierre"))
        self.reloj_mono[0] = diario.ESPERA_MAX + 1
        self.bot._preguntar_cierre()
        self.assertIn("Soy BISHOP", self.bot.atender(CHAT, "hola"))
        self.assertNotIn("animo", datos.cargar(self.ctx))

    def test_los_comandos_siguen_funcionando_durante_el_cierre(self):
        self.bot.atender(CHAT, "/cierre")
        self.assertNotIn("¿Mal?", self.bot.atender(CHAT, "/ahora"))
        self.assertEqual(self.bot.atender(CHAT, "Bien"), "¿Mal?")


class TestCruce(Base):
    def test_hace_falta_un_minimo_de_dias(self):
        d = datos.cargar(self.ctx)
        d["animo"] = {"2026-12-%02d" % i: 3 for i in range(1, 11)}
        datos.guardar(self.ctx, d)
        c = panel.modelo(self.ctx)["diario"]["cruce"]
        self.assertEqual((c["dias"], c["minimo"], c["habitos"]), (10, 14, []))

    def test_animo_con_y_sin_cada_habito(self):
        d = datos.cargar(self.ctx)
        dias = ["2026-11-%02d" % i for i in range(20, 31)] + ["2026-12-%02d" % i for i in range(1, 6)]   # 16 días
        d["animo"] = {f: (5 if i % 2 == 0 else 2) for i, f in enumerate(dias)}
        entreno = next(h for h in d["habitos"] if h.get("entreno"))
        entreno["dias"] = [f for i, f in enumerate(dias) if i % 2 == 0]
        datos.guardar(self.ctx, d)
        c = panel.modelo(self.ctx)["diario"]["cruce"]
        e = next(h for h in c["habitos"] if h["id"] == entreno["id"])
        self.assertEqual((c["dias"], e["con"], e["sin"], e["dias_con"]), (16, 5.0, 2.0, 8))
