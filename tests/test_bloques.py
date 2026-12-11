"""Bloques de tiempo de la vista Día: viven solo en estado.json y el que está en curso sale como «activo»."""
import unittest
from datetime import datetime

from bishop import datos, panel

from .ayuda import Reloj, ServidorPrueba, contexto_vacio


class TestBloques(unittest.TestCase):
    def setUp(self):
        self.ctx = contexto_vacio(self, hoy=None)
        self.reloj = Reloj(self.ctx, datetime(2026, 12, 11, 10, 0, 0))

    def test_vacio(self):
        self.assertEqual(panel.modelo(self.ctx)["bloques"], {"lista": [], "activo": None})

    def test_crear_y_activo(self):
        b = datos.bloque_nuevo(self.ctx, "2026-12-11", "09:30", 60, " Preparar  la demo ", "trabajo", "u-1")
        self.assertEqual((b["ini"], b["fin"], b["texto"], b["tarea"]), ("09:30", "10:30", "Preparar la demo", "u-1"))
        a = panel.modelo(self.ctx)["bloques"]["activo"]
        self.assertEqual((a["id"], a["restante"]), (b["id"], 1800))
        self.reloj.avanzar(minutes=30)
        self.assertIsNone(panel.modelo(self.ctx)["bloques"]["activo"])

    def test_solapes_y_errores(self):
        datos.bloque_nuevo(self.ctx, "2026-12-11", "11:00", 60, "Uno")
        with self.assertRaises(ValueError):
            datos.bloque_nuevo(self.ctx, "2026-12-11", "11:30", 30, "Pisa")
        datos.bloque_nuevo(self.ctx, "2026-12-11", "12:00", 30, "Justo después")
        for malo in (("", "10:00", 30, "x"), ("2026-12-11", "25:00", 30, "x"), ("2026-12-11", "10:00", 0, "x"),
                     ("2026-12-11", "23:30", 60, "x"), ("2026-12-11", "08:00", 30, "")):
            with self.assertRaises(ValueError, msg=repr(malo)):
                datos.bloque_nuevo(self.ctx, *malo)

    def test_borrar_y_ventana(self):
        b = datos.bloque_nuevo(self.ctx, "2026-12-30", "08:00", 30, "Lejos")
        self.assertEqual(panel.modelo(self.ctx)["bloques"]["lista"], [])      # fuera de los 13 días
        datos.bloque_borrar(self.ctx, b["id"])
        self.assertEqual(datos.cargar(self.ctx)["bloques"], [])
        with self.assertRaises(ValueError):
            datos.bloque_borrar(self.ctx, b["id"])

    def test_editado_a_mano(self):
        d = datos.cargar(self.ctx)
        d["bloques"] = [{"id": "b1", "fecha": "2026-12-11", "ini": "12:00", "fin": "11:00", "texto": "Al revés"},
                        {"id": "b2", "fecha": "2026-12-11", "ini": "12:00", "fin": "13:00", "texto": "Bien", "ar": "rara"}, "x"]
        datos.guardar(self.ctx, d)
        self.assertEqual([(b["id"], b["ar"]) for b in panel.modelo(self.ctx)["bloques"]["lista"]], [("b2", "personal")])

    def test_rutas(self):
        s = ServidorPrueba(self, self.ctx)
        r = s.post("/api/bloque/nuevo", {"fecha": "2026-12-11", "ini": "16:00", "minutos": 45, "texto": "Leer", "area": "estudio"})
        self.assertEqual(r.codigo, 200)
        bid = r.json()["bloque"]["id"]
        self.assertEqual(s.post("/api/bloque/nuevo", {"fecha": "2026-12-11", "ini": "16:15", "texto": "Pisa"}).codigo, 400)
        self.assertEqual(s.post("/api/bloque/borrar", {"id": bid}).codigo, 200)
