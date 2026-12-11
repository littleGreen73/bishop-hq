"""Revisión trimestral: cuándo toca, qué enseña, cómo se cierra y el aviso único por Telegram."""
import unittest
from datetime import date, datetime

from bishop import datos, panel, telegram, trimestral

from .ayuda import Reloj, ServidorPrueba, contexto_vacio
from .test_telegram import CHAT, TOKEN, TelegramFalso


class Base(unittest.TestCase):
    def setUp(self):
        self.ctx = contexto_vacio(self, hoy=None, telegram={"activo": True, "chat_ids": [CHAT]})
        self.reloj = Reloj(self.ctx, datetime(2026, 12, 11, 10, 0, 0))

    def ir_a(self, dia):
        self.reloj.cuando = datetime(dia.year, dia.month, dia.day, 9, 0, 0)


class TestPeriodo(unittest.TestCase):
    def test_ventanas(self):
        casos = {date(2026, 12, 24): None, date(2026, 12, 25): (2026, 4), date(2026, 12, 31): (2026, 4),
                 date(2027, 1, 1): (2026, 4), date(2027, 1, 14): (2026, 4), date(2027, 1, 15): None,
                 date(2026, 3, 25): (2026, 1), date(2026, 4, 3): (2026, 1), date(2026, 6, 24): (2026, 2), date(2026, 9, 30): (2026, 3)}
        for dia, esperado in casos.items():
            self.assertEqual(trimestral.periodo(dia), esperado, dia)


class TestVer(Base):
    def test_no_toca(self):
        t = panel.modelo(self.ctx)["trimestral"]
        self.assertEqual(t, {"toca": False, "trimestre": "", "proxima": "2026-12-25", "ultima": None})
        with self.assertRaises(ValueError):
            trimestral.cerrar(self.ctx, "x")

    def test_toca_con_objetivos_y_equilibrio_y_se_cierra(self):
        datos.area_objetivos(self.ctx, "salud", "", [{"texto": "Entrenos", "actual": 90, "meta": 180, "unidad": "días"}])
        datos.equilibrio_guardar(self.ctx, {"trabajo": 6, "salud": 8})      # semana 50 (dentro del T4)
        self.ir_a(date(2027, 1, 5))
        datos.equilibrio_guardar(self.ctx, {"trabajo": 2})                  # semana 1 de 2027: ya no cuenta para el T4
        t = panel.modelo(self.ctx)["trimestral"]
        self.assertEqual((t["toca"], t["trimestre"], t["hasta"], t["hecha"], t["equilibrio"]), (True, "2026-T4", "2027-01-14", "", 7.0))
        self.assertEqual(t["objetivos"], [{"ar": "salud", "texto": "Entrenos", "actual": 90, "meta": 180, "unidad": "días", "pc": 50}])
        r = trimestral.cerrar(self.ctx, "  Bien el entreno ")
        self.assertEqual((r["hecha"], r["nota"], r["ultima"]), ("2027-01-05", "Bien el entreno", {"trimestre": "2026-T4", "fecha": "2027-01-05"}))
        self.ir_a(date(2027, 2, 1))
        self.assertEqual(panel.modelo(self.ctx)["trimestral"]["ultima"]["trimestre"], "2026-T4")

    def test_errores_y_ruta(self):
        self.ir_a(date(2026, 12, 28))
        for malo in (5, "x" * 2001):
            with self.assertRaises(ValueError):
                trimestral.cerrar(self.ctx, malo)
        s = ServidorPrueba(self, self.ctx)
        r = s.post("/api/trimestral", {"nota": ""})
        self.assertEqual((r.codigo, r.json()["panel"]["trimestral"]["hecha"]), (200, "2026-12-28"))


class TestAviso(Base):
    def setUp(self):
        super().setUp()
        self.tg = TelegramFalso(self)
        self.bot = telegram.Bot(self.ctx, TOKEN, api=self.tg.url, salida=[].append, pausa=0.02, esperas=(0.02,))
        self.addCleanup(self.bot.parar)

    def test_avisa_una_vez_por_trimestre(self):
        self.bot._avisar_trimestral()
        self.assertEqual(self.tg.enviados, [])
        self.ir_a(date(2026, 12, 26))
        self.bot._avisar_trimestral()
        self.bot._avisar_trimestral()
        self.assertEqual(self.tg.enviados, [{"chat_id": CHAT, "text": "Toca la revisión trimestral (2026 · trimestre 4): mira cómo van tus objetivos del año. La tienes en el panel, en Semana."}])

    def test_si_ya_esta_hecha_no_avisa(self):
        self.ir_a(date(2026, 12, 26))
        trimestral.cerrar(self.ctx, "")
        self.bot._avisar_trimestral()
        self.assertEqual(self.tg.enviados, [])
