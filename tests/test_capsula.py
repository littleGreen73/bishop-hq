"""Cápsula del tiempo: se escribe una vez, queda sellada hasta la fecha, vive en la bóveda y el bot avisa el día que se abre."""
import unittest
from datetime import date, datetime

from bishop import capsula, datos, panel, telegram

from .ayuda import Reloj, ServidorPrueba, contexto_vacio
from .test_telegram import CHAT, OTRO, TOKEN, TelegramFalso

HOY = date(2026, 12, 11)


class Base(unittest.TestCase):
    def setUp(self):
        self.ctx = contexto_vacio(self, hoy=None, telegram={"activo": True, "chat_ids": [CHAT]})
        self.reloj = Reloj(self.ctx, datetime(2026, 12, 11, 10, 0, 0))
        self.kb = self.ctx.raiz / "Kb-vault"

    def ir_a(self, dia):
        self.reloj.cuando = datetime(dia.year, dia.month, dia.day, 9, 0, 0)

    def ver(self):
        return capsula.ver(self.ctx, datos.cargar(self.ctx))


class TestEscribir(Base):
    def test_sin_escribir_propone_el_31_de_diciembre_del_ano_que_viene(self):
        v = self.ver()
        self.assertEqual((v["estado"], v["abrir"], v["faltan"], v["puede"]), ("sin_escribir", "2027-12-31", 385, True))

    def test_fuera_de_diciembre_propone_el_31_de_diciembre_de_este_ano(self):
        self.assertEqual(capsula.abrir_por_defecto(date(2027, 3, 1)), date(2027, 12, 31))

    def test_sellar_guarda_la_nota_en_la_boveda_y_la_ficha_en_estado(self):
        r = capsula.escribir(self.ctx, "Hola, yo del futuro.\n\nOjalá hayas corrido el maratón.")
        self.assertEqual(r, {"abrir": "2027-12-31", "nota": "Kb-vault/personal/capsula-2027.md"})
        nota = (self.kb / "personal" / "capsula-2027.md").read_text(encoding="utf-8")
        self.assertTrue(nota.startswith("---\ntipo: capsula\nescrita: 2026-12-11\nabrir: 2027-12-31\n---\n"))
        self.assertIn("# Cápsula del tiempo · se abre el 31 de diciembre de 2027", nota)
        self.assertIn("Ojalá hayas corrido el maratón.", nota)
        self.assertIn("## Objetivos de entonces\n\n- **Trabajo**: Por definir (0 %)", nota)
        c = datos.cargar(self.ctx)["capsula"]
        self.assertEqual((c["nota"], c["abrir"], c["escrita"], c["avisada"]), ("personal/capsula-2027.md", "2027-12-31", "2026-12-11", False))
        self.assertEqual([o["ar"] for o in c["objetivos"]], list(datos.AREAS))

    def test_mientras_esta_sellada_el_panel_no_ve_la_carta(self):
        capsula.escribir(self.ctx, "Secreto")
        v = panel.modelo(self.ctx)["capsula"]
        self.assertEqual(v["estado"], "sellada")
        self.assertNotIn("carta", v)
        self.assertNotIn("Secreto", str(v))

    def test_una_segunda_solo_con_reescribir_y_sustituye_a_la_primera(self):
        capsula.escribir(self.ctx, "Primera")
        with self.assertRaisesRegex(ValueError, "Ya tienes una cápsula sellada hasta el 31/12/2027"):
            capsula.escribir(self.ctx, "Segunda")
        capsula.escribir(self.ctx, "Segunda", "2028-06-30", reescribir=True)
        self.assertFalse((self.kb / "personal" / "capsula-2027.md").exists())
        self.assertIn("Segunda", (self.kb / "personal" / "capsula-2028.md").read_text(encoding="utf-8"))
        self.assertEqual(datos.cargar(self.ctx)["capsula"]["abrir"], "2028-06-30")

    def test_no_pisa_una_nota_ajena_con_el_mismo_nombre(self):
        (self.kb / "personal").mkdir()
        (self.kb / "personal" / "capsula-2027.md").write_text("mía", encoding="utf-8")
        r = capsula.escribir(self.ctx, "Carta")
        self.assertEqual(r["nota"], "Kb-vault/personal/capsula-2027-2.md")
        self.assertEqual((self.kb / "personal" / "capsula-2027.md").read_text(encoding="utf-8"), "mía")

    def test_rechaza_lo_que_no_vale(self):
        for carta, abrir, msg in (("", None, "Escribe la carta"), ("  ", None, "Escribe la carta"), (3, None, "Escribe la carta"),
                                  ("x" * 20001, None, "Máximo"), ("x", "mañana", "aaaa-mm-dd"), ("x", "2026-12-11", "posterior"),
                                  ("x", "2026-02-30", "aaaa-mm-dd"), ("x", "2040-01-01", "Como mucho")):
            with self.subTest(carta=str(carta)[:10], abrir=abrir):
                with self.assertRaisesRegex(ValueError, msg):
                    capsula.escribir(self.ctx, carta, abrir)
        self.assertNotIn("capsula", datos.cargar(self.ctx))

    def test_sin_boveda_de_conocimiento_no_se_puede(self):
        self.kb.rmdir()
        self.assertFalse(self.ver()["puede"])
        with self.assertRaisesRegex(ValueError, "No encuentro la bóveda de conocimiento"):
            capsula.escribir(self.ctx, "Carta")

    def test_una_ficha_rota_en_estado_cuenta_como_sin_escribir(self):
        for malo in ("x", {"nota": "", "abrir": "2027-12-31", "escrita": "2026-12-11"}, {"nota": "a.md", "abrir": "nunca", "escrita": "2026-12-11"}):
            with self.subTest(malo=malo):
                datos.actualizar(self.ctx, lambda d: d.__setitem__("capsula", malo))
                self.assertEqual(self.ver()["estado"], "sin_escribir")


class TestAbrir(Base):
    def test_el_dia_de_apertura_sale_la_carta_y_las_metas_de_entonces(self):
        datos.actualizar(self.ctx, lambda d: d["areas"][0].update(meta="Entregar la fase 2", prog=40))
        capsula.escribir(self.ctx, "Hola, yo del futuro.")
        datos.actualizar(self.ctx, lambda d: d["areas"][0].update(meta="Otra meta", prog=90))
        self.ir_a(date(2027, 12, 30))
        self.assertEqual((self.ver()["estado"], self.ver()["faltan"]), ("sellada", 1))
        self.ir_a(date(2027, 12, 31))
        v = self.ver()
        self.assertEqual((v["estado"], v["carta"], v["faltan"]), ("abierta", "Hola, yo del futuro.", 0))
        self.assertEqual(v["entonces"][0], {"ar": "trabajo", "n": "Trabajo", "meta": "Entregar la fase 2", "prog": 40})

    def test_lee_la_nota_editada_en_obsidian_y_si_falta_usa_la_copia(self):
        capsula.escribir(self.ctx, "Original")
        p = self.kb / "personal" / "capsula-2027.md"
        p.write_text(p.read_text(encoding="utf-8").replace("Original", "Retocada en Obsidian"), encoding="utf-8")
        self.ir_a(date(2028, 1, 2))
        self.assertEqual(self.ver()["carta"], "Retocada en Obsidian")
        p.unlink()
        self.assertEqual(self.ver()["carta"], "Original")

    def test_abierta_deja_escribir_la_siguiente_sin_reescribir(self):
        capsula.escribir(self.ctx, "2027")
        self.ir_a(date(2027, 12, 31))
        capsula.escribir(self.ctx, "2028")
        self.assertTrue((self.kb / "personal" / "capsula-2027.md").exists())
        self.assertEqual(self.ver()["estado"], "sellada")
        self.assertEqual(self.ver()["abrir"], "2028-12-31")


class TestAviso(Base):
    def setUp(self):
        super().setUp()
        self.tg = TelegramFalso(self)
        self.salida = []
        self.bot = telegram.Bot(self.ctx, TOKEN, api=self.tg.url, salida=self.salida.append, pausa=0.02, esperas=(0.02,))
        self.addCleanup(self.bot.parar)

    def test_avisa_una_sola_vez_el_dia_que_se_abre_y_sin_la_carta(self):
        self.ctx.conf["telegram"]["chat_ids"] = [CHAT, OTRO]
        capsula.escribir(self.ctx, "Secreto")
        self.bot._avisar_capsula()
        self.assertEqual(self.tg.enviados, [])
        self.ir_a(date(2027, 12, 31))
        self.bot._avisar_capsula()
        self.bot._avisar_capsula()
        texto = "Hoy se abre tu cápsula del tiempo, la que escribiste el 11/12/2026. La tienes en el panel, en Inicio y en Semana."
        self.assertEqual(self.tg.enviados, [{"chat_id": CHAT, "text": texto}, {"chat_id": OTRO, "text": texto}])
        self.assertTrue(datos.cargar(self.ctx)["capsula"]["avisada"])

    def test_si_el_bot_estuvo_apagado_avisa_al_volver(self):
        capsula.escribir(self.ctx, "x")
        self.ir_a(date(2028, 1, 5))
        self.bot._avisar_capsula()
        self.assertEqual(len(self.tg.enviados), 1)

    def test_sin_chats_autorizados_espera_y_no_la_da_por_avisada(self):
        self.ctx.conf["telegram"]["chat_ids"] = []
        capsula.escribir(self.ctx, "x")
        self.ir_a(date(2027, 12, 31))
        self.bot._avisar_capsula()
        self.assertFalse(datos.cargar(self.ctx)["capsula"]["avisada"])


class TestApi(Base):
    def test_post_sella_y_el_panel_lo_refleja(self):
        s = ServidorPrueba(self, self.ctx)
        r = s.post("/api/capsula", {"carta": "Hola"})
        self.assertEqual(r.codigo, 200)
        j = r.json()
        self.assertEqual(j["capsula"]["abrir"], "2027-12-31")
        self.assertEqual(j["panel"]["capsula"]["estado"], "sellada")
        self.assertEqual(s.post("/api/capsula", {"carta": "Otra"}).codigo, 400)
        self.assertEqual(s.post("/api/capsula", {"carta": "Otra", "reescribir": "si"}).codigo, 400)
        self.assertEqual(s.post("/api/capsula", {"carta": "Otra", "reescribir": True}).codigo, 200)
        self.assertEqual(s.post("/api/capsula", {}).codigo, 400)


if __name__ == "__main__":
    unittest.main()
