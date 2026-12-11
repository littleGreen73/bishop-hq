"""Foco de la semana (método NorthPlanner): hasta 3 frases por semana ISO; la semana siguiente sale como «anterior»."""
import unittest
from datetime import datetime

from bishop import datos, panel

from .ayuda import Reloj, ServidorPrueba, contexto_vacio


class TestFocoSemana(unittest.TestCase):
    def setUp(self):
        self.ctx = contexto_vacio(self, hoy=None)
        self.reloj = Reloj(self.ctx, datetime(2026, 12, 11, 10, 0, 0))      # viernes de la semana 50

    def test_sin_fijar(self):
        self.assertEqual(panel.modelo(self.ctx)["foco_semana"], {"semana": "2026-W50", "items": [], "anterior": []})

    def test_guardar_limpia_y_pasa_a_anterior_la_semana_siguiente(self):
        r = datos.foco_semana_guardar(self.ctx, ["  Cerrar   la Fase 2 ", "", "Entrenar 4 días"])
        self.assertEqual(r["items"], ["Cerrar la Fase 2", "Entrenar 4 días"])
        self.assertEqual(datos.cargar(self.ctx).get("foco_semana"), {"semana": "2026-W50", "items": ["Cerrar la Fase 2", "Entrenar 4 días"]})
        self.reloj.avanzar(days=3)              # lunes de la 51
        self.assertEqual(panel.modelo(self.ctx)["foco_semana"],
                         {"semana": "2026-W51", "items": [], "anterior": ["Cerrar la Fase 2", "Entrenar 4 días"]})
        self.reloj.avanzar(days=7)
        self.assertEqual(panel.modelo(self.ctx)["foco_semana"]["anterior"], [])

    def test_cambio_de_ano_iso(self):
        self.assertEqual(datos.semana_de(datetime(2027, 1, 1).date()), "2026-W53")

    def test_errores(self):
        for malo in (["a", "b", "c", "d"], "texto", [1], ["x" * 141]):
            with self.assertRaises(ValueError):
                datos.foco_semana_guardar(self.ctx, malo)

    def test_ruta(self):
        s = ServidorPrueba(self, self.ctx)
        r = s.post("/api/semana/foco", {"items": ["Uno"]})
        self.assertEqual((r.codigo, r.json()["panel"]["foco_semana"]["items"]), (200, ["Uno"]))
        self.assertEqual(s.post("/api/semana/foco", {"items": "Uno"}).codigo, 400)


if __name__ == "__main__":
    unittest.main()
