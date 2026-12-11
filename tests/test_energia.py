"""Energía y duración de las tareas: «¿Qué hago ahora?» ordena por lo que puedes hacer ahora."""
import unittest
from datetime import datetime

from bishop import datos, panel

from .ayuda import Reloj, ServidorPrueba, contexto_vacio

HOY = "2026-12-11"


class TestEnergia(unittest.TestCase):
    def setUp(self):
        self.ctx = contexto_vacio(self, hoy=None)
        Reloj(self.ctx, datetime(2026, 12, 11, 10, 0, 0))

    def ahora(self):
        return panel.modelo(self.ctx)["ahora"]

    def test_campos_de_dataview_en_las_casillas(self):
        (self.ctx.raiz / "Proy-vault" / "t.md").write_text(
            "- [ ] Llamar al taller [duracion:: 3] [energia:: Baja] 📅 2026-12-11\n- [ ] Escribir el informe 📅 2026-12-11\n", encoding="utf-8")
        hoy = {t["x"]: t for t in panel.modelo(self.ctx, True)["tareas"] if t["col"] == "h"}
        self.assertEqual((hoy["Llamar al taller"]["min"], hoy["Llamar al taller"]["en"]), (3, "baja"))
        self.assertEqual(hoy["Escribir el informe"]["min"], 25)
        self.assertNotIn("en", hoy["Escribir el informe"])

    def test_propias_con_energia(self):
        t = datos.tarea_nueva(self.ctx, "Diseñar", due=HOY, energia="alta")
        self.assertEqual(t["energia"], "alta")
        datos.tarea_energia(self.ctx, t["id"], "")
        self.assertNotIn("energia", datos.cargar(self.ctx)["tareas"][0])
        for malo in ("mucha", 3, True):
            with self.assertRaises(ValueError):
                datos.tarea_energia(self.ctx, t["id"], malo)
        with self.assertRaises(ValueError):
            datos.tarea_nueva(self.ctx, "x", energia="extrema")

    def test_orden_despejar_y_energia_de_hoy(self):
        datos.tarea_nueva(self.ctx, "Diseñar la arquitectura", due=HOY, minutos=90, energia="alta")
        datos.tarea_nueva(self.ctx, "Contestar a Ana", due=HOY, minutos=3)
        self.assertEqual(self.ahora()["tarea"]["x"], "Contestar a Ana")           # ≤ 3 min va antes
        self.assertIn("despéjala", self.ahora()["motivo"])
        datos.tarea_nueva(self.ctx, "Vencida pesada", due="2026-12-09", energia="alta")
        self.assertEqual(self.ahora()["tarea"]["x"], "Vencida pesada")            # lo vencido va antes que lo corto
        datos.energia_hoy_guardar(self.ctx, "baja")
        self.assertEqual(panel.modelo(self.ctx)["energia_hoy"], "baja")
        self.assertEqual(self.ahora()["tarea"]["x"], "Contestar a Ana")           # con poca energía, lo pesado al final
        datos.tarea_nueva(self.ctx, "Crítica pesada", due=HOY, prioridad=1, energia="alta")
        self.assertEqual(self.ahora()["tarea"]["x"], "Crítica pesada")            # la prioridad 1 manda

    def test_la_energia_de_hoy_caduca_y_rutas(self):
        s = ServidorPrueba(self, self.ctx)
        self.assertEqual(s.post("/api/energia", {"nivel": "media"}).json()["panel"]["energia_hoy"], "media")
        self.assertEqual(s.post("/api/energia", {"nivel": "mucha"}).codigo, 400)
        t = s.post("/api/tarea/nueva", {"texto": "Leer", "energia": "baja"}).json()["tarea"]
        self.assertEqual(s.post("/api/tarea/energia", {"id": t["id"], "energia": "media"}).json()["tarea"]["energia"], "media")
        Reloj(self.ctx, datetime(2026, 12, 12, 9, 0, 0))
        self.assertEqual(panel.modelo(self.ctx)["energia_hoy"], "")
