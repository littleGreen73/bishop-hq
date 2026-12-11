"""Rueda de equilibrio: autoevaluación de 1 a 10 por área en la revisión semanal, con su histórico."""
import unittest
from datetime import datetime

from bishop import datos, panel

from .ayuda import Reloj, ServidorPrueba, contexto_vacio


class TestEquilibrio(unittest.TestCase):
    def setUp(self):
        self.ctx = contexto_vacio(self, hoy=None)
        self.reloj = Reloj(self.ctx, datetime(2026, 12, 11, 10, 0, 0))

    def test_vacio(self):
        e = panel.modelo(self.ctx)["equilibrio"]
        self.assertEqual((e["semana"], e["actual"], e["anterior"], e["historico"]), ("2026-W50", {}, {}, []))
        self.assertNotIn("finanzas", e["areas"])

    def test_guardar_historico_y_anterior(self):
        datos.equilibrio_guardar(self.ctx, {"trabajo": 8, "salud": 5})
        self.reloj.avanzar(days=7)
        e = datos.equilibrio_guardar(self.ctx, {"trabajo": 6, "salud": 7, "estudio": 9})
        self.assertEqual(e["anterior"], {"trabajo": 8, "salud": 5})
        self.assertEqual(e["historico"], [{"semana": "2026-W50", "media": 6.5}, {"semana": "2026-W51", "media": 7.3}])
        e = datos.equilibrio_guardar(self.ctx, {})
        self.assertEqual((e["actual"], len(e["historico"])), ({}, 1))

    def test_errores(self):
        for malo in ({"finanzas": 5}, {"trabajo": 0}, {"trabajo": 11}, {"trabajo": 5.5}, {"trabajo": True}, {"otra": 3}, [1]):
            with self.assertRaises(ValueError, msg=repr(malo)):
                datos.equilibrio_guardar(self.ctx, malo)

    def test_editado_a_mano(self):
        d = datos.cargar(self.ctx)
        d["equilibrio"] = {"2026-W49": {"trabajo": 15, "finanzas": 3, "salud": "x"}, "malo": {"trabajo": 3}, "2026-W48": {}}
        datos.guardar(self.ctx, d)
        self.assertEqual(panel.modelo(self.ctx)["equilibrio"]["historico"], [{"semana": "2026-W49", "media": 10.0}])

    def test_ruta(self):
        s = ServidorPrueba(self, self.ctx)
        r = s.post("/api/semana/equilibrio", {"puntos": {"personal": 4}})
        self.assertEqual((r.codigo, r.json()["panel"]["equilibrio"]["actual"]), (200, {"personal": 4}))
        self.assertEqual(s.post("/api/semana/equilibrio", {"puntos": {"personal": 40}}).codigo, 400)
