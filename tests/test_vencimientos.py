"""Vencimientos: alta, calendario, renovar, pasar a tarea, aviso único por Telegram y alta rápida con /vence."""
import unittest
from datetime import date, datetime

from bishop import datos, panel, telegram, vencimientos

from .ayuda import Reloj, ServidorPrueba, contexto_vacio
from .test_telegram import CHAT, TOKEN, TelegramFalso


class Base(unittest.TestCase):
    def setUp(self):
        self.ctx = contexto_vacio(self, hoy=None, telegram={"activo": True, "chat_ids": [CHAT]})
        self.reloj = Reloj(self.ctx, datetime(2026, 12, 11, 10, 0, 0))


class TestVencimientos(Base):
    def test_alta_lista_y_calendario(self):
        vencimientos.nuevo(self.ctx, "Seguro del coche", "2027-03-01", "seguro", "anual", 30, 420)
        vencimientos.nuevo(self.ctx, "ITV", "2026-12-20", "vehiculo", "anual", 15)
        vencimientos.nuevo(self.ctx, "Netflix", "2026-12-15", "suscripcion", "mensual", 5, 12.99)
        m = panel.modelo(self.ctx)
        v = m["vencimientos"]
        self.assertEqual([x["nombre"] for x in v["lista"]], ["Netflix", "ITV", "Seguro del coche"])
        self.assertEqual([(x["falta"], x["avisar"]) for x in v["lista"]], [(4, True), (9, True), (80, False)])
        self.assertEqual((v["avisar"], v["mensual"]), (2, round(12.99 + 420 / 12, 2)))
        self.assertEqual(v["lista"][2]["area"], "personal")
        self.assertEqual(v["lista"][0]["area"], "finanzas")
        self.assertIn(["Vence: ITV", "todo el día", "personal"], m["eventos"]["2026-12-20"])

    def test_errores(self):
        for malo in (dict(nombre="", fecha="2027-01-01"), dict(nombre="X", fecha=""), dict(nombre="X", fecha="2027-13-01"),
                     dict(nombre="X", fecha="2027-01-01", categoria="nada"), dict(nombre="X", fecha="2027-01-01", repeticion="diaria"),
                     dict(nombre="X", fecha="2027-01-01", aviso=400), dict(nombre="X", fecha="2027-01-01", importe=-3),
                     dict(nombre="X", fecha="2027-01-01", area="otra")):
            with self.assertRaises(ValueError, msg=repr(malo)):
                vencimientos.nuevo(self.ctx, **malo)
        with self.assertRaises(ValueError):
            vencimientos.borrar(self.ctx, "v-no")

    def test_renovar_y_a_tarea(self):
        a = vencimientos.nuevo(self.ctx, "Dominio", "2026-01-31", "suscripcion", "mensual")
        r = vencimientos.renovar(self.ctx, a["id"])
        self.assertEqual(r["fecha"], "2026-12-28")          # 31 ene → 28 feb … y sigue hasta quedar por delante de hoy
        b = vencimientos.nuevo(self.ctx, "DNI", "2027-02-01", "documento")
        t = vencimientos.a_tarea(self.ctx, b["id"])
        self.assertEqual((t["x"], t["due"], t["ar"]), ("Renovar: DNI", "2027-02-01", "personal"))
        with self.assertRaises(ValueError):
            vencimientos.a_tarea(self.ctx, b["id"])
        self.assertIsNone(vencimientos.renovar(self.ctx, b["id"]))     # sin repetición: se quita
        self.assertEqual([x["nombre"] for x in panel.modelo(self.ctx)["vencimientos"]["lista"]], ["Dominio"])

    def test_de_texto(self):
        hoy = date(2026, 12, 11)
        self.assertEqual(vencimientos.de_texto("ITV 15/03", hoy),
                         {"nombre": "ITV", "fecha": "2027-03-15", "categoria": "vehiculo", "repeticion": "anual"})
        self.assertEqual(vencimientos.de_texto("Pasaporte 20/12", hoy)["fecha"], "2026-12-20")
        self.assertEqual(vencimientos.de_texto("Seguro hogar 1/5/28", hoy)["fecha"], "2028-05-01")
        for malo in ("ITV", "ITV mañana", "ITV 31/02", ""):
            with self.assertRaises(ValueError, msg=malo):
                vencimientos.de_texto(malo, hoy)

    def test_por_el_servidor(self):
        s = ServidorPrueba(self, self.ctx)
        r = s.post("/api/vencimiento/nuevo", {"nombre": "ITV", "fecha": "2027-01-10", "categoria": "vehiculo", "repeticion": "anual"})
        self.assertEqual(r.codigo, 200)
        vid = r.json()["vencimiento"]["id"]
        self.assertEqual(s.post("/api/vencimiento/nuevo", {"nombre": "X"}).codigo, 400)
        self.assertEqual(s.post("/api/vencimiento/tarea", {"id": vid}).json()["tarea"]["x"], "Renovar: ITV")
        self.assertEqual(s.post("/api/vencimiento/renovar", {"id": vid}).json()["vencimiento"]["fecha"], "2028-01-10")
        self.assertEqual(s.post("/api/vencimiento/borrar", {"id": vid}).json()["panel"]["vencimientos"]["lista"], [])


class TestTelegram(Base):
    def setUp(self):
        super().setUp()
        self.tg = TelegramFalso(self)
        self.bot = telegram.Bot(self.ctx, TOKEN, api=self.tg.url, salida=[].append, pausa=0.02, esperas=(0.02,))
        self.addCleanup(self.bot.parar)

    def test_vence_apunta_y_lista(self):
        self.assertEqual(self.bot.atender(CHAT, "/vence"), "No vence nada en los próximos 30 días.")
        r = self.bot.atender(CHAT, "/vence ITV 20/12")
        self.assertEqual(r, "Apuntado: ITV, en 9 días (20/12/2026) (se repite: anual). Te aviso 30 días antes.")
        self.assertIn("· ITV: en 9 días", self.bot.atender(CHAT, "/vence"))
        self.assertIn("Escríbelo así", self.bot.atender(CHAT, "/vence ITV"))
        self.assertIn("/vence", telegram.AYUDA)

    def test_avisa_una_vez_por_fecha(self):
        x = vencimientos.nuevo(self.ctx, "ITV", "2026-12-20", "vehiculo", "anual", 15)
        vencimientos.nuevo(self.ctx, "Seguro", "2027-06-01", "seguro", "anual", 30)
        self.reloj.cuando = datetime(2026, 12, 11, 8, 0, 0)
        self.bot._avisar_vencimientos()
        self.assertEqual(self.tg.enviados, [])                 # antes de las 9, no
        self.reloj.cuando = datetime(2026, 12, 11, 9, 30, 0)
        self.bot._avisar_vencimientos()
        self.bot._avisar_vencimientos()
        self.assertEqual(self.tg.textos(), ["Vencimientos:\n· ITV: en 9 días (20/12/2026)\nLos tienes en el panel, en Áreas."])
        vencimientos.renovar(self.ctx, x["id"])                # nueva fecha: volverá a avisar cuando toque
        self.reloj.cuando = datetime(2027, 12, 10, 9, 30, 0)
        self.bot._avisar_vencimientos()
        self.assertEqual(len(self.tg.enviados), 2)
        self.assertIn("ITV: en 10 días (20/12/2027)", self.tg.textos()[1])


class TestLunes(Base):
    def setUp(self):
        super().setUp()
        self.tg = TelegramFalso(self)
        self.bot = telegram.Bot(self.ctx, TOKEN, api=self.tg.url, salida=[].append, pausa=0.02, esperas=(0.02,))
        self.addCleanup(self.bot.parar)

    def test_repaso_del_lunes_una_vez(self):
        from bishop import ligeros
        ligeros.nuevo(self.ctx, "Reforma del baño", "personal")
        vencimientos.nuevo(self.ctx, "ITV", "2026-12-20", "vehiculo", "anual")
        self.reloj.cuando = datetime(2026, 12, 14, 9, 0, 0)          # lunes, el ligero lleva 3 días: aún no está estancado
        self.bot._avisar_lunes()
        self.assertEqual(self.tg.textos(), ["Repaso del lunes\n\nVence en los próximos 30 días:\n· ITV: en 6 días (20/12/2026)"])
        self.bot._avisar_lunes()
        self.assertEqual(len(self.tg.enviados), 1)
        self.reloj.cuando = datetime(2026, 12, 15, 9, 0, 0)          # martes: nada
        self.bot._avisar_lunes()
        self.reloj.cuando = datetime(2026, 12, 21, 8, 0, 0)          # lunes antes de las 9: nada
        self.bot._avisar_lunes()
        self.assertEqual(len(self.tg.enviados), 1)
        self.reloj.cuando = datetime(2026, 12, 21, 9, 30, 0)
        self.bot._avisar_lunes()
        self.assertIn("Proyectos estancados:\n· Reforma del baño (10 días sin cambios)", self.tg.textos()[1])


if __name__ == "__main__":
    unittest.main()
