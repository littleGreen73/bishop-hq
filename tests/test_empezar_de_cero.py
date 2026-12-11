"""Empezar de cero: oculta lo vencido sin tocar las notas ni borrar nada, y se puede deshacer."""
import unittest
from datetime import datetime

from bishop import datos, panel

from .ayuda import Reloj, ServidorPrueba, contexto_vacio


class TestEmpezarDeCero(unittest.TestCase):
    def setUp(self):
        self.ctx = contexto_vacio(self, hoy=None)
        self.reloj = Reloj(self.ctx, datetime(2026, 12, 11, 10, 0, 0))
        self.nota = self.ctx.raiz / "Proy-vault" / "t.md"
        self.texto = "- [ ] Vieja 📅 2026-10-01\n- [ ] De hoy 📅 2026-12-11\n- [ ] Futura 📅 2026-12-20\n"
        self.nota.write_text(self.texto, encoding="utf-8")
        datos.tarea_nueva(self.ctx, "Propia vencida", due="2026-11-30")

    def xs(self):
        return sorted(t["x"] for t in panel.modelo(self.ctx, True)["tareas"])

    def test_oculta_lo_vencido_sin_tocar_la_nota_y_deshace(self):
        self.assertEqual(self.xs(), ["De hoy", "Futura", "Propia vencida", "Vieja"])
        datos.empezar_de_cero(self.ctx)
        self.assertEqual(self.xs(), ["De hoy", "Futura"])
        self.assertEqual(panel.modelo(self.ctx, True)["empezar_de_cero"], {"fecha": "2026-12-11", "ocultas": 2})
        self.assertEqual(self.nota.read_text(encoding="utf-8"), self.texto)
        self.assertEqual(len(datos.cargar(self.ctx)["tareas"]), 1)
        self.reloj.avanzar(days=3)                      # lo de hoy que se quede sin hacer sí sale como vencida
        self.assertIn("De hoy", self.xs())
        datos.empezar_de_cero(self.ctx, deshacer=True)
        self.assertEqual(self.xs(), ["De hoy", "Futura", "Propia vencida", "Vieja"])
        self.assertEqual(panel.modelo(self.ctx, True)["empezar_de_cero"], {"fecha": "", "ocultas": 0})

    def test_ruta(self):
        s = ServidorPrueba(self, self.ctx)
        self.assertEqual(s.post("/api/empezar-de-cero", {}).json()["corte"], "2026-12-11")
        self.assertEqual(s.post("/api/empezar-de-cero", {"deshacer": True}).json()["corte"], "")
        self.assertEqual(s.post("/api/empezar-de-cero", {"deshacer": "sí"}).codigo, 400)
