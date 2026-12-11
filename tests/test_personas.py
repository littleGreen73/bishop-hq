"""Personas: alta, edición, registrar contacto, cumpleaños, «toca» y Telegram (/contacto, /personas y aviso diario)."""
import unittest
from datetime import datetime

from bishop import panel, personas, telegram

from .ayuda import Reloj, ServidorPrueba, contexto_vacio
from .test_telegram import CHAT, TOKEN, TelegramFalso


class Base(unittest.TestCase):
    def setUp(self):
        self.ctx = contexto_vacio(self, hoy=None, telegram={"activo": True, "chat_ids": [CHAT]})
        self.reloj = Reloj(self.ctx, datetime(2026, 12, 11, 10, 0, 0))

    def ver(self):
        return panel.modelo(self.ctx)["personas"]


class TestPersonas(Base):
    def test_alta_contacto_toca_y_cumples(self):
        ana = personas.nueva(self.ctx, "Ana López", "cliente", cumple="12-20", notas="Consultoría de IA")
        personas.nueva(self.ctx, "Javi", "club", cumple="12-11")
        self.assertEqual((ana["cada"], ana["dias"], ana["toca"], ana["cumple_en"]), (30, None, False, 9))
        v = self.ver()
        self.assertEqual([x["nombre"] for x in v["lista"]], ["Ana López", "Javi"])
        self.assertEqual(v["cumples"], [{"id": v["lista"][1]["id"], "nombre": "Javi", "en": 0},
                                        {"id": ana["id"], "nombre": "Ana López", "en": 9}])
        personas.contacto(self.ctx, ana["id"], "Café para la propuesta")
        self.reloj.avanzar(days=31)
        x = self.ver()["lista"][0]
        self.assertEqual((x["dias"], x["toca"], x["historial"]), (31, True, [{"fecha": "2026-12-11", "nota": "Café para la propuesta"}]))
        self.assertEqual(self.ver()["toca"], 1)
        personas.editar(self.ctx, ana["id"], {"cada": 0})
        self.assertFalse(self.ver()["lista"][0]["toca"])

    def test_29_de_febrero_y_errores(self):
        self.reloj.cuando = datetime(2027, 2, 20, 10, 0, 0)
        self.assertEqual(personas.nueva(self.ctx, "Bisiesto", cumple="02-29")["cumple_en"], 8)     # 2027 no es bisiesto: el 28
        for malo in (dict(nombre=""), dict(nombre="X", relacion="vecino"), dict(nombre="X", cada=400), dict(nombre="X", cumple="13-01"),
                     dict(nombre="X", cumple="2020-01-01"), dict(nombre="X", notas="x" * 1001), dict(nombre="bisiesto")):
            with self.assertRaises(ValueError, msg=repr(malo)):
                personas.nueva(self.ctx, **malo)
        p = self.ver()["lista"][0]
        with self.assertRaises(ValueError):
            personas.contacto(self.ctx, p["id"], "x" * 201)
        personas.borrar(self.ctx, p["id"])
        with self.assertRaises(ValueError):
            personas.borrar(self.ctx, p["id"])

    def test_por_el_servidor(self):
        s = ServidorPrueba(self, self.ctx)
        r = s.post("/api/persona/nueva", {"nombre": "Marta", "relacion": "empleo"})
        self.assertEqual((r.codigo, r.json()["persona"]["cada"]), (200, 14))
        pid = r.json()["persona"]["id"]
        self.assertEqual(s.post("/api/persona/editar", {"id": pid, "notas": "Recruiter de knowmad"}).json()["persona"]["notas"],
                         "Recruiter de knowmad")
        self.assertEqual(s.post("/api/persona/contacto", {"id": pid}).json()["persona"]["ultimo"], "2026-12-11")
        self.assertEqual(s.post("/api/persona/nueva", {"nombre": "marta"}).codigo, 400)
        self.assertEqual(s.post("/api/persona/borrar", {"id": pid}).json()["panel"]["personas"]["lista"], [])


class TestTelegram(Base):
    def setUp(self):
        super().setUp()
        self.tg = TelegramFalso(self)
        self.bot = telegram.Bot(self.ctx, TOKEN, api=self.tg.url, salida=[].append, pausa=0.02, esperas=(0.02,))
        self.addCleanup(self.bot.parar)

    def test_contacto_y_personas(self):
        personas.nueva(self.ctx, "Ana López", "cliente")
        personas.nueva(self.ctx, "Ana Ruiz", "club")
        personas.nueva(self.ctx, "Álvaro", "trabajo", cumple="12-11")
        self.assertIn("Hay varias: Ana López, Ana Ruiz", self.bot.atender(CHAT, "/contacto Ana"))
        self.assertEqual(self.bot.atender(CHAT, "/contacto ana ruiz quedamos el sábado"), "Apuntado: hoy has hablado con Ana Ruiz.")
        self.assertEqual(self.ver()["lista"][1]["historial"][0]["nota"], "quedamos el sábado")
        self.assertEqual(self.bot.atender(CHAT, "/contacto alvaro"), "Apuntado: hoy has hablado con Álvaro.")
        self.assertIn("No encuentro", self.bot.atender(CHAT, "/contacto Pepe"))
        self.assertIn("Escríbelo así", self.bot.atender(CHAT, "/contacto"))
        self.assertEqual(self.bot.atender(CHAT, "/personas"), "Hoy es el cumpleaños de Álvaro.")
        self.assertIn("/contacto", telegram.AYUDA)

    def test_aviso_una_vez_al_dia(self):
        p = personas.nueva(self.ctx, "Ana", "empleo")
        personas.contacto(self.ctx, p["id"])
        self.reloj.cuando = datetime(2026, 12, 30, 8, 0, 0)
        self.bot._avisar_personas()
        self.assertEqual(self.tg.enviados, [])
        self.reloj.cuando = datetime(2026, 12, 30, 9, 5, 0)
        self.bot._avisar_personas()
        self.bot._avisar_personas()
        self.assertEqual(self.tg.textos(), ["Hace tiempo que no hablas con: Ana (19 días)."])
        self.reloj.cuando = datetime(2026, 12, 31, 9, 5, 0)
        self.bot._avisar_personas()
        self.assertEqual(len(self.tg.enviados), 2)


if __name__ == "__main__":
    unittest.main()
